"""Web API and page. It has no login, so it listens on this computer only."""

from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import config, schedules, storage
from ..agents import email, scheduling, social, supervisor
from ..services import accounts, posts


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncSqliteSaver.from_conn_string(str(config.data_dir() / "conversations.db")) as saver:
        app.state.graph = supervisor.build(saver)
        yield


app = FastAPI(title="AI Personal Automation Agent Platform", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def same_origin_only(request: Request, call_next):
    """Other websites open in the browser must not be able to press buttons here."""
    origin = request.headers.get("origin")
    if request.method not in ("GET", "HEAD") and origin and urlparse(origin).netloc != request.headers.get("host"):
        return JSONResponse({"detail": "Request from another website refused."}, 403)
    return await call_next(request)


@app.exception_handler(LookupError)
async def not_found(_, error):
    return JSONResponse({"detail": str(error)}, 404)


@app.exception_handler(ValueError)
async def invalid(_, error):
    return JSONResponse({"detail": str(error)}, 400)


@app.exception_handler(RuntimeError)
async def unavailable(_, error):
    return JSONResponse({"detail": str(error)}, 502)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=20000)
    thread_id: str = Field(min_length=8, max_length=64)


class TextIn(BaseModel):
    text: str = Field(max_length=20000)


class ApproveIn(TextIn):
    account_id: int | None


class PostAccountIn(BaseModel):
    account_id: int | None


class AccountIn(BaseModel):
    platform: supervisor.Platform
    keys: dict[str, str]


class TimeIn(BaseModel):
    when: str | None


class JobIn(BaseModel):
    kind: Literal["create_posts", "email_check", "daily_briefing"]
    schedule: schedules.Schedule
    request: str = Field("", max_length=2000)
    platforms: list[supervisor.Platform] = Field(default_factory=list)
    research: bool = False


@app.get("/api/status")
def status():
    return {"email_mode": config.get("EMAIL_MODE"),
            "llm": config.get("GEMINI_MODEL"), "limits": posts.LIMITS, "accounts": accounts.all_accounts(),
            "notifications": storage.rows("SELECT * FROM notifications WHERE read=0 ORDER BY id DESC LIMIT 20")}


@app.post("/api/notifications/read")
def read_notifications():
    storage.run("UPDATE notifications SET read=1")


@app.post("/api/chat")
async def chat(body: ChatIn, request: Request):
    return {"reply": await supervisor.handle(request.app.state.graph, body.message, body.thread_id)}


@app.get("/api/posts")
def list_posts():
    return storage.rows("SELECT * FROM posts WHERE status!='cancelled' ORDER BY id DESC LIMIT 100")


@app.put("/api/posts/{post_id}")
def edit_post(post_id: int, body: TextIn):
    return posts.edit(post_id, body.text)


@app.post("/api/posts/{post_id}/approve")
def approve_post(post_id: int, body: ApproveIn):
    return posts.approve(post_id, body.text, body.account_id)


@app.put("/api/posts/{post_id}/account")
def choose_account(post_id: int, body: PostAccountIn):
    return posts.set_account(post_id, body.account_id)


@app.post("/api/posts/{post_id}/schedule")
def schedule_post(post_id: int, body: TimeIn):
    return posts.schedule(post_id, schedules.parse_future(body.when) if body.when else None)


@app.post("/api/posts/{post_id}/rewrite")
async def rewrite_post(post_id: int, body: TextIn):
    return await social.rewrite(post_id, body.text)


@app.post("/api/posts/{post_id}/image")
async def post_image(post_id: int):
    return await social.add_image(post_id)


@app.delete("/api/posts/{post_id}/image")
def remove_image(post_id: int):
    return posts.set_image(post_id, None)


@app.post("/api/posts/{post_id}/publish")
async def publish_post(post_id: int):
    return await scheduling.publish(post_id)


@app.delete("/api/posts/{post_id}")
def cancel_post(post_id: int):
    return posts.cancel(post_id)


@app.get("/api/accounts/fields")
def account_fields():
    return {platform: [{"name": name, "label": label, "required": required} for name, label, required in fields]
            for platform, fields in accounts.FIELDS.items()}


@app.post("/api/accounts")
def connect_account(body: AccountIn):
    return accounts.connect(body.platform, body.keys)


@app.delete("/api/accounts/{account_id}")
def remove_account(account_id: int):
    accounts.remove(account_id)


@app.get("/api/emails")
def list_emails():
    replies = {row["email_id"]: row for row in storage.rows("SELECT * FROM replies ORDER BY id")}
    return [{**storage.email_view(row), "reply": replies.get(row["id"])}
            for row in storage.rows("SELECT * FROM emails ORDER BY received_at DESC LIMIT 100")]


@app.post("/api/emails/check")
async def check_emails():
    with storage.record("email_check", "Check inbox") as entry:
        result = await email.sync()
        entry["result"] = f"{result['new']} new emails."
    return result


@app.post("/api/emails/briefing")
async def email_briefing():
    with storage.record("daily_briefing", "Email briefing") as entry:
        entry["result"] = await email.briefing()
    return {"text": entry["result"]}


@app.post("/api/emails/{email_id}/done")
def email_done(email_id: str):
    storage.run("UPDATE emails SET done=1 WHERE id=?", email_id)


@app.post("/api/emails/{email_id}/summary")
async def email_summary(email_id: str):
    return await email.summarize(email_id)


@app.post("/api/emails/{email_id}/reply")
async def email_reply(email_id: str, body: TextIn):
    return await email.draft_reply(email_id, body.text)


@app.post("/api/replies/{reply_id}/send")
async def send_reply(reply_id: int, body: TextIn):
    with storage.record("send_reply", f"Reply {reply_id}") as entry:
        reply = await email.send_reply(reply_id, body.text)
        entry["result"] = "Simulated. Nothing was sent." if reply["status"] == "simulated" else "Sent."
    return reply


@app.get("/api/jobs")
def list_jobs():
    return scheduling.list_jobs()


@app.post("/api/jobs")
def add_job(body: JobIn):
    return scheduling.add_job(body.kind, body.schedule, {
        "request": body.request.strip(), "platforms": body.platforms, "research": body.research}
        if body.kind == "create_posts" else {})


@app.delete("/api/jobs/{job_id}")
def remove_job(job_id: int):
    scheduling.remove_job(job_id)


@app.get("/api/history")
def history():
    return storage.rows("SELECT * FROM history ORDER BY id DESC LIMIT 100")


@app.get("/api/preferences")
def list_preferences():
    return storage.rows("SELECT * FROM preferences ORDER BY id")


@app.delete("/api/preferences/{preference_id}")
def remove_preference(preference_id: int):
    storage.run("DELETE FROM preferences WHERE id=?", preference_id)


app.mount("/media", StaticFiles(directory=config.media_dir()), name="media")
app.mount("/", StaticFiles(directory=config.PACKAGE_DIR / "frontend", html=True), name="frontend")
