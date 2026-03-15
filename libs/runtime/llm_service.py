"""LLM Service — wrapper over LiteLLM for unified model calls."""

from __future__ import annotations

import asyncio
from contextlib import suppress
from typing import Any

import litellm

from libs.domain.config import Settings, get_settings
from libs.runtime.llm_models import (
    AuthError,
    LLMError,
    LLMMessage,
    LLMResponse,
    LLMUsage,
    RateLimitError,
)
from libs.runtime.llm_models import TimeoutError as LLMTimeoutError


class LLMService:
    """Unified LLM client using LiteLLM SDK.

    LiteLLM routes calls directly to providers (OpenAI, Anthropic, etc.)
    using their API keys from environment variables.
    No proxy server required — just set OPENAI_API_KEY / ANTHROPIC_API_KEY.
    Optionally, set LITELLM_API_BASE to use a LiteLLM proxy.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        # Reduce noisy provider hint warnings in worker logs.
        litellm.suppress_debug_info = True
        litellm.set_verbose = False
        # Point LiteLLM at proxy only if explicitly configured
        if self.settings.litellm_api_base:
            litellm.api_base = self.settings.litellm_api_base
        if self.settings.litellm_api_key:
            litellm.api_key = self.settings.litellm_api_key

    async def complete(
        self,
        messages: list[LLMMessage],
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        **kwargs: Any,
    ) -> LLMResponse:
        """Call LLM via LiteLLM and return normalized response with usage."""
        model_name = model or self.settings.default_model

        # Route claude-cli provider to subprocess instead of litellm
        is_claude_cli = (
            kwargs.pop("_claude_cli", False)
            or model_name.startswith("claude-cli/")
        )
        if is_claude_cli:
            from libs.runtime.claude_cli_service import complete_via_cli
            return await complete_via_cli(
                messages=messages,
                model=model_name,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        formatted_messages = [{"role": m.role, "content": m.content} for m in messages]
        max_attempts = 3

        for attempt in range(max_attempts):
            try:
                response = await litellm.acompletion(
                    model=model_name,
                    messages=formatted_messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    drop_params=True,
                    **kwargs,
                )
                break
            except litellm.RateLimitError as e:
                raise RateLimitError(str(e), provider=model_name) from e
            except litellm.Timeout as e:
                raise LLMTimeoutError(str(e), provider=model_name) from e
            except litellm.AuthenticationError as e:
                raise AuthError(str(e), provider=model_name) from e
            except litellm.BadRequestError as e:
                raise LLMError(str(e), provider=model_name, retryable=False) from e
            except Exception as e:
                message = str(e)
                retryable = self._is_retryable_provider_response_error(message)
                if retryable and attempt < max_attempts - 1:
                    await asyncio.sleep(0.4 * (attempt + 1))
                    continue
                raise LLMError(message, provider=model_name, retryable=retryable) from e

        # Extract usage
        usage_data = response.usage  # type: ignore[union-attr]
        tokens_in = getattr(usage_data, "prompt_tokens", 0) or 0
        tokens_out = getattr(usage_data, "completion_tokens", 0) or 0

        # Extract cost from LiteLLM's hidden params
        cost = 0.0
        with suppress(Exception):
            cost = litellm.completion_cost(completion_response=response)

        content = response.choices[0].message.content or ""  # type: ignore[union-attr]
        finish_reason = response.choices[0].finish_reason or ""  # type: ignore[union-attr]

        usage = LLMUsage(
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost=cost,
            provider=model_name.split("/")[0] if "/" in model_name else "litellm",
            model=model_name,
        )

        return LLMResponse(
            content=content,
            usage=usage,
            model=model_name,
            finish_reason=finish_reason,
        )

    def _is_retryable_provider_response_error(self, message: str) -> bool:
        normalized = (message or "").strip().lower()
        if not normalized:
            return False
        return (
            "unable to get json response" in normalized
            or "openrouterexception" in normalized and "original response" in normalized
        )
