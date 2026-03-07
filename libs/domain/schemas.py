"""Pydantic schemas for domain entities."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from libs.domain.enums import (
    ApprovalStatus,
    EventType,
    RunStatus,
    StepStatus,
    StepType,
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


# ── Agent ──────────────────────────────────────────────


class ModelProfile(BaseModel):
    model_name: str = "gpt-4o-mini"
    temperature: float = 0.3
    max_tokens: int = 4096


class AgentSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    description: str = ""
    version: str = "0.0.1"
    capabilities: list[str] = Field(default_factory=list)
    model_profile: ModelProfile = Field(default_factory=ModelProfile)
    tool_grants: list[str] = Field(default_factory=list)
    policies: dict[str, Any] = Field(default_factory=dict)
    root_path: str = ""
    quality_score: float = 0.0
    avg_cost: float = 0.0
    avg_latency: float = 0.0
    total_runs: int = 0
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ── Pipeline ───────────────────────────────────────────


class PipelineNode(BaseModel):
    step_id: str = Field(default_factory=_uuid)
    agent_name: str = ""
    step_type: StepType = StepType.AGENT_STEP
    instruction: str = ""
    dependencies: list[str] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


class PipelineSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str = ""
    nodes: list[PipelineNode] = Field(default_factory=list)


# ── Run ────────────────────────────────────────────────


class RunSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    user_task: str
    status: RunStatus = RunStatus.CREATED
    pipeline: PipelineSchema | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ── Step ───────────────────────────────────────────────


class StepSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    run_id: str
    agent_id: str | None = None
    agent_name: str = ""
    step_type: StepType = StepType.AGENT_STEP
    order: int = 0
    status: StepStatus = StepStatus.PENDING
    instruction: str = ""
    dependencies: list[str] = Field(default_factory=list)
    input_data: dict[str, Any] = Field(default_factory=dict)
    output_data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    retry_count: int = 0
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime = Field(default_factory=_now)


# ── Task ───────────────────────────────────────────────


class TaskSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    step_id: str
    instruction: str
    acceptance_criteria: str = ""
    inputs: dict[str, Any] = Field(default_factory=dict)


# ── Artifact ──────────────────────────────────────────


class ArtifactSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    step_id: str
    run_id: str
    path: str
    checksum: str = ""
    mime_type: str = "text/plain"
    size_bytes: int = 0
    tags: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_now)


# ── Ledger Event ──────────────────────────────────────


class LedgerEventSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    run_id: str
    step_id: str
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0.0
    provider: str = ""
    model: str = ""
    created_at: datetime = Field(default_factory=_now)


# ── Approval ──────────────────────────────────────────


class ApprovalSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    step_id: str
    run_id: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    reviewer: str | None = None
    comment: str | None = None
    decided_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime = Field(default_factory=_now)


# ── Event ─────────────────────────────────────────────


class EventSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    event_type: EventType
    run_id: str | None = None
    step_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    correlation_id: str | None = None
    timestamp: datetime = Field(default_factory=_now)
