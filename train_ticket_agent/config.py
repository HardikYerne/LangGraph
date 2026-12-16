"""Environment-backed settings for the train ticket assistant."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    hf_token: str | None
    hf_model_id: str | None
    hf_provider: str | None
    hf_embedding_model: str

    @classmethod
    def from_env(cls) -> "Settings":
        token = (
            os.getenv("HUGGINGFACEHUB_API_TOKEN")
            or os.getenv("HF_TOKEN")
            or ""
        ).strip() or None
        model_id = os.getenv("HF_MODEL_ID", "").strip() or None
        provider = os.getenv("HF_PROVIDER", "").strip() or None
        embedding_model = os.getenv(
            "HF_EMBEDDING_MODEL",
            "Qwen/Qwen3-Embedding-8B",
        ).strip()

        # Hugging Face's chat-completion router accepts a provider suffix in the
        # model name, such as organization/model:provider.
        if model_id and provider and provider.lower() != "auto" and ":" not in model_id:
            model_id = f"{model_id}:{provider}"

        return cls(
            hf_token=token,
            hf_model_id=model_id,
            hf_provider=provider,
            hf_embedding_model=embedding_model,
        )
