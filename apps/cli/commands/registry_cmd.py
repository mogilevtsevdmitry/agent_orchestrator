"""CLI: orch registry — manage agents."""

from __future__ import annotations

import typer

from apps.cli.formatters import console, print_agent_detail, print_agents_table

app = typer.Typer()


@app.command("scan")
def scan() -> None:
    """Scan agents directory and display found agents."""
    from libs.domain.config import get_settings
    from libs.registry.loader import scan_agents_dir

    settings = get_settings()
    agents_dir = settings.agents_dir

    if not agents_dir.exists():
        console.print(f"[red]Agents directory not found:[/] {agents_dir}")
        console.print("Run [cyan]orch init[/] first.")
        raise typer.Exit(1)

    agents = scan_agents_dir(agents_dir)
    console.print(f"Scanned [cyan]{agents_dir}[/] — found {len(agents)} agent(s)")

    if agents:
        data = [
            {
                "name": a.name,
                "version": a.version,
                "capabilities": a.capabilities,
                "model_name": a.model_profile.model_name,
            }
            for a in agents
        ]
        print_agents_table(data)


@app.command("list")
def list_agents() -> None:
    """List all registered agents."""
    from libs.domain.config import get_settings
    from libs.registry.loader import scan_agents_dir

    settings = get_settings()
    agents = scan_agents_dir(settings.agents_dir)

    if not agents:
        console.print("[dim]No agents found.[/]")
        return

    data = [
        {
            "name": a.name,
            "version": a.version,
            "capabilities": a.capabilities,
            "model_name": a.model_profile.model_name,
        }
        for a in agents
    ]
    print_agents_table(data)


@app.command("show")
def show_agent(
    name: str = typer.Argument(help="Agent name"),
) -> None:
    """Show details of a specific agent."""
    from libs.domain.config import get_settings
    from libs.registry.loader import load_agent_from_dir

    settings = get_settings()
    agent_dir = settings.agents_dir / name

    if not agent_dir.exists():
        console.print(f"[red]Agent '{name}' not found[/] at {agent_dir}")
        raise typer.Exit(1)

    agent = load_agent_from_dir(agent_dir)
    print_agent_detail(
        {
            "name": agent.name,
            "version": agent.version,
            "description": agent.description,
            "capabilities": agent.capabilities,
            "model_name": agent.model_profile.model_name,
            "temperature": agent.model_profile.temperature,
            "max_tokens": agent.model_profile.max_tokens,
            "tool_grants": agent.tool_grants,
            "policies": agent.policies,
        }
    )
