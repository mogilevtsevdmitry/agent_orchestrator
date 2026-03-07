"""CLI: orch run — manage runs."""

from __future__ import annotations

import asyncio

import typer

from apps.cli.formatters import console, print_events_table, print_run_detail, print_runs_table

app = typer.Typer()


@app.command("create")
def create(
    task: str = typer.Argument(help="User task description"),
    agent: str | None = typer.Option(None, "--agent", "-a", help="Agent name to use"),
) -> None:
    """Create and execute a new run."""
    asyncio.run(_create_run(task, agent))


async def _create_run(task: str, agent_name: str | None) -> None:
    from libs.domain.config import get_settings
    from libs.domain.db.base import async_session_factory, init_engine
    from libs.domain.db.models import RunModel, StepModel
    from libs.domain.enums import RunStatus, StepStatus
    from libs.engine.executor import SequentialExecutor
    from libs.registry.loader import scan_agents_dir
    from libs.runtime.llm_service import LLMService

    settings = get_settings()
    init_engine(settings.database_url)

    agents = scan_agents_dir(settings.agents_dir)
    if not agents:
        console.print("[red]No agents found.[/] Run [cyan]orch init[/] and add agents.")
        return

    agents_map = {a.name: a for a in agents}

    # Pick agent
    if agent_name:
        if agent_name not in agents_map:
            console.print(f"[red]Agent '{agent_name}' not found[/]")
            return
        selected = agent_name
    else:
        selected = agents[0].name
        console.print(f"Using agent: [cyan]{selected}[/]")

    import uuid

    run_id = str(uuid.uuid4())
    step_id = str(uuid.uuid4())

    async with async_session_factory()() as session:
        # Create run
        run = RunModel(
            id=run_id,
            user_task=task,
            status=RunStatus.CREATED,
        )
        session.add(run)

        # Create single step
        step = StepModel(
            id=step_id,
            run_id=run_id,
            agent_name=selected,
            instruction=task,
            order=0,
            status=StepStatus.PENDING,
        )
        session.add(step)
        await session.flush()

        console.print(f"Created run [dim]{run_id[:12]}...[/]")
        console.print("[yellow]Executing...[/]")

        # Execute
        llm = LLMService(api_base=settings.litellm_api_base, api_key=settings.litellm_api_key)
        executor = SequentialExecutor(session, llm)
        await executor.execute_run(run_id, agents_map)

        await session.refresh(run)
        if run.status == RunStatus.COMPLETED:
            console.print(f"[green]Run completed![/] ID: {run_id[:12]}")
        else:
            console.print(f"[red]Run failed![/] Status: {run.status}")


@app.command("list")
def list_runs() -> None:
    """List all runs."""
    asyncio.run(_list_runs())


async def _list_runs() -> None:
    from sqlalchemy import select

    from libs.domain.config import get_settings
    from libs.domain.db.base import async_session_factory, init_engine
    from libs.domain.db.models import RunModel

    settings = get_settings()
    init_engine(settings.database_url)

    async with async_session_factory()() as session:
        result = await session.execute(select(RunModel).order_by(RunModel.created_at.desc()).limit(20))
        runs = result.scalars().all()

        if not runs:
            console.print("[dim]No runs found.[/]")
            return

        data = [
            {
                "id": r.id,
                "user_task": r.user_task,
                "status": r.status,
                "created_at": str(r.created_at) if r.created_at else "",
            }
            for r in runs
        ]
        print_runs_table(data)


@app.command("status")
def status(
    run_id: str = typer.Argument(help="Run ID"),
) -> None:
    """Show detailed status of a run."""
    asyncio.run(_show_status(run_id))


async def _show_status(run_id: str) -> None:
    from sqlalchemy import select

    from libs.domain.config import get_settings
    from libs.domain.db.base import async_session_factory, init_engine
    from libs.domain.db.models import RunModel, StepModel

    settings = get_settings()
    init_engine(settings.database_url)

    async with async_session_factory()() as session:
        run_result = await session.execute(select(RunModel).where(RunModel.id == run_id))
        run = run_result.scalar_one_or_none()

        if not run:
            console.print(f"[red]Run '{run_id}' not found[/]")
            raise typer.Exit(1)

        steps_result = await session.execute(
            select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order)
        )
        steps = steps_result.scalars().all()

        run_data = {
            "id": run.id,
            "user_task": run.user_task,
            "status": run.status,
            "created_at": str(run.created_at) if run.created_at else "",
            "updated_at": str(run.updated_at) if run.updated_at else "",
        }
        steps_data = [
            {
                "agent_name": s.agent_name,
                "status": s.status,
                "instruction": s.instruction,
            }
            for s in steps
        ]
        print_run_detail(run_data, steps_data)


@app.command("logs")
def logs(
    run_id: str = typer.Argument(help="Run ID"),
) -> None:
    """Show events for a run."""
    asyncio.run(_show_logs(run_id))


async def _show_logs(run_id: str) -> None:
    from sqlalchemy import select

    from libs.domain.config import get_settings
    from libs.domain.db.base import async_session_factory, init_engine
    from libs.domain.db.models import EventModel

    settings = get_settings()
    init_engine(settings.database_url)

    async with async_session_factory()() as session:
        result = await session.execute(
            select(EventModel).where(EventModel.run_id == run_id).order_by(EventModel.timestamp)
        )
        events = result.scalars().all()

        if not events:
            console.print("[dim]No events found for this run.[/]")
            return

        data = [
            {
                "timestamp": str(e.timestamp) if e.timestamp else "",
                "event_type": e.event_type,
                "step_id": e.step_id,
                "payload": e.payload,
            }
            for e in events
        ]
        print_events_table(data)
