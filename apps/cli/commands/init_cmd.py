"""CLI: orch init — initialize orchestrator root directory."""

from __future__ import annotations

from pathlib import Path

import typer

from apps.cli.formatters import console

app = typer.Typer()


@app.command("init")
def init(
    root_dir: Path | None = typer.Option(None, "--root-dir", "-d", help="Root directory path"),
) -> None:
    """Initialize orchestrator root directory with required structure."""
    from libs.domain.config import get_settings

    settings = get_settings()
    if root_dir:
        settings.orchestrator_root_dir = root_dir.expanduser().resolve()

    target = settings.orchestrator_root_dir
    console.print(f"Initializing orchestrator at [cyan]{target}[/]")

    settings.ensure_dirs()

    # Create config directory
    config_dir = target / "config"
    config_dir.mkdir(parents=True, exist_ok=True)

    console.print("[green]Done![/] Directory structure created:")
    console.print(f"  {target}/agents/       — agent definitions")
    console.print(f"  {target}/storage/      — artifacts and logs")
    console.print(f"  {target}/config/       — configuration files")
