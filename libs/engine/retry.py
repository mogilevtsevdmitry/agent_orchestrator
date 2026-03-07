"""Retry policies for step execution."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field


@dataclass
class RetryPolicy:
    """Configuration for retry behavior."""

    max_attempts: int = 3
    backoff_base: float = 1.0
    backoff_factor: float = 2.0
    retryable_errors: list[str] = field(default_factory=lambda: ["rate_limit", "timeout"])

    def get_delay(self, attempt: int) -> float:
        """Calculate exponential backoff delay."""
        return self.backoff_base * (self.backoff_factor ** (attempt - 1))

    def is_retryable(self, error_type: str) -> bool:
        return error_type in self.retryable_errors


class RetryHandler:
    """Handles retry logic for step execution."""

    def __init__(self, policy: RetryPolicy | None = None) -> None:
        self.policy = policy or RetryPolicy()

    async def execute_with_retry(self, coro_factory, error_classifier=None):
        """Execute an async callable with retry logic.

        Args:
            coro_factory: Callable that returns a new coroutine each call.
            error_classifier: Optional callable(Exception) -> str returning error type.
        """
        last_error: Exception | None = None

        for attempt in range(1, self.policy.max_attempts + 1):
            try:
                return await coro_factory()
            except Exception as e:
                last_error = e
                error_type = error_classifier(e) if error_classifier else _classify_error(e)

                if attempt >= self.policy.max_attempts or not self.policy.is_retryable(error_type):
                    raise

                delay = self.policy.get_delay(attempt)
                await asyncio.sleep(delay)

        raise last_error  # type: ignore[misc]


def _classify_error(e: Exception) -> str:
    """Classify error by type name."""
    name = type(e).__name__.lower()
    if "ratelimit" in name:
        return "rate_limit"
    if "timeout" in name:
        return "timeout"
    return "unknown"
