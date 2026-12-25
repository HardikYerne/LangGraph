"""Calendar MCP server: read-only view of calendar events and the platform's own schedule."""

from mcp.server.fastmcp import FastMCP

from .. import storage
from ..services import mailbox

server = FastMCP("calendar", log_level="WARNING")


@server.tool()
def upcoming_events(days: int = 2) -> list[dict]:
    """List calendar events in the next days."""
    return mailbox.events(max(1, min(days, 31)))


@server.tool()
def scheduled_items() -> dict:
    """List scheduled posts and active recurring jobs."""
    return {"posts": storage.rows("SELECT id, platform, topic, status, scheduled_at FROM posts "
                                  "WHERE scheduled_at IS NOT NULL AND status IN ('draft','approved') ORDER BY scheduled_at"),
            "jobs": storage.rows("SELECT id, kind, params, schedule, next_run_at FROM jobs WHERE active=1 ORDER BY next_run_at")}


if __name__ == "__main__":
    server.run()
