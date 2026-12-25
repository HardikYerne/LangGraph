"""Settings, read from the environment each time so tests and tools can override them."""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from tzlocal import get_localzone

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT_DIR = PACKAGE_DIR.parent

load_dotenv(PACKAGE_DIR / ".env")
load_dotenv(ROOT_DIR / ".env")

DEFAULTS = {
    "GEMINI_MODEL": "gemini-3.1-flash-lite",
    "IMAGE_PROVIDER": "card",
    "HF_IMAGE_MODEL": "black-forest-labs/FLUX.1-schnell",
    "EMAIL_MODE": "demo",
    "LINKEDIN_VERSION": "202611",
    "GRAPH_VERSION": "v27.0",
    "PORT": "8010",
}


def get(name: str) -> str:
    return (os.getenv(name) or "").strip() or DEFAULTS.get(name, "")


def require(*names: str) -> list[str]:
    missing = [name for name in names if not get(name)]
    if missing:
        raise RuntimeError(f"Missing settings in .env: {', '.join(missing)}")
    return [get(name) for name in names]


def data_dir() -> Path:
    """Runtime files: database, images, queue, Gmail token. Ignored by git."""
    path = Path(get("PLATFORM_DATA_DIR") or PACKAGE_DIR / "var")
    path.mkdir(parents=True, exist_ok=True)
    return path


def media_dir() -> Path:
    path = data_dir() / "media"
    path.mkdir(exist_ok=True)
    return path


def timezone():
    name = get("APP_TIMEZONE")
    return ZoneInfo(name) if name else get_localzone()
