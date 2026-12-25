import asyncio

import pytest
from pydantic import BaseModel

from ai_automation_platform import llm


class Answer(BaseModel):
    text: str


class Model:
    def __init__(self, replies):
        self.replies = replies

    def with_structured_output(self, schema, include_raw):
        return self

    async def ainvoke(self, messages):
        reply = self.replies.pop(0)
        if reply == "hang":
            await asyncio.sleep(60)
        return {"parsed": reply}


def use(monkeypatch, *replies):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setattr(llm, "TIME_LIMIT", 0.05)
    monkeypatch.setattr(llm, "_model", lambda name, key: Model(list(replies)))
    return asyncio.run(llm.ask(Answer, "system", "user"))


def test_malformed_answer_is_retried_once(monkeypatch):
    assert use(monkeypatch, None, Answer(text="ok")).text == "ok"
    with pytest.raises(llm.LLMError, match="usable answer"):
        use(monkeypatch, None, None)


def test_a_stuck_model_ends_with_an_error(monkeypatch):
    with pytest.raises(llm.LLMError, match="in time"):
        use(monkeypatch, "hang")
