"""Run management endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from apps.api.dependencies import get_config, get_db
from apps.api.schemas.requests import CreateRunRequest
from apps.api.schemas.responses import (
    EventResponse,
    RunDetailResponse,
    RunResponse,
    StepResponse,
    UsageResponse,
)
from libs.domain.config import Settings
from libs.domain.db.models import EventModel, LedgerEventModel, RunModel, StepModel
from libs.domain.enums import RunStatus, StepStatus

router = APIRouter(prefix="/api/v1/runs", tags=["runs"])


@router.post("", response_model=RunResponse, status_code=201)
async def create_run(
    body: CreateRunRequest,
    db: AsyncSession = Depends(get_db),
    config: Settings = Depends(get_config),
) -> RunResponse:
    from libs.registry.loader import scan_agents_dir

    agents = scan_agents_dir(config.agents_dir)
    agents_map = {a.name: a for a in agents}

    # Pick agent
    if body.agent:
        if body.agent not in agents_map:
            raise HTTPException(status_code=400, detail=f"Agent '{body.agent}' not found")
        agent_name = body.agent
    elif agents:
        agent_name = agents[0].name
    else:
        raise HTTPException(status_code=400, detail="No agents available")

    run_id = str(uuid.uuid4())
    step_id = str(uuid.uuid4())

    run = RunModel(
        id=run_id,
        user_task=body.user_task,
        status=RunStatus.CREATED,
        config=body.config,
    )
    db.add(run)

    step = StepModel(
        id=step_id,
        run_id=run_id,
        agent_name=agent_name,
        instruction=body.user_task,
        order=0,
        status=StepStatus.PENDING,
    )
    db.add(step)
    await db.commit()
    await db.refresh(run)

    return RunResponse(
        id=run.id,
        user_task=run.user_task,
        status=run.status,
        config=run.config,
        created_at=run.created_at,
        updated_at=run.updated_at,
    )


@router.get("", response_model=list[RunResponse])
async def list_runs(
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
) -> list[RunResponse]:
    stmt = select(RunModel).order_by(RunModel.created_at.desc()).offset(offset).limit(limit)
    if status:
        stmt = stmt.where(RunModel.status == status)

    result = await db.execute(stmt)
    runs = result.scalars().all()

    return [
        RunResponse(
            id=r.id,
            user_task=r.user_task,
            status=r.status,
            config=r.config,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in runs
    ]


@router.get("/{run_id}", response_model=RunDetailResponse)
async def get_run(run_id: str, db: AsyncSession = Depends(get_db)) -> RunDetailResponse:
    run_result = await db.execute(select(RunModel).where(RunModel.id == run_id))
    run = run_result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")

    steps_result = await db.execute(
        select(StepModel).where(StepModel.run_id == run_id).order_by(StepModel.order)
    )
    steps = steps_result.scalars().all()

    return RunDetailResponse(
        run=RunResponse(
            id=run.id,
            user_task=run.user_task,
            status=run.status,
            config=run.config,
            created_at=run.created_at,
            updated_at=run.updated_at,
        ),
        steps=[
            StepResponse(
                id=s.id,
                agent_name=s.agent_name,
                instruction=s.instruction,
                status=s.status,
                order=s.order,
                started_at=s.started_at,
                completed_at=s.completed_at,
            )
            for s in steps
        ],
    )


@router.post("/{run_id}/pause")
async def pause_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    run = await _get_run_or_404(run_id, db)
    if run.status != RunStatus.RUNNING:
        raise HTTPException(status_code=400, detail="Run is not running")
    run.status = RunStatus.PAUSED
    await db.commit()
    return {"status": "paused"}


@router.post("/{run_id}/resume")
async def resume_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    run = await _get_run_or_404(run_id, db)
    if run.status != RunStatus.PAUSED:
        raise HTTPException(status_code=400, detail="Run is not paused")
    run.status = RunStatus.RUNNING
    await db.commit()
    return {"status": "running"}


@router.post("/{run_id}/cancel")
async def cancel_run(run_id: str, db: AsyncSession = Depends(get_db)) -> dict:
    run = await _get_run_or_404(run_id, db)
    if run.status in (RunStatus.COMPLETED, RunStatus.CANCELLED):
        raise HTTPException(status_code=400, detail=f"Run is already {run.status}")
    run.status = RunStatus.CANCELLED
    await db.commit()
    return {"status": "cancelled"}


@router.get("/{run_id}/events", response_model=list[EventResponse])
async def get_run_events(run_id: str, db: AsyncSession = Depends(get_db)) -> list[EventResponse]:
    result = await db.execute(
        select(EventModel).where(EventModel.run_id == run_id).order_by(EventModel.timestamp)
    )
    events = result.scalars().all()
    return [
        EventResponse(
            id=e.id,
            event_type=e.event_type,
            run_id=e.run_id,
            step_id=e.step_id,
            payload=e.payload or {},
            timestamp=e.timestamp,
        )
        for e in events
    ]


@router.get("/{run_id}/usage", response_model=UsageResponse)
async def get_run_usage(run_id: str, db: AsyncSession = Depends(get_db)) -> UsageResponse:
    result = await db.execute(
        select(LedgerEventModel).where(LedgerEventModel.run_id == run_id)
    )
    ledger_events = result.scalars().all()

    total_in = sum(e.tokens_in or 0 for e in ledger_events)
    total_out = sum(e.tokens_out or 0 for e in ledger_events)
    total_cost = sum(e.cost or 0.0 for e in ledger_events)

    steps = [
        {
            "step_id": e.step_id,
            "model": e.model,
            "tokens_in": e.tokens_in,
            "tokens_out": e.tokens_out,
            "cost": e.cost,
        }
        for e in ledger_events
    ]

    return UsageResponse(
        run_id=run_id,
        total_tokens_in=total_in,
        total_tokens_out=total_out,
        total_cost=total_cost,
        steps=steps,
    )


async def _get_run_or_404(run_id: str, db: AsyncSession) -> RunModel:
    result = await db.execute(select(RunModel).where(RunModel.id == run_id))
    run = result.scalar_one_or_none()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return run
