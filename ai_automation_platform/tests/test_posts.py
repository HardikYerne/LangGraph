from datetime import timedelta

import pytest

from ai_automation_platform import schedules
from ai_automation_platform.agents import social
from ai_automation_platform.services import images, posts, publishers


def test_edit_removes_approval():
    post = posts.create("x", "topic", "first")
    assert posts.approve(post["id"], "first", None)["status"] == "approved"
    assert posts.edit(post["id"], "second")["status"] == "draft"


def test_approval_needs_the_text_the_user_saw():
    post = posts.create("x", "topic", "first")
    posts.edit(post["id"], "changed elsewhere")
    with pytest.raises(ValueError):
        posts.approve(post["id"], "first", None)


def test_only_approved_posts_can_be_claimed_and_only_once():
    post = posts.create("x", "topic", "text")
    with pytest.raises(ValueError):
        posts.claim(post["id"])
    posts.approve(post["id"], "text", None)
    posts.claim(post["id"])
    for change in (posts.claim, posts.cancel, lambda post_id: posts.edit(post_id, "new")):
        with pytest.raises(ValueError):
            change(post["id"])


def test_limits():
    with pytest.raises(ValueError):
        posts.create("x", "topic", "a" * 281)
    assert posts.length("hi 🎉", "x") == 5


def test_hashtags_are_dropped_to_fit():
    draft = social.Draft(text="a" * 270, hashtags=["one", "two", "three"], headline="", image_prompt="")
    assert social.assemble(draft, "x") == "a" * 270 + "\n\n#one"


def test_past_time_is_refused():
    with pytest.raises(ValueError):
        schedules.parse_future((schedules.local_now() - timedelta(minutes=1)).isoformat())


def test_linkedin_escaping():
    assert publishers.linkedin_text("Hi (you) #AI_Dev c#") == r"Hi \(you\) {hashtag|\#|AI\_Dev} c\#"


def test_card_image(sandbox):
    name = images.generate("unused", "A rather long headline that needs several lines to fit on the card")
    assert (sandbox / "media" / name).read_bytes()[:2] == b"\xff\xd8"


def test_publishers_send_the_documented_requests(monkeypatch):
    import httpx

    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(201, headers={"x-restli-id": "urn:li:share:1"}, json={"id": "7_8"})

    real = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **options: real(**options, transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(httpx, "post", lambda url, headers, data, timeout: httpx.Client(headers=headers).post(url, data=data))
    account = {"external_id": "9", "keys": {"access_token": "secret"}}
    assert publishers.linkedin(account, "Hello", None).endswith("urn:li:share:1")
    assert str(sent[0].url) == "https://api.linkedin.com/rest/posts" and sent[0].headers["LinkedIn-Version"]
    assert publishers.facebook(account, "Hello", None) == "https://www.facebook.com/7_8"
    assert sent[1].headers["Authorization"] == "Bearer secret" and "/9/feed" in str(sent[1].url)
    with pytest.raises(publishers.PublishError):
        publishers.instagram(account, "Hello", None)
