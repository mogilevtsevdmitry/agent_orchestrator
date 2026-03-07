"""CLI: orch config — show configuration."""

from __future__ import annotations

import typer

from apps.cli.formatters import console

app = typer.Typer()


@app.command("show")
def show() -> None:
    """Show current configuration settings."""
    from libs.domain.config import get_settings

    settings = get_settings()

    console.print("\n[bold]Current Configuration[/]\n")
    console.print(f"  Root directory:   [cyan]{settings.orchestrator_root_dir}[/]")
    console.print(f"  Agents directory: [cyan]{settings.agents_dir}[/]")
    console.print(f"  Artifacts dir:    [cyan]{settings.artifacts_dir}[/]")
    console.print(f"  Logs directory:   [cyan]{settings.logs_dir}[/]")
    console.print(f"  Default model:    [yellow]{settings.default_model}[/]")
    console.print(f"  Database URL:     [dim]{_mask_url(settings.database_url)}[/]")
    console.print(f"  Redis URL:        [dim]{settings.redis_url}[/]")
    console.print(f"  LiteLLM base:     [dim]{settings.litellm_api_base}[/]")
    console.print()


def _mask_url(url: str) -> str:
    """Mask password in database URL."""
    import re

    return re.sub(r"://([^:]+):([^@]+)@", r"://\1:***@", url)
