"""Official platform APIs.

PUBLISHERS send a post with an account and return its address, if known.
IDENTIFY checks access keys and returns the id and name of the account they belong to.
"""

import re
import time

import httpx
from requests_oauthlib import OAuth1Session

from .. import config

HASHTAG = re.compile(r"(?<!\w)#(\w+)")
RESERVED = re.compile(r"([\\|{}@\[\]()<>#*_~])")


class PublishError(RuntimeError):
    pass


def _checked(response):
    if response.status_code == 401:
        raise PublishError("The platform refused the access keys. They may be wrong or expired. Connect the account again under Accounts with new keys.")
    if response.status_code >= 400:
        raise PublishError(f"{response.status_code} from {response.url.host if hasattr(response.url, 'host') else 'X'}: "
                           f"{response.text[:300]}")
    return response


def linkedin_text(text: str) -> str:
    """LinkedIn 'little text': escape reserved characters and mark hashtags."""
    parts, last = [], 0
    for match in HASHTAG.finditer(text):
        parts += [RESERVED.sub(r"\\\1", text[last:match.start()]),
                  r"{hashtag|\#|" + RESERVED.sub(r"\\\1", match[1]) + "}"]
        last = match.end()
    return "".join(parts) + RESERVED.sub(r"\\\1", text[last:])


def _bearer(keys: dict) -> dict:
    return {"Authorization": f"Bearer {keys['access_token']}"}


def linkedin(account: dict, text: str, image: str | None) -> str | None:
    author = account["external_id"]
    headers = {**_bearer(account["keys"]), "LinkedIn-Version": config.get("LINKEDIN_VERSION"),
               "X-Restli-Protocol-Version": "2.0.0"}
    body = {"author": author, "commentary": linkedin_text(text), "visibility": "PUBLIC",
            "distribution": {"feedDistribution": "MAIN_FEED", "targetEntities": [],
                             "thirdPartyDistributionChannels": []},
            "lifecycleState": "PUBLISHED", "isReshareDisabledByAuthor": False}
    with httpx.Client(base_url="https://api.linkedin.com/rest", headers=headers, timeout=60) as client:
        if image:
            upload = _checked(client.post("/images?action=initializeUpload",
                                          json={"initializeUploadRequest": {"owner": author}})).json()["value"]
            _checked(client.put(upload["uploadUrl"], content=(config.media_dir() / image).read_bytes()))
            body["content"] = {"media": {"id": upload["image"], "altText": "Image for this post"}}
        post_id = _checked(client.post("/posts", json=body)).headers.get("x-restli-id")
    return f"https://www.linkedin.com/feed/update/{post_id}" if post_id else None


def _graph() -> str:
    return f"https://graph.facebook.com/{config.get('GRAPH_VERSION')}"


def facebook(account: dict, text: str, image: str | None) -> str | None:
    page, headers = account["external_id"], _bearer(account["keys"])
    if image:
        with open(config.media_dir() / image, "rb") as file:
            response = httpx.post(f"{_graph()}/{page}/photos", headers=headers, data={"caption": text},
                                  files={"source": file}, timeout=60)
    else:
        response = httpx.post(f"{_graph()}/{page}/feed", headers=headers, data={"message": text}, timeout=60)
    data = _checked(response).json()
    return f"https://www.facebook.com/{data.get('post_id') or data['id']}"


def instagram(account: dict, text: str, image: str | None) -> str | None:
    if not image:
        raise PublishError("Instagram posts need an image.")
    user, public = account["external_id"], account["keys"]["media_url"]
    with httpx.Client(headers=_bearer(account["keys"]), timeout=60) as client:
        container = _checked(client.post(f"{_graph()}/{user}/media", data={
            "image_url": f"{public.rstrip('/')}/{image}", "caption": text})).json()["id"]
        for _ in range(20):
            state = _checked(client.get(f"{_graph()}/{container}", params={"fields": "status_code"})).json()
            if state.get("status_code") == "FINISHED":
                break
            if state.get("status_code") in ("ERROR", "EXPIRED"):
                raise PublishError("Instagram could not process the image.")
            time.sleep(3)
        else:
            raise PublishError("Instagram took too long to process the image.")
        media = _checked(client.post(f"{_graph()}/{user}/media_publish", data={"creation_id": container})).json()["id"]
        details = client.get(f"{_graph()}/{media}", params={"fields": "permalink"})
    return details.json().get("permalink") if details.is_success else None


def _x_session(keys: dict) -> OAuth1Session:
    return OAuth1Session(keys["api_key"], keys["api_secret"], keys["access_token"], keys["access_secret"])


def x(account: dict, text: str, image: str | None) -> str | None:
    session = _x_session(account["keys"])
    body: dict = {"text": text}
    if image:
        with open(config.media_dir() / image, "rb") as file:
            uploaded = _checked(session.post("https://api.x.com/2/media/upload", files={"media": file},
                                             data={"media_category": "tweet_image"}, timeout=60)).json()
        body["media"] = {"media_ids": [uploaded["data"]["id"]]}
    created = _checked(session.post("https://api.x.com/2/tweets", json=body, timeout=60)).json()
    return f"https://x.com/i/web/status/{created['data']['id']}"


def identify_linkedin(keys: dict) -> tuple[str, str]:
    if author := keys["author_urn"]:
        if not re.fullmatch(r"urn:li:organization:\d+", author):
            raise ValueError("The company page must look like urn:li:organization:12345.")
        return author, f"Company page {author.rsplit(':', 1)[1]}"  # reading its name needs more permissions
    person = _checked(httpx.get("https://api.linkedin.com/v2/userinfo", headers=_bearer(keys), timeout=30)).json()
    return f"urn:li:person:{person['sub']}", person.get("name") or "LinkedIn profile"


def identify_facebook(keys: dict) -> tuple[str, str]:
    # Only Pages have a category, so the token of a personal profile is refused here.
    page = _checked(httpx.get(f"{_graph()}/me", params={"fields": "id,name,category"}, headers=_bearer(keys), timeout=30)).json()
    return page["id"], page["name"]


def identify_instagram(keys: dict) -> tuple[str, str]:
    page = _checked(httpx.get(f"{_graph()}/me", params={"fields": "instagram_business_account{id,username}"},
                              headers=_bearer(keys), timeout=30)).json()
    if not (user := page.get("instagram_business_account")):
        raise PublishError("This Facebook Page has no linked Instagram professional account.")
    return user["id"], f"@{user['username']}"


def identify_x(keys: dict) -> tuple[str, str]:
    user = _checked(_x_session(keys).get("https://api.x.com/2/users/me", timeout=30)).json()["data"]
    return user["id"], f"@{user['username']}"


IDENTIFY = {"linkedin": identify_linkedin, "facebook": identify_facebook, "instagram": identify_instagram, "x": identify_x}
PUBLISHERS = {"linkedin": linkedin, "facebook": facebook, "instagram": instagram, "x": x}
