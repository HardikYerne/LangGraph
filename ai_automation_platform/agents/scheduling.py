"""Scheduling Agent: recurring jobs and due posts. Celery Beat calls tick() every 30 seconds."""

import json
from datetime import datetime, timezone

from .. import storage
from ..mcp_client import session
from ..schedules import Schedule
from ..services import posts
from . import email, research, social

KINDS = {"create_posts": "Draft posts", "email_check": "Check inbox", "daily_briefing": "Email briefing"}


def add_job(kind: str, schedule: Schedule, params: dict | None = None) -> dict:
    if kind not in KINDS:
        raise ValueError(f"Unknown job '{kind}'.")
    params = params or {}
    if kind == "create_posts" and not (params.get("request") and params.get("platforms")):
        raise ValueError("A recurring post needs a topic and at least one platform.")
    job_id = storage.insert("jobs", kind=kind, params=json.dumps(params), schedule=schedule.model_dump_json(),
                            next_run_at=storage.to_utc(schedule.next_run(datetime.now(timezone.utc))), created_at=storage.now())
    return job_view(storage.one("SELECT * FROM jobs WHERE id=?", job_id))


def job_view(job: dict) -> dict:
    params = json.loads(job["params"])
    detail = f": {params['request']} ({', '.join(params['platforms'])})" if params.get("request") else ""
    return {**job, "params": params, "title": KINDS[job["kind"]] + detail,
            "repeats": Schedule.model_validate_json(job["schedule"]).describe()}


def list_jobs() -> list[dict]:
    return [job_view(job) for job in storage.rows("SELECT * FROM jobs WHERE active=1 ORDER BY next_run_at")]


def remove_job(job_id: int) -> None:
    if not storage.run("UPDATE jobs SET active=0 WHERE id=? AND active=1", job_id):
        raise LookupError(f"Job {job_id} does not exist.")


async def publish(post_id: int) -> dict:
    """Publish through the social MCP server, which refuses posts that are not approved."""
    with storage.record("publish", f"Post {post_id}") as entry:
        async with session("social") as tool:
            post = await tool("publish_post", post_id=post_id)
        name = f"Post {post_id} ({post['platform']})"
        if post["status"] == "failed":
            entry.update(status="failed", result=post["error"])
            storage.notify(f"{name} failed: {post['error']}", "error")
        elif post["status"] == "simulated":
            entry["result"] = "Simulated. Nothing was sent."
            storage.notify(f"{name} was simulated. Nothing was sent.")
        else:
            entry["result"] = post["url"] or "Published"
            storage.notify(f"{name} was published.")
    return post


async def run_job(job_id: int) -> None:
    job = storage.one("SELECT * FROM jobs WHERE id=?", job_id)
    params, status = json.loads(job["params"]), "failed"
    try:
        with storage.record(job["kind"], job_view(job)["title"]) as entry:
            if job["kind"] == "create_posts":
                notes = ""
                if params.get("research"):
                    found = await research.research(params["request"])
                    notes = "\n".join(found["points"])
                drafts = await social.create(params["request"], params["platforms"], params.get("tone", ""),
                                             params.get("with_image", False), notes=notes,
                                             account_ids=params.get("account_ids"))
                entry["result"] = f"{len(drafts)} drafts are ready for review."
                storage.notify(entry["result"], "important")
            elif job["kind"] == "email_check":
                entry["result"] = f"{(await email.sync())['new']} new emails."
            else:
                entry["result"] = await email.briefing()
                storage.notify("Your email briefing is ready. See Activity.", "important")
        status = "done"
    except Exception as error:
        storage.notify(f"{KINDS[job['kind']]} failed: {error}", "error")
    storage.run("UPDATE jobs SET last_status=? WHERE id=?", status, job_id)


def collect_due() -> dict:
    """Find work that is due and mark it as taken, so two ticks never run the same item."""
    now = storage.now()
    due_jobs = []
    for job in storage.rows("SELECT * FROM jobs WHERE active=1 AND next_run_at<=?", now):
        following = Schedule.model_validate_json(job["schedule"]).next_run(datetime.now(timezone.utc))
        if storage.run("UPDATE jobs SET next_run_at=? WHERE id=? AND next_run_at=?",
                       storage.to_utc(following), job["id"], job["next_run_at"]):
            due_jobs.append(job["id"])

    for post in storage.rows("SELECT * FROM posts WHERE status='draft' AND reminded=0 AND scheduled_at<=?", now):
        if storage.run("UPDATE posts SET reminded=1 WHERE id=? AND reminded=0", post["id"]):
            storage.notify(f"Post {post['id']} is due but not approved. Approve it to publish.", "important")

    # A crash during publishing leaves the outcome unknown. Never retry automatically: it could post twice.
    for post in storage.rows("SELECT id FROM posts WHERE status='publishing' AND claimed_at<?", storage.now(minutes=-15)):
        if storage.run("UPDATE posts SET status='failed', error=? WHERE id=? AND status='publishing'",
                       "Interrupted. Check the platform before publishing again.", post["id"]):
            storage.notify(f"Post {post['id']} was interrupted. Check the platform before publishing again.", "error")

    due_posts = storage.rows("SELECT id FROM posts WHERE status='approved' AND scheduled_at<=? ORDER BY scheduled_at", now)
    return {"jobs": due_jobs, "posts": [post["id"] for post in due_posts]}


def set_time(post_ids: list[int], moment: datetime) -> list[dict]:
    return [posts.schedule(post_id, moment) for post_id in post_ids]
