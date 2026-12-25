"""Post images: a text card drawn locally, or an AI image from Hugging Face."""

import textwrap
import uuid

from PIL import Image, ImageDraw, ImageFont

from .. import config

PALETTES = [("#10192B", "#F5B83D"), ("#0C1F18", "#FF9838"), ("#2A1636", "#8FE3C0"), ("#F3EFE4", "#B3361E")]


def _card(headline: str) -> Image.Image:
    background, accent = PALETTES[len(headline) % len(PALETTES)]
    image = Image.new("RGB", (1080, 1080), background)
    draw = ImageDraw.Draw(image)
    draw.rectangle((90, 110, 250, 124), fill=accent)
    for size in range(120, 35, -6):
        font = ImageFont.load_default(size)
        text = "\n".join(textwrap.wrap(headline, max(8, int(900 / (size * 0.56)))))
        left, top, right, bottom = draw.multiline_textbbox((0, 0), text, font=font, spacing=size * 0.25)
        if right - left <= 900 and bottom - top <= 760:
            break
    draw.multiline_text((90, 190), text, font=font, fill=accent, spacing=size * 0.25)
    return image


def generate(prompt: str, headline: str) -> str:
    """Create a JPEG in the media folder and return its file name."""
    provider = config.get("IMAGE_PROVIDER").lower()
    if provider == "card":
        image = _card(headline.strip()[:140] or "New post")
    elif provider == "huggingface":
        from huggingface_hub import InferenceClient

        token = config.get("HUGGINGFACEHUB_API_TOKEN") or config.get("HF_TOKEN")
        if not token:
            raise RuntimeError("IMAGE_PROVIDER=huggingface needs HUGGINGFACEHUB_API_TOKEN.")
        image = InferenceClient(token=token, timeout=90).text_to_image(
            prompt, model=config.get("HF_IMAGE_MODEL"), width=1024, height=1024)
    else:
        raise RuntimeError(f"Unknown IMAGE_PROVIDER '{provider}'. Use card or huggingface.")
    name = f"{uuid.uuid4().hex}.jpg"
    image.convert("RGB").save(config.media_dir() / name, quality=92)
    return name
