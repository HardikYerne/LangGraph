"""The mailbox: Gmail with OAuth, or a sample inbox in demo mode."""

import base64
import html
import json
import re
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import parseaddr

from .. import config, storage

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send",
          "https://www.googleapis.com/auth/calendar.readonly"]
SAMPLE = config.PACKAGE_DIR / "sample_data" / "inbox.json"


def is_demo() -> bool:
    mode = config.get("EMAIL_MODE").lower()
    if mode not in ("demo", "gmail"):
        raise RuntimeError(f"Unknown EMAIL_MODE '{mode}'. Use demo or gmail.")
    return mode == "demo"


def token_file():
    return config.data_dir() / "google_token.json"


def _google(service: str, version: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    if not token_file().exists():
        raise RuntimeError("Gmail is not connected. Run: python -m ai_automation_platform.connect_gmail")
    credentials = Credentials.from_authorized_user_file(str(token_file()), SCOPES)
    if not credentials.valid:
        credentials.refresh(Request())
        token_file().write_text(credentials.to_json(), encoding="utf-8")
    return build(service, version, credentials=credentials, cache_discovery=False)


def _sample() -> dict:
    return json.loads(SAMPLE.read_text(encoding="utf-8"))


def _demo_message(item: dict) -> dict:
    return {"id": item["id"], "thread_id": item["thread_id"], "sender": item["sender"], "subject": item["subject"],
            "body": item["body"], "received_at": storage.now(hours=-item["hours_ago"]), "unread": item["unread"]}


def _plain_text(payload: dict) -> str:
    """Text of a Gmail message: the plain part if there is one, else the HTML part without tags."""
    found: dict[str, str] = {}

    def walk(part):
        data = part.get("body", {}).get("data")
        if data and not part.get("filename") and part.get("mimeType") in ("text/plain", "text/html"):
            raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
            found.setdefault(part["mimeType"], raw.decode("utf-8", "replace"))
        for child in part.get("parts", []):
            walk(child)

    walk(payload)
    if "text/plain" in found:
        return found["text/plain"].strip()
    text = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", found.get("text/html", ""))
    text = re.sub(r"(?i)<(br|/p|/div|/tr|/li)[^>]*>", "\n", text)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()


def _gmail_message(raw: dict) -> dict:
    headers = {header["name"].lower(): header["value"] for header in raw["payload"].get("headers", [])}
    received = datetime.fromtimestamp(int(raw["internalDate"]) / 1000, timezone.utc)
    return {"id": raw["id"], "thread_id": raw["threadId"], "sender": headers.get("from", "unknown"),
            "subject": headers.get("subject") or "(no subject)",
            "body": (_plain_text(raw["payload"]) or raw.get("snippet", ""))[:8000],
            "received_at": storage.to_utc(received), "unread": "UNREAD" in raw.get("labelIds", [])}


def list_ids(days: int, limit: int) -> list[str]:
    if is_demo():
        return [item["id"] for item in _sample()["emails"] if item["hours_ago"] <= days * 24][:limit]
    found = _google("gmail", "v1").users().messages().list(
        userId="me", q=f"in:inbox newer_than:{days}d", maxResults=limit).execute()
    return [item["id"] for item in found.get("messages", [])]


def get_messages(ids: list[str]) -> list[dict]:
    if is_demo():
        return [_demo_message(item) for item in _sample()["emails"] if item["id"] in ids]
    messages = _google("gmail", "v1").users().messages()
    return [_gmail_message(messages.get(userId="me", id=message_id, format="full").execute()) for message_id in ids]


def get_thread(thread_id: str) -> list[dict]:
    if is_demo():
        items = [item for item in _sample()["emails"] if item["thread_id"] == thread_id]
        return [_demo_message(item) for item in sorted(items, key=lambda item: -item["hours_ago"])]
    thread = _google("gmail", "v1").users().threads().get(userId="me", id=thread_id, format="full").execute()
    return [_gmail_message(raw) for raw in thread["messages"]]


def answered_threads(thread_ids: list[str]) -> list[str]:
    """Threads whose newest message was sent by the user."""
    if is_demo() or not thread_ids:
        return []
    threads = _google("gmail", "v1").users().threads()
    answered = []
    for thread_id in thread_ids:
        messages = threads.get(userId="me", id=thread_id, format="minimal").execute()["messages"]
        sent = [message for message in messages if "DRAFT" not in message.get("labelIds", [])]
        if sent and "SENT" in sent[-1].get("labelIds", []):
            answered.append(thread_id)
    return answered


def send(email_id: str, body: str) -> None:
    """Send a reply in the original conversation. Call only for a reply the user approved."""
    messages = _google("gmail", "v1").users().messages()
    raw = messages.get(userId="me", id=email_id, format="metadata",
                       metadataHeaders=["From", "Reply-To", "Subject", "Message-ID", "References"]).execute()
    headers = {header["name"].lower(): header["value"] for header in raw["payload"]["headers"]}
    address = parseaddr(headers.get("reply-to") or headers.get("from", ""))[1]
    if not address:
        raise RuntimeError("The original email has no address to reply to.")
    subject = " ".join(headers.get("subject", "").split())
    message = EmailMessage()
    message["To"] = address
    message["Subject"] = subject if subject.lower().startswith("re:") else f"Re: {subject}"
    if original := headers.get("message-id"):
        message["In-Reply-To"] = original.strip()
        message["References"] = " ".join(f"{headers.get('references', '')} {original}".split())
    message.set_content(body)
    encoded = base64.urlsafe_b64encode(message.as_bytes()).decode()
    messages.send(userId="me", body={"raw": encoded, "threadId": raw["threadId"]}).execute()


def events(days: int) -> list[dict]:
    start = datetime.now(timezone.utc)
    if is_demo():
        return [{"title": item["title"], "start": storage.now(hours=item["in_hours"])}
                for item in _sample()["events"] if item["in_hours"] <= days * 24]
    found = _google("calendar", "v3").events().list(
        calendarId="primary", timeMin=start.isoformat(), timeMax=(start + timedelta(days=days)).isoformat(),
        singleEvents=True, orderBy="startTime", maxResults=25).execute()
    return [{"title": item.get("summary", "(no title)"),
             "start": item["start"].get("date") or storage.to_utc(datetime.fromisoformat(item["start"]["dateTime"]))}
            for item in found.get("items", [])]
