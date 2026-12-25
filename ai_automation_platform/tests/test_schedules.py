import json
from datetime import datetime, timezone

import pytest

from ai_automation_platform import storage
from ai_automation_platform.agents import scheduling
from ai_automation_platform.schedules import Schedule
from ai_automation_platform.services import posts


@pytest.mark.parametrize("schedule, expected", [
    (Schedule(frequency="daily", time="09:00"), "2026-01-06T03:30:00Z"),   # 09:00 passed today in India
    (Schedule(frequency="daily", time="18:00"), "2026-01-05T12:30:00Z"),
    (Schedule(frequency="weekly", time="09:00", days=["mon"]), "2026-01-12T03:30:00Z"),
    (Schedule(frequency="hourly", every_hours=4), "2026-01-05T10:00:00Z")])
def test_next_run(schedule, expected):
    monday_1130_in_india = datetime(2026, 1, 5, 6, 0, tzinfo=timezone.utc)
    assert storage.to_utc(schedule.next_run(monday_1130_in_india)) == expected


def test_weekly_needs_days():
    with pytest.raises(ValueError):
        Schedule(frequency="weekly")


def test_due_work_is_taken_once(notices):
    job = scheduling.add_job("email_check", Schedule(frequency="hourly"))
    storage.run("UPDATE jobs SET next_run_at=?", storage.now(hours=-5))
    waiting = posts.create("x", "t", "not approved")
    ready = posts.create("x", "t", "approved")
    storage.run("UPDATE posts SET scheduled_at=?", storage.now(minutes=-1))
    posts.approve(ready["id"], "approved", None)
    assert scheduling.collect_due() == {"jobs": [job["id"]], "posts": [ready["id"]]}
    assert scheduling.collect_due()["jobs"] == []
    assert len(notices()) == 1 and f"Post {waiting['id']} is due" in notices()[0]


def test_interrupted_publishing_is_never_repeated():
    post = posts.create("x", "t", "text")
    posts.approve(post["id"], "text", None)
    posts.claim(post["id"])
    storage.run("UPDATE posts SET claimed_at=?, scheduled_at=?", storage.now(minutes=-20), storage.now(minutes=-20))
    assert scheduling.collect_due()["posts"] == []
    assert posts.get(post["id"])["status"] == "failed"


def test_celery_tick_publishes_due_posts(monkeypatch):
    from ai_automation_platform.workers import celery_app

    celery_app.app.conf.task_always_eager = True
    post = posts.create("linkedin", "t", "text")
    posts.approve(post["id"], "text", None)
    storage.run("UPDATE posts SET scheduled_at=?", storage.now(minutes=-1))
    celery_app.tick()
    assert posts.get(post["id"])["status"] == "simulated"


def test_failed_job_is_reported(fake_llm, notices):
    import asyncio

    def broken(prompt):
        raise RuntimeError("model is off")

    fake_llm["Draft"] = broken
    job = scheduling.add_job("create_posts", Schedule(frequency="daily"), {"request": "tips", "platforms": ["x"]})
    asyncio.run(scheduling.run_job(job["id"]))
    assert "model is off" in notices()[0]
    assert storage.one("SELECT status FROM history")["status"] == "failed"
    assert json.loads(storage.one("SELECT params FROM jobs")["params"])["platforms"] == ["x"]
