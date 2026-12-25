import asyncio
import sqlite3

import pytest

from ai_automation_platform import storage
from ai_automation_platform.agents import social
from ai_automation_platform.mcp_servers import social_server
from ai_automation_platform.services import accounts, posts, publishers


@pytest.fixture
def connect(monkeypatch):
    def add(name, platform="linkedin", token="secret-token"):
        monkeypatch.setitem(publishers.IDENTIFY, platform, lambda keys: (f"id-{name}", name))
        return accounts.connect(platform, {"access_token": token})
    return add


def test_keys_are_encrypted_and_never_listed(connect, sandbox):
    account = connect("Me")
    assert set(account) == {"id", "platform", "name"} and "secret-token" not in str(accounts.all_accounts())
    stored = storage.one("SELECT keys FROM accounts")["keys"]
    assert "secret-token" not in stored
    assert accounts.load(account["id"])["keys"]["access_token"] == "secret-token"


def test_connecting_again_replaces_the_keys(connect):
    first = connect("Me")
    assert connect("Me", token="new")["id"] == first["id"]
    assert accounts.load(first["id"])["keys"]["access_token"] == "new"


def test_missing_keys():
    with pytest.raises(ValueError, match="Access token"):
        accounts.connect("linkedin", {})


def test_posts_go_to_the_chosen_account(connect, fake_llm, monkeypatch):
    me, team = connect("Me"), connect("Team")
    [default] = asyncio.run(social.create("AI", ["linkedin"]))
    [chosen] = asyncio.run(social.create("AI", ["linkedin"], account_ids=[team["id"]]))
    [other] = asyncio.run(social.create("AI", ["x"]))
    assert (default["account_id"], chosen["account_id"], other["account_id"]) == (me["id"], team["id"], None)

    sent = []
    monkeypatch.setitem(social_server.PUBLISHERS, "linkedin", lambda account, text, image: sent.append(account["name"]) or "https://post")
    with pytest.raises(ValueError):
        social_server.publish_post(chosen["id"])
    posts.approve(chosen["id"], chosen["content"], team["id"])
    assert social_server.publish_post(chosen["id"])["status"] == "published" and sent == ["Team"]


def test_another_account_needs_new_approval(connect):
    me, team = connect("Me"), connect("Team")
    post = posts.create("linkedin", "t", "text", account_id=me["id"])
    with pytest.raises(ValueError):
        posts.approve(post["id"], "text", team["id"])  # not the account the user saw
    posts.approve(post["id"], "text", me["id"])
    assert posts.set_account(post["id"], team["id"])["status"] == "draft"
    with pytest.raises(ValueError):
        posts.set_account(posts.create("x", "t", "text")["id"], me["id"])


def test_removing_an_account_stops_its_posts(connect):
    me = connect("Me")
    post = posts.create("linkedin", "t", "text", account_id=me["id"])
    posts.approve(post["id"], "text", me["id"])
    accounts.remove(me["id"])
    post = posts.get(post["id"])
    assert post["status"] == "draft" and post["account_id"] is None


def test_older_database_is_upgraded(sandbox):
    old = storage.SCHEMA.replace("account_id INTEGER, ", "")
    db = sqlite3.connect(sandbox / "platform.db")
    db.executescript(old)
    db.close()
    assert posts.create("x", "t", "text")["account_id"] is None
