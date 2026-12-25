"""Social media MCP server. Publishes only posts the user approved."""

from mcp.server.fastmcp import FastMCP

from .. import storage
from ..services import accounts, posts
from ..services.publishers import PUBLISHERS

server = FastMCP("social", log_level="WARNING")


@server.tool()
def list_posts(status: str = "") -> list[dict]:
    """List stored posts, newest first. Optionally filter by status."""
    return storage.rows("SELECT * FROM posts WHERE ?='' OR status=? ORDER BY id DESC LIMIT 50", status, status)


@server.tool()
def publish_post(post_id: int) -> dict:
    """Publish an approved post with its account. Without an account it is only simulated. Refused if not approved."""
    post = posts.claim(post_id)
    try:
        if post["account_id"] is None:
            posts.finish(post_id, "simulated")
        else:
            posts.finish(post_id, "published", url=PUBLISHERS[post["platform"]](
                accounts.load(post["account_id"]), post["content"], post["image"]))
    except Exception as error:
        posts.finish(post_id, "failed", error=str(error) or type(error).__name__)
    return posts.get(post_id)


if __name__ == "__main__":
    server.run()
