"""Claude CLI Service — runs Claude Code CLI as subprocess for LLM completions."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import date

from libs.runtime.llm_models import (
    AuthError,
    LLMError,
    LLMMessage,
    LLMResponse,
    LLMUsage,
)
from libs.runtime.llm_models import TimeoutError as LLMTimeoutError

logger = logging.getLogger(__name__)

# Model alias mapping for claude CLI --model flag
_MODEL_ALIASES: dict[str, str] = {
    "claude-sonnet-4-5-20250929": "sonnet",
    "claude-opus-4-5-20250918": "opus",
    "claude-haiku-4-5-20251001": "haiku",
}

# Timeout for CLI subprocess (15 minutes — long reports need more time)
_CLI_TIMEOUT_SECONDS = 900


async def complete_via_cli(
    messages: list[LLMMessage],
    model: str = "sonnet",
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> LLMResponse:
    """Call Claude via the `claude` CLI in print mode.

    Converts messages to a single prompt, invokes `claude -p --output-format json`,
    and parses the JSON response into an LLMResponse.
    """
    # Build prompt from messages
    system_prompt, user_prompt = _build_prompts(messages)

    # Resolve model alias
    cli_model = _MODEL_ALIASES.get(model, model)
    # Strip provider prefixes
    for prefix in ("anthropic/", "claude-cli/"):
        if cli_model.startswith(prefix):
            cli_model = cli_model[len(prefix):]

    cmd = [
        "claude",
        "-p",
        "--output-format", "json",
        "--model", cli_model,
        "--dangerously-skip-permissions",
        "--no-session-persistence",
        "--tools", "",
    ]
    # Inject current date so the model knows the actual year
    date_prefix = f"Сегодня: {date.today().isoformat()}.\n\n"
    if system_prompt:
        cmd.extend(["--system-prompt", date_prefix + system_prompt])
    else:
        cmd.extend(["--system-prompt", date_prefix.strip()])

    logger.info("Claude CLI call: model=%s, prompt_len=%d", cli_model, len(user_prompt))

    # Build env with OAuth token for CLI auth
    env = _build_cli_env()

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        stdout, stderr = await asyncio.wait_for(
            process.communicate(input=user_prompt.encode("utf-8")),
            timeout=_CLI_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError as e:
        raise LLMTimeoutError(
            f"Claude CLI timed out after {_CLI_TIMEOUT_SECONDS}s",
            provider="claude-cli",
        ) from e
    except FileNotFoundError as e:
        raise LLMError(
            "Claude CLI not found. Install with: npm install -g @anthropic-ai/claude-code",
            provider="claude-cli",
            retryable=False,
        ) from e

    raw_stdout = stdout.decode("utf-8", errors="replace").strip()
    err_text = stderr.decode("utf-8", errors="replace").strip()

    if process.returncode != 0:
        # CLI may output error as JSON in stdout or plain text in stderr
        error_detail = err_text or raw_stdout[:500]
        logger.error("Claude CLI failed (code %d): stderr=%s stdout=%s", process.returncode, err_text[:200], raw_stdout[:200])
        if "auth" in error_detail.lower() or "unauthorized" in error_detail.lower():
            raise AuthError(f"Claude CLI auth error: {error_detail}", provider="claude-cli")
        raise LLMError(
            f"Claude CLI exited with code {process.returncode}: {error_detail}",
            provider="claude-cli",
            retryable=False,
        )

    # Parse JSON response
    try:
        data = json.loads(raw_stdout)
    except json.JSONDecodeError as e:
        raise LLMError(
            f"Claude CLI returned invalid JSON: {raw_stdout[:200]}",
            provider="claude-cli",
            retryable=False,
        ) from e

    if data.get("is_error"):
        raise LLMError(
            f"Claude CLI error: {data.get('result', 'unknown error')}",
            provider="claude-cli",
            retryable=False,
        )

    content = data.get("result", "")
    cost = data.get("total_cost_usd", 0.0)

    # Aggregate usage across all models used
    tokens_in = 0
    tokens_out = 0
    model_usage: dict = data.get("modelUsage", {})
    for _model_name, usage in model_usage.items():
        tokens_in += usage.get("inputTokens", 0) + usage.get("cacheReadInputTokens", 0)
        tokens_out += usage.get("outputTokens", 0)

    # Fallback to top-level usage if modelUsage is empty
    if not model_usage:
        top_usage = data.get("usage", {})
        tokens_in = top_usage.get("input_tokens", 0) + top_usage.get("cache_read_input_tokens", 0)
        tokens_out = top_usage.get("output_tokens", 0)

    usage = LLMUsage(
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        cost=cost,
        provider="claude-cli",
        model=cli_model,
    )

    return LLMResponse(
        content=content,
        usage=usage,
        model=f"claude-cli/{cli_model}",
        finish_reason="stop",
    )


def _build_cli_env() -> dict[str, str]:
    """Build environment for the claude CLI subprocess.

    Ensures CLAUDE_CODE_OAUTH_TOKEN is available for auth,
    reading from the current env or from .env / Settings.
    """
    env = os.environ.copy()

    # Always inject token from settings — worker process may not have it in os.environ
    from libs.domain.config import get_settings
    settings = get_settings()
    token = getattr(settings, "claude_cli_oauth_token", "") or ""
    if token:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token

    if "CLAUDE_CODE_OAUTH_TOKEN" not in env:
        logger.warning("CLAUDE_CODE_OAUTH_TOKEN not found — CLI auth will likely fail")

    return env


def _build_prompts(messages: list[LLMMessage]) -> tuple[str, str]:
    """Split messages into a system prompt and a user prompt.

    Returns (system_prompt, user_prompt).
    """
    system_parts: list[str] = []
    conversation_parts: list[str] = []

    for msg in messages:
        if msg.role == "system":
            system_parts.append(msg.content)
        elif msg.role == "user":
            conversation_parts.append(msg.content)
        elif msg.role == "assistant":
            conversation_parts.append(f"[Assistant]: {msg.content}")

    system_prompt = "\n\n".join(system_parts)
    user_prompt = "\n\n".join(conversation_parts) if conversation_parts else "Hello"

    return system_prompt, user_prompt
