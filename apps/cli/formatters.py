"""Rich table formatters for CLI output."""

from __future__ import annotations

from typing import Any

from rich.console import Console
from rich.table import Table

console = Console()


def print_agents_table(agents: list[dict[str, Any]]) -> None:
    table = Table(title="Agents")
    table.add_column("Name", style="cyan")
    table.add_column("Version", style="dim")
    table.add_column("Capabilities", style="green")
    table.add_column("Model", style="yellow")

    for a in agents:
        caps = ", ".join(a.get("capabilities", []))
        model = a.get("model_name", "default")
        table.add_row(a["name"], a.get("version", ""), caps, model)

    console.print(table)


def print_agent_detail(agent: dict[str, Any]) -> None:
    console.print(f"\n[bold cyan]{agent['name']}[/] v{agent.get('version', '?')}")
    console.print(f"  Description: {agent.get('description', '-')}")
    console.print(f"  Capabilities: {', '.join(agent.get('capabilities', []))}")
    console.print(f"  Model: {agent.get('model_name', 'default')}")
    console.print(f"  Temperature: {agent.get('temperature', '-')}")
    console.print(f"  Max tokens: {agent.get('max_tokens', '-')}")
    console.print(f"  Tool grants: {', '.join(agent.get('tool_grants', []))}")
    if agent.get("policies"):
        console.print(f"  Policies: {agent['policies']}")
    console.print()


def print_runs_table(runs: list[dict[str, Any]]) -> None:
    table = Table(title="Runs")
    table.add_column("ID", style="dim", max_width=12)
    table.add_column("Task", style="cyan", max_width=50)
    table.add_column("Status", style="bold")
    table.add_column("Created", style="dim")

    for r in runs:
        status = _colorize_status(r.get("status", ""))
        table.add_row(r["id"][:12], r.get("user_task", ""), status, r.get("created_at", ""))

    console.print(table)


def print_run_detail(run: dict[str, Any], steps: list[dict[str, Any]]) -> None:
    status = _colorize_status(run.get("status", ""))
    console.print(f"\n[bold]Run[/] {run['id']}")
    console.print(f"  Task: {run.get('user_task', '-')}")
    console.print(f"  Status: {status}")
    console.print(f"  Created: {run.get('created_at', '-')}")
    console.print(f"  Updated: {run.get('updated_at', '-')}")

    if steps:
        console.print("\n[bold]Steps:[/]")
        table = Table()
        table.add_column("#", style="dim")
        table.add_column("Agent", style="cyan")
        table.add_column("Status", style="bold")
        table.add_column("Instruction", max_width=40)

        for i, s in enumerate(steps, 1):
            st = _colorize_status(s.get("status", ""))
            table.add_row(str(i), s.get("agent_name", ""), st, s.get("instruction", ""))

        console.print(table)
    console.print()


def print_events_table(events: list[dict[str, Any]]) -> None:
    table = Table(title="Events")
    table.add_column("Time", style="dim")
    table.add_column("Type", style="cyan")
    table.add_column("Step", style="dim", max_width=12)
    table.add_column("Payload", max_width=50)

    for e in events:
        table.add_row(
            e.get("timestamp", ""),
            e.get("event_type", ""),
            (e.get("step_id") or "")[:12],
            str(e.get("payload", "")),
        )

    console.print(table)


def _colorize_status(status: str) -> str:
    colors = {
        "created": "[dim]created[/]",
        "planning": "[yellow]planning[/]",
        "ready": "[blue]ready[/]",
        "running": "[yellow]running[/]",
        "completed": "[green]completed[/]",
        "failed": "[red]failed[/]",
        "paused": "[magenta]paused[/]",
        "cancelled": "[dim]cancelled[/]",
        "pending": "[dim]pending[/]",
    }
    return colors.get(status, status)
