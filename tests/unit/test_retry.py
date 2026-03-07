"""Tests for retry handler."""

import pytest

from libs.engine.retry import RetryHandler, RetryPolicy


class TestRetryPolicy:
    def test_defaults(self) -> None:
        policy = RetryPolicy()
        assert policy.max_attempts == 3
        assert policy.is_retryable("rate_limit")
        assert policy.is_retryable("timeout")
        assert not policy.is_retryable("auth_error")

    def test_exponential_backoff(self) -> None:
        policy = RetryPolicy(backoff_base=1.0, backoff_factor=2.0)
        assert policy.get_delay(1) == 1.0
        assert policy.get_delay(2) == 2.0
        assert policy.get_delay(3) == 4.0


class TestRetryHandler:
    @pytest.mark.asyncio
    async def test_success_first_try(self) -> None:
        handler = RetryHandler(RetryPolicy(max_attempts=3))
        call_count = 0

        async def action():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = await handler.execute_with_retry(action)
        assert result == "ok"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retry_on_retryable_error(self) -> None:
        handler = RetryHandler(RetryPolicy(max_attempts=3, backoff_base=0.01))
        call_count = 0

        class RateLimitError(Exception):
            pass

        async def action():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise RateLimitError("rate limited")
            return "ok"

        result = await handler.execute_with_retry(
            action,
            error_classifier=lambda e: "rate_limit" if isinstance(e, RateLimitError) else "unknown",
        )
        assert result == "ok"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_no_retry_on_non_retryable(self) -> None:
        handler = RetryHandler(RetryPolicy(max_attempts=3))

        async def action():
            raise ValueError("bad input")

        with pytest.raises(ValueError, match="bad input"):
            await handler.execute_with_retry(action)

    @pytest.mark.asyncio
    async def test_max_attempts_exceeded(self) -> None:
        handler = RetryHandler(RetryPolicy(max_attempts=2, backoff_base=0.01))

        class RateLimitError(Exception):
            pass

        async def action():
            raise RateLimitError("rate limited")

        with pytest.raises(RateLimitError):
            await handler.execute_with_retry(
                action,
                error_classifier=lambda e: "rate_limit",
            )
