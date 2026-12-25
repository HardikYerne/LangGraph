"""The user's social media accounts. A post with an account is really published; one without is simulated.

Access keys are encrypted for the current Windows user. On other systems they are stored unencrypted in var/.
They are never returned by the API, the MCP servers or shown to the language model.
"""

import base64
import json
import sys

from .. import storage
from . import publishers

# Shown as the form on the Accounts page: name, label, required.
FIELDS = {
    "linkedin": [("access_token", "Access token", True),
                 ("author_urn", "Company page, as urn:li:organization:… (empty for your profile)", False)],
    "facebook": [("access_token", "Page access token", True)],
    "instagram": [("access_token", "Access token of the linked Facebook Page", True),
                  ("media_url", "Public address of your image folder (https://…)", True)],
    "x": [("api_key", "API key", True), ("api_secret", "API key secret", True),
          ("access_token", "Access token", True), ("access_secret", "Access token secret", True)],
}


def _seal(keys: dict) -> str:
    data = json.dumps(keys).encode()
    if sys.platform == "win32":
        import win32crypt

        data = win32crypt.CryptProtectData(data, "automation agents", None, None, None, 0)
    return base64.b64encode(data).decode()


def _open(sealed: str) -> dict:
    data = base64.b64decode(sealed)
    if sys.platform == "win32":
        import win32crypt

        data = win32crypt.CryptUnprotectData(data, None, None, None, 0)[1]
    return json.loads(data)


def all_accounts() -> list[dict]:
    return storage.rows("SELECT id, platform, name FROM accounts ORDER BY id")


def connect(platform: str, keys: dict[str, str]) -> dict:
    """Check the keys with the platform, then save them. Connecting an account again replaces its keys."""
    if platform not in FIELDS:
        raise ValueError(f"Unknown platform '{platform}'.")
    keys = {name: keys.get(name, "").strip() for name, _, _ in FIELDS[platform]}
    missing = [label for name, label, required in FIELDS[platform] if required and not keys[name]]
    if missing:
        raise ValueError(f"Fill in: {', '.join(missing)}.")
    if keys.get("media_url") and not keys["media_url"].startswith("https://"):
        raise ValueError("The address of the image folder must start with https://.")
    external_id, name = publishers.IDENTIFY[platform](keys)
    storage.run("INSERT INTO accounts (platform, external_id, name, keys, created_at) VALUES (?,?,?,?,?) "
                "ON CONFLICT (platform, external_id) DO UPDATE SET name=excluded.name, keys=excluded.keys",
                platform, external_id, name, _seal(keys), storage.now())
    return storage.one("SELECT id, platform, name FROM accounts WHERE platform=? AND external_id=?", platform, external_id)


def load(account_id: int) -> dict:
    """An account with its keys, for publishing only."""
    account = storage.one("SELECT * FROM accounts WHERE id=?", account_id)
    if not account:
        raise LookupError("The account of this post is no longer connected.")
    return {**account, "keys": _open(account["keys"])}


def remove(account_id: int) -> None:
    """Forget the keys. Waiting posts of this account need a new choice and approval."""
    storage.run("UPDATE posts SET account_id=NULL, status='draft', reminded=0 "
                "WHERE account_id=? AND status IN ('draft','approved','failed')", account_id)
    if not storage.run("DELETE FROM accounts WHERE id=?", account_id):
        raise LookupError("This account does not exist.")


def targets(platform: str, account_ids: list[int] | None = None) -> list[int | None]:
    """Accounts a new post is written for: the chosen ones, else the first connected, else none (simulated)."""
    found = [account["id"] for account in all_accounts() if account["platform"] == platform]
    return [account_id for account_id in found if account_id in (account_ids or [])] or found[:1] or [None]
