"""Tests for LLM Service with mocked LiteLLM."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from libs.domain.config import Settings
from libs.runtime.llm_models import LLMError, LLMMessage, RateLimitError
from libs.runtime.llm_service import LLMService


def _make_settings() -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://x:x@localhost/x",
        orchestrator_root_dir="/tmp/test",
        litellm_api_base="",
        litellm_api_key="",
    )


def _mock_response(content: str = "Hello!", tokens_in: int = 10, tokens_out: int = 5) -> MagicMock:
    usage = MagicMock()
    usage.prompt_tokens = tokens_in
    usage.completion_tokens = tokens_out

    choice = MagicMock()
    choice.message.content = content
    choice.finish_reason = "stop"

    resp = MagicMock()
    resp.choices = [choice]
    resp.usage = usage
    return resp


@pytest.mark.asyncio
async def test_complete_success() -> None:
    service = LLMService(settings=_make_settings())

    with (
        patch("litellm.acompletion", new_callable=AsyncMock, return_value=_mock_response()) as mock_call,
        patch("litellm.completion_cost", return_value=0.001),
    ):
        result = await service.complete(
            messages=[LLMMessage(role="user", content="Hi")],
            model="gpt-4o-mini",
        )

    assert result.content == "Hello!"
    assert result.usage.tokens_in == 10
    assert result.usage.tokens_out == 5
    assert result.usage.cost == 0.001
    mock_call.assert_called_once()
    assert mock_call.call_args.kwargs["drop_params"] is True


@pytest.mark.asyncio
async def test_complete_rate_limit() -> None:
    import litellm as litellm_module

    service = LLMService(settings=_make_settings())

    with patch(
        "litellm.acompletion",
        new_callable=AsyncMock,
        side_effect=litellm_module.RateLimitError("rate limited", "openai", "gpt-4o-mini"),
    ):
        with pytest.raises(RateLimitError):
            await service.complete(messages=[LLMMessage(role="user", content="Hi")])


@pytest.mark.asyncio
async def test_usage_extraction() -> None:
    service = LLMService(settings=_make_settings())
    mock_resp = _mock_response(tokens_in=500, tokens_out=200)

    with (
        patch("litellm.acompletion", new_callable=AsyncMock, return_value=mock_resp),
        patch("litellm.completion_cost", return_value=0.0035),
    ):
        result = await service.complete(
            messages=[LLMMessage(role="user", content="Test")],
            model="gpt-4o-mini",
        )

    assert result.usage.tokens_in == 500
    assert result.usage.tokens_out == 200
    assert result.usage.cost == 0.0035


@pytest.mark.asyncio
async def test_complete_retries_openrouter_empty_json_response() -> None:
    service = LLMService(settings=_make_settings())
    transient = RuntimeError(
        "litellm.APIError: APIError: OpenrouterException - Unable to get json response - "
        "Expecting value: line 5 column 1 (char 22), Original Response:"
    )

    with (
        patch("litellm.acompletion", new_callable=AsyncMock, side_effect=[transient, _mock_response("Recovered")]) as mock_call,
        patch("litellm.completion_cost", return_value=0.001),
        patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep,
    ):
        result = await service.complete(messages=[LLMMessage(role="user", content="Hi")])

    assert result.content == "Recovered"
    assert mock_call.await_count == 2
    mock_sleep.assert_awaited_once()


@pytest.mark.asyncio
async def test_complete_raises_retryable_error_after_openrouter_empty_json_retries_exhausted() -> None:
    service = LLMService(settings=_make_settings())
    transient = RuntimeError(
        "litellm.APIError: APIError: OpenrouterException - Unable to get json response - "
        "Expecting value: line 5 column 1 (char 22), Original Response:"
    )

    with (
        patch("litellm.acompletion", new_callable=AsyncMock, side_effect=transient),
        patch("asyncio.sleep", new_callable=AsyncMock) as mock_sleep,
    ):
        with pytest.raises(LLMError) as exc:
            await service.complete(messages=[LLMMessage(role="user", content="Hi")])

    assert exc.value.retryable is True
    assert mock_sleep.await_count == 2
