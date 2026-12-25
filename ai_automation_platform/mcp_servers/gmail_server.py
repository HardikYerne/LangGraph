"""Gmail MCP server. Reading is open; sending needs a reply the user approved."""

from mcp.server.fastmcp import FastMCP

from .. import storage
from ..services import mailbox

server = FastMCP("gmail", log_level="WARNING")


@server.tool()
def list_message_ids(days: int = 3, limit: int = 40) -> list[str]:
    """List the ids of recent inbox emails, newest first."""
    return mailbox.list_ids(max(1, min(days, 30)), max(1, min(limit, 100)))


@server.tool()
def get_messages(ids: list[str]) -> list[dict]:
    """Read emails by id."""
    return mailbox.get_messages(ids[:100])


@server.tool()
def get_thread(thread_id: str) -> list[dict]:
    """Read a whole conversation, oldest message first."""
    return mailbox.get_thread(thread_id)


@server.tool()
def answered_threads(thread_ids: list[str]) -> list[str]:
    """Return the threads in which the user wrote the newest message."""
    return mailbox.answered_threads(thread_ids[:50])


@server.tool()
def send_reply(reply_id: int) -> str:
    """Send a stored reply. Refused unless the user approved it in the app."""
    if not storage.run("UPDATE replies SET status='sending' WHERE id=? AND status='approved'", reply_id):
        raise ValueError(f"Reply {reply_id} is not approved.")
    reply = storage.one("SELECT * FROM replies WHERE id=?", reply_id)
    try:
        if mailbox.is_demo():
            status = "simulated"
        else:
            mailbox.send(reply["email_id"], reply["body"])
            status = "sent"
    except Exception as error:
        storage.run("UPDATE replies SET status='failed', error=? WHERE id=?", str(error), reply_id)
        raise
    storage.run("UPDATE replies SET status=? WHERE id=?", status, reply_id)
    storage.run("UPDATE emails SET done=1 WHERE id=?", reply["email_id"])
    return status


if __name__ == "__main__":
    server.run()
