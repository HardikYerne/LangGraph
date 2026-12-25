import asyncio
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from ai_automation_platform import mcp_client, schedules, storage
from ai_automation_platform.agents import scheduling, supervisor
from ai_automation_platform.agents.supervisor import Plan, Step
from ai_automation_platform.api.main import app
from ai_automation_platform.services import posts


@pytest.fixture
def web():
    with TestClient(app) as client:
        yield client


def chat(web, message="go"):
    return web.post("/api/chat", json={"message": message, "thread_id": "thread-0001"}).json()["reply"]


def test_request_to_published_post(web, fake_llm):
    later = (schedules.local_now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
    fake_llm["Plan"] = Plan(steps=[Step(action="create_posts", text="AI", platforms=["linkedin", "x"]),
                                   Step(action="schedule_posts", when=later)])
    assert "only after you approve" in chat(web)
    drafts = web.get("/api/posts").json()
    assert len(drafts) == 2 and all(post["scheduled_at"] and post["status"] == "draft" for post in drafts)

    path = f"/api/posts/{drafts[0]['id']}"
    assert web.post(path + "/publish").status_code == 502  # the MCP server refuses unapproved posts
    assert web.post(path + "/approve", json={"text": drafts[0]["content"], "account_id": None}).json()["status"] == "approved"
    assert web.post(path + "/publish").json()["status"] == "simulated"
    assert web.get("/api/history").json()[0]["result"] == "Simulated. Nothing was sent."


def test_failed_step_stops_the_plan(web, fake_llm):
    fake_llm["Plan"] = Plan(steps=[Step(action="rewrite_posts", text="shorter"), Step(action="remember", text="x")])
    assert "skipped the remaining 1 step" in chat(web)
    assert web.get("/api/preferences").json() == []


def test_recurring_job_and_memory(web, fake_llm):
    fake_llm["Plan"] = Plan(steps=[
        Step(action="remember", text="Short posts"),
        Step(action="add_recurring_job", job="create_posts", text="Python", platforms=["x"],
             schedule=schedules.Schedule(frequency="weekly", days=["mon"], time="09:00"))])
    assert "every Mon at 09:00" in chat(web)
    [job] = web.get("/api/jobs").json()
    asyncio.run(scheduling.run_job(job["id"]))
    assert web.get("/api/posts").json()[0]["status"] == "draft"
    assert storage.preferences() == ["Short posts"]
    assert web.delete(f"/api/jobs/{job['id']}").status_code == 200


def test_conversation_is_remembered(web, fake_llm):
    seen = []

    def plan(prompt):
        seen.append(prompt)
        return Plan(steps=[Step(action="answer", text="Noted")])

    fake_llm["Plan"] = plan
    chat(web, "first message")
    chat(web, "second message")
    assert "User: first message\nAssistant: Noted\nUser: second message" in seen[1]


def test_other_websites_are_refused(web):
    assert web.post("/api/notifications/read", headers={"Origin": "https://evil.example"}).status_code == 403
    assert web.get("/api/posts", headers={"Host": "evil.example"}).status_code == 400
    assert web.post("/api/notifications/read", headers={"Origin": "http://testserver"}).status_code == 200


def test_every_action_has_an_agent():
    assert set(supervisor.AGENTS) == set(Step.model_json_schema()["properties"]["action"]["enum"])


def test_the_model_must_fill_in_every_field():
    step = Plan.model_json_schema()["$defs"]["Step"]
    assert set(step["required"]) == set(step["properties"])


def test_page_is_served(web):
    assert "Automation agents" in web.get("/").text


def test_mcp_servers_start_together():
    async def names(server):
        return {tool.name for tool in await mcp_client.client().get_tools(server_name=server)}

    async def all_names():
        return await asyncio.gather(*map(names, mcp_client.SERVERS))

    gmail, social, calendar, research = asyncio.run(all_names())
    assert "send_reply" in gmail and "publish_post" in social
    assert calendar == {"upcoming_events", "scheduled_items"} and research == {"background", "headlines"}
    post = posts.create("x", "t", "text")

    async def scheduled():
        async with mcp_client.session("calendar") as calendar_tool:
            return await calendar_tool("scheduled_items")

    posts.schedule(post["id"], schedules.local_now() + timedelta(hours=1))
    assert asyncio.run(scheduled())["posts"][0]["id"] == post["id"]
