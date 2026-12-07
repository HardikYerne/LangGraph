"""Environment-backed settings for the train ticket assistant."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    hf_token: str
    hf_model_id: str
    hf_provider: str | None
    hf_embedding_model: str

    @classmethod
    def from_env(cls) -> "Settings":
        token = os.getenv("HUGGINGFACEHUB_API_TOKEN") or os.getenv("HF_TOKEN") or ""
        model_id = os.getenv("HF_MODEL_ID", "").strip()
        provider = os.getenv("HF_PROVIDER", "").strip() or None
        embedding_model = os.getenv(
            "HF_EMBEDDING_MODEL",
            "sentence-transformers/all-MiniLM-L6-v2",
        ).strip()

        if not token:
            raise RuntimeError(
                "Set HUGGINGFACEHUB_API_TOKEN (or HF_TOKEN) in your environment or .env file."
            )
        if not model_id:
            raise RuntimeError(
                "Set HF_MODEL_ID to a text-generation model available to your Hugging Face account."
            )

        return cls(
            hf_token=token,
            hf_model_id=model_id,
            hf_provider=provider,
            hf_embedding_model=embedding_model,
        )
