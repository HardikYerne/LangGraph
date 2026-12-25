"""SQLite storage shared by the API, the MCP servers and the Celery worker.

Times are stored as UTC ISO strings with a fixed format, so they sort and compare as text.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT, platform TEXT NOT NULL, external_id TEXT NOT NULL, name TEXT NOT NULL,
    keys TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE (platform, external_id));
CREATE TABLE IF NOT EXISTS posts (
    id INTEGER PRIMARY KEY, platform TEXT NOT NULL, topic TEXT NOT NULL, content TEXT NOT NULL,
    image TEXT, account_id INTEGER, status TEXT NOT NULL DEFAULT 'draft', scheduled_at TEXT, reminded INTEGER NOT NULL DEFAULT 0,
    claimed_at TEXT, published_at TEXT, url TEXT, error TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, params TEXT NOT NULL, schedule TEXT NOT NULL,
    next_run_at TEXT NOT NULL, last_status TEXT, active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS emails (
    id TEXT PRIMARY KEY, thread_id TEXT NOT NULL, sender TEXT NOT NULL, subject TEXT NOT NULL,
    body TEXT NOT NULL, received_at TEXT NOT NULL, unread INTEGER NOT NULL,
    category TEXT NOT NULL, important INTEGER NOT NULL, needs_reply INTEGER NOT NULL, kind TEXT NOT NULL,
    summary TEXT NOT NULL, actions TEXT NOT NULL, deadline TEXT, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS replies (
    id INTEGER PRIMARY KEY, email_id TEXT NOT NULL, body TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'draft', error TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY, text TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS history (
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, request TEXT NOT NULL, status TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '', started_at TEXT NOT NULL, finished_at TEXT);
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY, level TEXT NOT NULL, message TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL);
"""

_ready: set[str] = set()


def to_utc(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now(**offset) -> str:
    return to_utc(datetime.now(timezone.utc) + timedelta(**offset))


@contextmanager
def connect():
    path = str(config.data_dir() / "platform.db")
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        if path not in _ready:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            if "account_id" not in [column["name"] for column in db.execute("PRAGMA table_info(posts)")]:
                try:
                    db.execute("ALTER TABLE posts ADD COLUMN account_id INTEGER")
                except sqlite3.OperationalError:
                    pass  # another process of the app added it at the same moment
            _ready.add(path)
        with db:
            yield db
    finally:
        db.close()


def rows(sql: str, *args) -> list[dict]:
    with connect() as db:
        return [dict(row) for row in db.execute(sql, args)]


def one(sql: str, *args) -> dict | None:
    found = rows(sql, *args)
    return found[0] if found else None


def run(sql: str, *args) -> int:
    """Execute a write and return the number of changed rows."""
    with connect() as db:
        return db.execute(sql, args).rowcount


def insert(table: str, **values) -> int:
    """Table and column names always come from our own code, never from input."""
    columns, marks = ", ".join(values), ", ".join("?" * len(values))
    with connect() as db:
        return db.execute(f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(values.values())).lastrowid


def notify(message: str, level: str = "info") -> None:
    insert("notifications", level=level, message=message, created_at=now())


@contextmanager
def record(kind: str, request: str):
    """Write an automation history entry around a task. Set entry['result'] inside the block."""
    entry = {"result": "", "status": "done"}
    history_id = insert("history", kind=kind, request=request, status="running", started_at=now())
    try:
        yield entry
    except BaseException as error:
        entry.update(status="failed", result=str(error) or type(error).__name__)
        raise
    finally:
        run("UPDATE history SET status=?, result=?, finished_at=? WHERE id=?",
            entry["status"], entry["result"], now(), history_id)


def preferences() -> list[str]:
    return [row["text"] for row in rows("SELECT text FROM preferences ORDER BY id")]


def email_view(row: dict) -> dict:
    return {**row, "actions": json.loads(row["actions"])}
