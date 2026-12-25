import pytest

from ai_automation_platform import storage
from ai_automation_platform.agents import email, research, social, supervisor


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    """Every test has its own database, the sample inbox and simulated publishing."""
    for name, value in {"PLATFORM_DATA_DIR": str(tmp_path), "EMAIL_MODE": "demo",
                        "IMAGE_PROVIDER": "card", "APP_TIMEZONE": "Asia/Kolkata"}.items():
        monkeypatch.setenv(name, value)
    return tmp_path


@pytest.fixture
def fake_llm(monkeypatch):
    """Answers by schema name. A value can be an answer or a function of the user prompt."""
    answers = {"Draft": social.Draft(text="A clear post.", hashtags=["AI", "#Python"], headline="Hello", image_prompt="a desk")}

    async def ask(schema, system, user):
        answer = answers[schema.__name__]
        return answer(user) if callable(answer) and not isinstance(answer, type) else answer

    for module in (email, research, social, supervisor):
        monkeypatch.setattr(module, "ask", ask)
    return answers


@pytest.fixture
def notices():
    return lambda: [row["message"] for row in storage.rows("SELECT message FROM notifications ORDER BY id")]
