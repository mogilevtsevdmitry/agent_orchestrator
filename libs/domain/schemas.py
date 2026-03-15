"""Pydantic schemas for domain entities."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from libs.domain.enums import (
    ApprovalStatus,
    AuthMode,
    AutonomyMode,
    DecisionType,
    EventType,
    FileScope,
    HealthStatus,
    NetworkMode,
    ProviderType,
    RiskLevel,
    RunStatus,
    StepStatus,
    StepType,
    ToolMode,
    WorkItemStatus,
    WorkspaceStatus,
    WriteScope,
)


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


# ── Workspace ─────────────────────────────────────────


class WorkspaceSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    slug: str
    description: str = ""
    status: WorkspaceStatus = WorkspaceStatus.ACTIVE
    root_directory: str
    agents_directory: str
    documents_directory: str = ""
    artifacts_directory: str = ""
    logs_directory: str = ""
    default_provider_id: str | None = None
    default_permission_profile_id: str | None = None
    is_default: bool = False
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ── Provider ──────────────────────────────────────────

class ProviderSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    slug: str
    type: ProviderType
    base_url: str = ""
    auth_mode: AuthMode = AuthMode.API_KEY
    api_key_ref: str = ""
    api_key: str = ""
    enabled: bool = True
    is_default: bool = False
    health_status: HealthStatus = HealthStatus.UNKNOWN
    last_health_check_at: datetime | None = None
    last_health_error: str | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class ProviderModelSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    provider_id: str
    model_name: str
    display_name: str = ""
    enabled: bool = True
    is_default: bool = False
    metadata_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ── Permission Profile ────────────────────────────────


class PermissionProfileSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    slug: str
    description: str = ""
    file_read_scope: FileScope = FileScope.WORKSPACE_ONLY
    file_write_scope: WriteScope = WriteScope.NONE
    allowed_directories_json: list[str] = Field(default_factory=list)
    network_access_mode: NetworkMode = NetworkMode.DENIED
    allowed_domains_json: list[str] = Field(default_factory=list)
    shell_access: bool = False
    tool_access_mode: ToolMode = ToolMode.NONE
    allowed_tools_json: list[str] = Field(default_factory=list)
    requires_approval_for_write: bool = False
    requires_approval_for_network: bool = False
    enabled: bool = True
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


# ── Agent ──────────────────────────────────────────────


class ModelProfile(BaseModel):
    model_name: str = "gpt-4o-mini"
    temperature: float = 0.3
    max_tokens: int = 4096


class AgentSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    name: str
    slug: str | None = None
    description: str = ""
    version: str = "0.0.1"
    role: str = ""
    capabilities: list[str] = Field(default_factory=list)
    model_profile: ModelProfile = Field(default_factory=ModelProfile)
    tool_grants: list[str] = Field(default_factory=list)
    policies: dict[str, Any] = Field(default_factory=dict)
    root_path: str = ""
    working_directory: str = ""
    system_prompt: str = ""
    prompt_source: str = "file"
    provider_id: str | None = None
    model_name: str = ""
    temperature: float = 0.3
    max_tokens: int = 4096
    enabled: bool = True
    tags_json: list[str] = Field(default_factory=list)
    quality_score: float = 0.0
    avg_cost: float = 0.0
    avg_latency: float = 0.0
    total_runs: int = 0
    workspace_id: str | None = None
    permission_profile_id: str | None = None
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
    idempotency_key: str | None = None
    status: RunStatus = RunStatus.CREATED
    pipeline: PipelineSchema | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None
    workspace_id: str | None = None
    parent_run_id: str | None = None
    root_run_id: str | None = None
    pipeline_id: str | None = None
    current_step_order: int = 0
    current_agent_id: str | None = None
    blocked_reason: str | None = None
    retry_count: int = 0
    resume_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)


class WorkItemSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    workspace_id: str | None = None
    parent_work_item_id: str | None = None
    root_work_item_id: str | None = None
    run_id: str | None = None
    title: str
    description: str = ""
    kind: str = "task"
    status: WorkItemStatus = WorkItemStatus.PENDING
    depends_on_json: list[str] = Field(default_factory=list)
    metadata_json: dict[str, Any] = Field(default_factory=dict)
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
    title: str = ""
    duration_ms: int = 0
    validation_status: str = ""
    output_summary: str = ""
    failure_reason: str | None = None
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


# ── Log Event ────────────────────────────────────────


class LogEventSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    run_id: str
    step_id: str | None = None
    agent_id: str | None = None
    level: str = "info"
    event_type: str = ""
    message: str
    payload_json: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_now)


# ── Decision Trace ──────────────────────────────────


class DecisionTraceSchema(BaseModel):
    id: str = Field(default_factory=_uuid)
    run_id: str
    step_id: str | None = None
    decision_type: DecisionType
    summary: str
    reasoning: str
    alternatives: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float | None = None
    risk_level: RiskLevel | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    autonomy_mode: AutonomyMode = AutonomyMode.ASSISTED
    created_at: datetime = Field(default_factory=_now)
