"""LLM request/response models."""

from __future__ import annotations

from pydantic import BaseModel


class LLMMessage(BaseModel):
    role: str  # system, user, assistant
    content: str


class LLMUsage(BaseModel):
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    provider: str = ""
    model: str = ""


class LLMResponse(BaseModel):
    content: str
    usage: LLMUsage
    model: str = ""
    finish_reason: str = ""


class LLMError(Exception):
    """Base LLM error."""

    def __init__(self, message: str, provider: str = "", retryable: bool = False) -> None:
        self.provider = provider
        self.retryable = retryable
        super().__init__(message)


class RateLimitError(LLMError):
    """Rate limit exceeded."""

    def __init__(self, message: str = "Rate limit exceeded", provider: str = "") -> None:
        super().__init__(message, provider=provider, retryable=True)


class TimeoutError(LLMError):
    """Request timed out."""

    def __init__(self, message: str = "Request timed out", provider: str = "") -> None:
        super().__init__(message, provider=provider, retryable=True)


class AuthError(LLMError):
    """Authentication failed."""

    def __init__(self, message: str = "Authentication failed", provider: str = "") -> None:
        super().__init__(message, provider=provider, retryable=False)
