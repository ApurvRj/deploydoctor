from __future__ import annotations

from functools import lru_cache
from typing import TypeVar

from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel

from app.config import get_settings

T = TypeVar("T", bound=BaseModel)


@lru_cache(maxsize=1)
def get_chat_model() -> ChatGoogleGenerativeAI:
    """Create and cache the Gemini chat model."""
    settings = get_settings()
    if not settings.gemini_api_key:
        raise ValueError(
            "GEMINI_API_KEY (or GOOGLE_API_KEY) must be set in environment / .env"
        )
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
    )


def get_structured_llm(schema: type[T]):
    """Return a structured-output Gemini runnable bound to a Pydantic schema."""
    return get_chat_model().with_structured_output(schema, method="json_schema")
