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

    # Create example agent if agents dir is empty
    agents_dir = settings.agents_dir
    if not any(agents_dir.iterdir()) if agents_dir.exists() else True:
        _create_example_agent(agents_dir)

    console.print("[green]Done![/] Directory structure created:")
    console.print(f"  {target}/agents/       — agent definitions")
    console.print(f"  {target}/storage/      — artifacts and logs")
    console.print(f"  {target}/config/       — configuration files")


def _create_example_agent(agents_dir: Path) -> None:
    example_dir = agents_dir / "example"
    example_dir.mkdir(parents=True, exist_ok=True)

    (example_dir / "agent.yaml").write_text(
        "name: example\n"
        "description: Example agent for getting started\n"
        "capabilities: [coding]\n"
        "model_profile:\n"
        "  model_name: gpt-4o-mini\n"
        "  temperature: 0.3\n"
        "  max_tokens: 4096\n"
    )

    (example_dir / "system_prompt.md").write_text(
        "You are a helpful assistant.\n\nFollow the instructions carefully.\n"
    )

    console.print("  Created example agent in agents/example/")
