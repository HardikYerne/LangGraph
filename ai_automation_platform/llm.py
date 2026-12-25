"""One place that talks to the language model (Gemini)."""

import asyncio
from functools import lru_cache
from typing import TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from . import config

Schema = TypeVar("Schema", bound=BaseModel)

TIME_LIMIT = 45  # seconds for one answer, retries included


class LLMError(RuntimeError):
    pass


@lru_cache
def _model(name: str, key: str):
    return ChatGoogleGenerativeAI(model=name, api_key=key, temperature=0.3, timeout=20, max_retries=2)


async def ask(schema: type[Schema], system: str, user: str) -> Schema:
    """Ask for an answer that fits a Pydantic schema. Retries once on a malformed answer."""
    [key] = config.require("GEMINI_API_KEY")
    name = config.get("GEMINI_MODEL")
    model = _model(name, key).with_structured_output(schema, include_raw=True)
    messages = [SystemMessage(system), HumanMessage(user)]
    for _ in range(2):
        try:
            answer = await asyncio.wait_for(model.ainvoke(messages), TIME_LIMIT)
        except TimeoutError:
            raise LLMError(f"The language model ({name}) did not answer in time. Try again.") from None
        except Exception as error:
            raise LLMError(f"The language model ({name}) failed: {error}") from error
        if answer["parsed"] is not None:
            return answer["parsed"]
    raise LLMError(f"{name} did not return a usable answer. Try again.")
