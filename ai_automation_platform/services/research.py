"""Research sources that need no API key: Wikipedia for background, Google News for current stories."""

import re
from xml.etree import ElementTree

import httpx

HEADERS = {"User-Agent": "ai-automation-platform/1.0 (personal research tool)"}


def wikipedia(query: str, limit: int = 3) -> list[dict]:
    response = httpx.get("https://en.wikipedia.org/w/api.php", headers=HEADERS, timeout=20, params={
        "action": "query", "format": "json", "generator": "search", "gsrsearch": query, "gsrlimit": limit,
        "prop": "extracts|info", "exintro": 1, "explaintext": 1, "exlimit": "max", "inprop": "url"})
    response.raise_for_status()
    pages = response.json().get("query", {}).get("pages", {}).values()
    return [{"title": page["title"], "text": page.get("extract", "")[:1500], "url": page["fullurl"]}
            for page in sorted(pages, key=lambda page: page.get("index", 0))]


def news(query: str, limit: int = 8) -> list[dict]:
    response = httpx.get("https://news.google.com/rss/search", headers=HEADERS, timeout=20, follow_redirects=True,
                         params={"q": f"{query} when:30d", "hl": "en-US", "gl": "US", "ceid": "US:en"})
    response.raise_for_status()
    items = ElementTree.fromstring(response.content).iter("item")
    return [{"title": re.sub(r"\s+", " ", item.findtext("title", "")), "date": item.findtext("pubDate", ""),
             "url": item.findtext("link", "")} for item, _ in zip(items, range(limit))]
