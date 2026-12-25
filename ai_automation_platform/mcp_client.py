"""Connects the agents to the platform's MCP servers over stdio.

    async with session("gmail") as gmail:
        ids = await gmail("list_message_ids", days=3)
"""

import json
import os
import sys
from contextlib import asynccontextmanager

from langchain_mcp_adapters.client import MultiServerMCPClient

from . import config

SERVERS = ("gmail", "social", "calendar", "research")


class ToolError(RuntimeError):
    pass


def client() -> MultiServerMCPClient:
    return MultiServerMCPClient({
        name: {"transport": "stdio", "command": sys.executable, "cwd": str(config.ROOT_DIR), "env": dict(os.environ),
               "args": ["-m", f"ai_automation_platform.mcp_servers.{name}_server"]}
        for name in SERVERS})


@asynccontextmanager
async def session(server: str):
    failure: Exception | None = None
    async with client().session(server) as connection:

        async def call(tool: str, **arguments):
            result = await connection.call_tool(tool, arguments)
            text = "\n".join(block.text for block in result.content if block.type == "text")
            if result.isError:
                raise ToolError(text.removeprefix(f"Error executing tool {tool}: "))
            data = result.structuredContent
            if data is None:
                return json.loads(text)
            return data["result"] if set(data) == {"result"} else data

        # Errors are re-raised outside, because the MCP client wraps them in exception groups.
        try:
            yield call
        except Exception as error:
            failure = error
    if failure:
        raise failure
