"""Research MCP server: background from Wikipedia and recent headlines from Google News."""

from mcp.server.fastmcp import FastMCP

from ..services import research

server = FastMCP("research", log_level="WARNING")


@server.tool()
def background(query: str) -> list[dict]:
    """Search Wikipedia and return article introductions."""
    return research.wikipedia(query)


@server.tool()
def headlines(query: str) -> list[dict]:
    """Return recent news headlines about a topic."""
    return research.news(query)


if __name__ == "__main__":
    server.run()
