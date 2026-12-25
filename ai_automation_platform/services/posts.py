"""Life of a post: draft -> approved -> publishing -> published / simulated / failed.

Only a person moves a post to 'approved' (through the web page). Any edit, or another account, returns it to draft.
"""

from datetime import datetime

from .. import storage

LIMITS = {"linkedin": 3000, "instagram": 2200, "facebook": 5000, "x": 280}
PLATFORMS = list(LIMITS)
OPEN = "('draft', 'approved', 'failed')"


def length(text: str, platform: str) -> int:
    """X counts emoji and most non-Latin characters twice."""
    if platform != "x":
        return len(text)
    return sum(1 if ord(char) < 0x1100 or 0x2000 <= ord(char) <= 0x201F else 2 for char in text)


def check(text: str, platform: str) -> str:
    text = text.strip()
    if platform not in LIMITS:
        raise ValueError(f"Unknown platform '{platform}'.")
    if not text:
        raise ValueError("The post is empty.")
    if length(text, platform) > LIMITS[platform]:
        raise ValueError(f"Too long for {platform}: {length(text, platform)} of {LIMITS[platform]} characters.")
    return text


def get(post_id: int) -> dict:
    post = storage.one("SELECT * FROM posts WHERE id=?", post_id)
    if not post:
        raise LookupError(f"Post {post_id} does not exist.")
    return post


def create(platform: str, topic: str, content: str, image: str | None = None,
           account_id: int | None = None) -> dict:
    post_id = storage.insert("posts", platform=platform, topic=topic, content=check(content, platform),
                             image=image, account_id=account_id, created_at=storage.now())
    return get(post_id)


def _change(post_id: int, allowed: str, assignments: str, *values) -> dict:
    changed = storage.run(f"UPDATE posts SET {assignments} WHERE id=? AND status IN {allowed}", *values, post_id)
    post = get(post_id)
    if not changed:
        raise ValueError(f"Post {post_id} is {post['status']}, so this is not possible.")
    return post


def edit(post_id: int, content: str) -> dict:
    content = check(content, get(post_id)["platform"])
    return _change(post_id, OPEN, "content=?, status='draft', reminded=0, error=NULL", content)


def set_image(post_id: int, image: str | None) -> dict:
    return _change(post_id, OPEN, "image=?, status='draft', reminded=0, error=NULL", image)


def set_account(post_id: int, account_id: int | None) -> dict:
    """Choose the account that publishes the post. None means simulated."""
    if account_id is not None:
        account = storage.one("SELECT platform FROM accounts WHERE id=?", account_id)
        if not account or account["platform"] != get(post_id)["platform"]:
            raise ValueError("This account does not fit the post.")
    return _change(post_id, OPEN, "account_id=?, status='draft', reminded=0, error=NULL", account_id)


def schedule(post_id: int, moment: datetime | None) -> dict:
    """Set the time only. Approval is separate."""
    return _change(post_id, "('draft', 'approved')", "scheduled_at=?, reminded=0",
                   storage.to_utc(moment) if moment else None)


def approve(post_id: int, content: str, account_id: int | None) -> dict:
    """Approve exactly the text and account the person saw, so a change made meanwhile is never approved unseen."""
    changed = storage.run(
        f"UPDATE posts SET status='approved', error=NULL WHERE id=? AND content=? AND account_id IS ? "
        f"AND status IN {OPEN}", post_id, content, account_id)
    post = get(post_id)
    if not changed:
        raise ValueError(f"Post {post_id} changed or is already {post['status']}. Review it again.")
    return post


def cancel(post_id: int) -> dict:
    return _change(post_id, OPEN, "status='cancelled', scheduled_at=NULL")


def claim(post_id: int) -> dict:
    """Take an approved post for publishing. Only one process can succeed."""
    return _change(post_id, "('approved')", "status='publishing', claimed_at=?", storage.now())


def finish(post_id: int, status: str, url: str | None = None, error: str | None = None) -> None:
    storage.run("UPDATE posts SET status=?, url=?, error=?, published_at=? WHERE id=?",
                status, url, error, None if status == "failed" else storage.now(), post_id)
