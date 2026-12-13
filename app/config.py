from __future__ import annotations

from functools import lru_cache
import os

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google Gemini
    gemini_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    )
    gemini_model: str = "gemini-3.5-flash-lite"

    # Embeddings
    embedding_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 1024

    # Supabase
    supabase_url: str = ""
    supabase_service_role_key: str = Field(
        default="",
        validation_alias=AliasChoices(
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_SECRET_KEY",
        ),
    )

    # Retrieval & Confidence Gate
    top_k: int = 5
    min_confidence: float = 0.65
    min_retrieval_similarity: float = 0.45

    # Security
    allowed_origins: str = (
        "http://127.0.0.1:8000,http://localhost:8000,"
        "http://127.0.0.1:8501,http://localhost:8501"
    )
    jwt_secret: str = ""
    webhook_secret: str = ""
    max_request_bytes: int = 512 * 1024

    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated allowed CORS origins."""
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    if os.getenv("DEPLOYDOCTOR_SKIP_DOTENV") == "1":
        return Settings(_env_file=None)
    return Settings()
