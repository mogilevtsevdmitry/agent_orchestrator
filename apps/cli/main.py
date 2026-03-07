"""Agent Orchestrator CLI."""

import typer

from apps.cli.commands.config_cmd import app as config_app
from apps.cli.commands.init_cmd import init
from apps.cli.commands.registry_cmd import app as registry_app
from apps.cli.commands.run_cmd import app as run_app

app = typer.Typer(
    name="orch",
    help="Agent Orchestrator — manage AI agents, pipelines, and runs.",
    no_args_is_help=True,
)

# Top-level commands
app.command("init")(init)

# Command groups
app.add_typer(config_app, name="config", help="Configuration management")
app.add_typer(registry_app, name="registry", help="Agent registry operations")
app.add_typer(run_app, name="run", help="Run management")

if __name__ == "__main__":
    app()
