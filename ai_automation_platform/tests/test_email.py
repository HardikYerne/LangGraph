import asyncio
import base64
import re

import pytest

from ai_automation_platform import mcp_client
from ai_automation_platform.agents import email
from ai_automation_platform.services import mailbox


def classify(prompt):
    entries = []
    for number, subject in re.findall(r'<email number="(\d+)">.*?Subject: (.*?)\n', prompt, re.S):
        interview = "Interview" in subject
        entries.append(email.Analysis(number=int(number), category="important" if interview else "notification",
                                      important=interview, needs_reply=interview, kind="interview" if interview else "none",
                                      summary=f"About {subject}", actions=[], deadline="soon"))
    return email.Batch(emails=entries + [entries[0].model_copy(update={"number": 99})])


def test_sync_briefing_and_reply(fake_llm, notices):
    fake_llm["Batch"] = classify
    fake_llm["Reply"] = email.Reply(body="Tomorrow works.")
    assert asyncio.run(email.sync()) == {"new": 7, "skipped": 0}
    assert asyncio.run(email.sync())["new"] == 0
    assert email.get("demo-1")["deadline"] is None  # "soon" is not a date
    assert any("Interview" in text for text in notices())

    report = asyncio.run(email.briefing(refresh=False))
    assert "Waiting for your reply\n- Interview" in report and "Team standup" in report

    reply = asyncio.run(email.draft_reply("demo-1"))
    assert reply["status"] == "draft"

    async def unapproved():
        async with mcp_client.session("gmail") as gmail:
            await gmail("send_reply", reply_id=reply["id"])

    with pytest.raises(mcp_client.ToolError, match="not approved"):
        asyncio.run(unapproved())
    assert asyncio.run(email.send_reply(reply["id"], "Tomorrow works well."))["status"] == "simulated"
    with pytest.raises(ValueError):
        asyncio.run(email.send_reply(reply["id"], "again"))
    assert email.waiting_for_reply() == []


def test_email_the_model_skips_is_retried(fake_llm):
    fake_llm["Batch"] = lambda prompt: email.Batch(emails=classify(prompt).emails[:1])
    assert asyncio.run(email.sync()) == {"new": 2, "skipped": 5}
    fake_llm["Batch"] = classify
    assert asyncio.run(email.sync()) == {"new": 5, "skipped": 0}


def test_two_checks_at_once_alert_once(fake_llm, notices):
    fake_llm["Batch"] = classify

    async def both():
        return await asyncio.gather(email.sync(), email.sync())

    assert sum(result["new"] for result in asyncio.run(both())) == 7
    assert len(notices()) == 1


def test_html_email_becomes_text():
    data = base64.urlsafe_b64encode(b"<style>x{}</style><p>Hi &amp; bye</p><script>1</script><p>End</p>").decode().rstrip("=")
    text = mailbox._plain_text({"mimeType": "multipart/mixed", "parts": [{"mimeType": "text/html", "body": {"data": data}}]})
    assert text.split() == ["Hi", "&", "bye", "End"]
