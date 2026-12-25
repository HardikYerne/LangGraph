"""Celery app. Beat sends tick() every 30 seconds; the worker runs whatever is due."""

import asyncio
import sys

from celery import Celery

from .. import config
from ..agents import scheduling


def broker() -> dict:
    url = config.get("CELERY_BROKER_URL")
    if url:
        return {"broker_url": url}
    queue, control = config.data_dir() / "queue", config.data_dir() / "queue_control"
    queue.mkdir(exist_ok=True)
    control.mkdir(exist_ok=True)
    return {"broker_url": "filesystem://", "broker_transport_options": {
        "data_folder_in": str(queue), "data_folder_out": str(queue), "control_folder": str(control)}}


app = Celery("ai_automation_platform")
app.conf.update(
    **broker(),
    task_ignore_result=True,
    worker_enable_remote_control=False,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule_filename=str(config.data_dir() / "celerybeat-schedule"),
    # An unread tick expires, so ticks do not pile up while the worker is off.
    beat_schedule={"tick": {"task": "platform.tick", "schedule": 30.0, "options": {"expires": 25}}},
)
if sys.platform == "win32":
    app.conf.worker_pool = "solo"


@app.task(name="platform.tick")
def tick():
    due = scheduling.collect_due()
    for post_id in due["posts"]:
        publish_post.delay(post_id)
    for job_id in due["jobs"]:
        run_job.delay(job_id)


@app.task(name="platform.publish_post")
def publish_post(post_id: int):
    from .. import storage

    # A second tick can queue the same post before the first is published. Only an approved post continues.
    if storage.one("SELECT id FROM posts WHERE id=? AND status='approved' AND scheduled_at<=?", post_id, storage.now()):
        asyncio.run(scheduling.publish(post_id))


@app.task(name="platform.run_job")
def run_job(job_id: int):
    asyncio.run(scheduling.run_job(job_id))
