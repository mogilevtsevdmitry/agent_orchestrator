"""API response schemas."""
# ruff: noqa: TC003

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AgentResponse(BaseModel):
    name: str
    version: str
    description: str
    capabilities: list[str]
    model_name: str
    temperature: float
    max_tokens: int


class AgentDetailResponse(BaseModel):
    id: str
    name: str
    slug: str | None = None
    description: str = ""
    version: str = "0.0.1"
    role: str = ""
    capabilities: list[str] = []
    system_prompt: str = ""
    prompt_source: str = "file"
    provider_id: str | None = None
    model_name: str = ""
    temperature: float = 0.3
    max_tokens: int = 4096
    enabled: bool = True
    tags_json: list[str] = []
    tool_grants: list[str] = []
    policies: dict[str, Any] = {}
    workspace_id: str | None = None
    permission_profile_id: str | None = None
    working_directory: str = ""
    root_path: str = ""
    quality_score: float = 0.0
    avg_cost: float = 0.0
    avg_latency: float = 0.0
    total_runs: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RunResponse(BaseModel):
    id: str
    user_task: str
    display_title: str | None = None
    idempotency_key: str | None = None
    status: str
    config: dict[str, Any] | None = None
    workspace_id: str | None = None
    parent_run_id: str | None = None
    root_run_id: str | None = None
    blocked_reason: str | None = None
    current_step_order: int = 0
    retry_count: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class StepResponse(BaseModel):
    id: str
    agent_name: str
    instruction: str
    status: str
    order: int
    title: str = ""
    duration_ms: int = 0
    validation_status: str = ""
    output_summary: str = ""
    failure_reason: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class RunDetailResponse(BaseModel):
    run: RunResponse
    steps: list[StepResponse]


class EventResponse(BaseModel):
    id: str
    event_type: str
    run_id: str | None = None
    step_id: str | None = None
    payload: dict[str, Any] = {}
    timestamp: datetime | None = None


class LogEventResponse(BaseModel):
    id: str
    run_id: str
    step_id: str | None = None
    agent_id: str | None = None
    level: str
    event_type: str = ""
    message: str
    payload_json: dict[str, Any] = {}
    created_at: datetime | None = None


class DecisionTraceResponse(BaseModel):
    id: str
    run_id: str
    step_id: str | None = None
    decision_type: str
    summary: str
    reasoning: str
    alternatives: list[dict[str, Any]] = []
    confidence: float | None = None
    risk_level: str | None = None
    context: dict[str, Any] = {}
    autonomy_mode: str = "assisted"
    created_at: datetime | None = None


class ExecutionSummaryResponse(BaseModel):
    run_id: str
    goal: str
    plan_summary: str = ""
    key_decisions: list[DecisionTraceResponse] = []
    risks: list[str] = []
    result_summary: str = ""


class ArtifactResponse(BaseModel):
    id: str
    step_id: str
    run_id: str
    path: str
    checksum: str = ""
    mime_type: str = "text/plain"
    size_bytes: int = 0
    tags: list[str] = []
    created_at: datetime | None = None


class ArtifactContentResponse(BaseModel):
    id: str
    step_id: str
    run_id: str
    path: str
    mime_type: str = "text/plain"
    size_bytes: int = 0
    content: str
    truncated: bool = False


class ApprovalResponse(BaseModel):
    id: str
    step_id: str
    run_id: str
    status: str
    reviewer: str | None = None
    comment: str | None = None
    decided_at: datetime | None = None
    expires_at: datetime | None = None


class UsageResponse(BaseModel):
    run_id: str
    total_tokens_in: int
    total_tokens_out: int
    total_cost: float
    steps: list[dict[str, Any]]


class ImproveTaskResponse(BaseModel):
    improved_task: str


class PipelineValidationResponse(BaseModel):
    valid: bool
    errors: list[str] = []
    warnings: list[str] = []


class PipelineNodeResponse(BaseModel):
    id: str
    type: str
    name: str = ""
    position_x: float = 0.0
    position_y: float = 0.0
    config_json: dict[str, Any] = {}


class PipelineEdgeResponse(BaseModel):
    id: str
    source_node_id: str
    target_node_id: str
    transition_type: str
    condition_expression: str | None = None
    label: str = ""
    priority: int = 0


class PipelineDefinitionResponse(BaseModel):
    id: str
    workspace_id: str | None = None
    name: str
    description: str = ""
    version: int = 1
    status: str = "draft"
    is_template: bool = False
    created_by: str = "system"
    created_at: datetime | None = None
    updated_at: datetime | None = None
    nodes: list[PipelineNodeResponse] = []
    edges: list[PipelineEdgeResponse] = []
    validation: PipelineValidationResponse


class PipelineNodeExecutionResponse(BaseModel):
    id: str
    pipeline_run_id: str
    node_id: str
    agent_id: str | None = None
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    input_payload: dict[str, Any] = {}
    output_payload: dict[str, Any] = {}
    error_payload: dict[str, Any] = {}
    retry_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PipelineTransitionResponse(BaseModel):
    id: str
    pipeline_run_id: str
    edge_id: str | None = None
    from_node_id: str
    to_node_id: str
    reason: str = ""
    created_at: datetime | None = None


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"


class HealthDetailsResponse(BaseModel):
    status: str = "ok"
    version: str = "0.1.0"
    checks: dict[str, str] = {}
    timestamp: datetime | None = None


class MetricsSummaryResponse(BaseModel):
    runs_total: int = 0
    runs_by_status: dict[str, int] = {}
    pending_approvals: int = 0
    events_last_hour: int = 0
    generated_at: datetime | None = None


# ── Workspace ────────────────────────────────────────


class WorkspaceResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    status: str = "active"
    root_directory: str
    agents_directory: str
    documents_directory: str = ""
    artifacts_directory: str = ""
    logs_directory: str = ""
    default_provider_id: str | None = None
    default_permission_profile_id: str | None = None
    is_default: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class WorkspaceValidationResponse(BaseModel):
    valid: bool
    errors: list[str] = []


class WorkspaceScanResponse(BaseModel):
    agents_found: int


# ── Provider ────────────────────────────────────────


class ProviderResponse(BaseModel):
    id: str
    name: str
    slug: str
    type: str
    base_url: str = ""
    auth_mode: str = "api_key"
    api_key_ref: str = ""
    default_model_name: str = ""
    has_api_key: bool = False
    enabled: bool = True
    is_default: bool = False
    health_status: str = "unknown"
    last_health_check_at: datetime | None = None
    last_health_error: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProviderModelResponse(BaseModel):
    id: str
    provider_id: str
    model_name: str
    display_name: str = ""
    enabled: bool = True
    is_default: bool = False
    metadata_json: dict = {}
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ProviderTestResponse(BaseModel):
    ok: bool
    error: str | None = None
    latency_ms: int = 0


# ── GitHub ──────────────────────────────────────────


class GitHubOAuthUrlResponse(BaseModel):
    authorize_url: str


class GitHubConnectionResponse(BaseModel):
    id: str
    github_user_id: int
    login: str
    name: str = ""
    avatar_url: str = ""
    html_url: str = ""
    token_type: str = "bearer"
    scope: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


class GitHubRepositoryResponse(BaseModel):
    id: int | None = None
    name: str = ""
    full_name: str = ""
    private: bool = False
    default_branch: str = ""
    html_url: str = ""
    clone_url: str = ""
    ssh_url: str = ""
    updated_at: str | None = None
    owner_login: str = ""


# ── Permission Profile ──────────────────────────────


class PermissionProfileResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    file_read_scope: str = "workspace_only"
    file_write_scope: str = "none"
    allowed_directories_json: list[str] = []
    network_access_mode: str = "denied"
    allowed_domains_json: list[str] = []
    shell_access: bool = False
    tool_access_mode: str = "none"
    allowed_tools_json: list[str] = []
    requires_approval_for_write: bool = False
    requires_approval_for_network: bool = False
    enabled: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


# ── Knowledge ────────────────────────────────────────


class KnowledgeSourceResponse(BaseModel):
    id: str
    workspace_id: str | None = None
    name: str
    slug: str
    type: str
    status: str = "draft"
    source_uri: str = ""
    root_path: str = ""
    description: str = ""
    sync_mode: str = "manual"
    include_patterns: list[str] = []
    exclude_patterns: list[str] = []
    file_type_allowlist: list[str] = []
    max_file_size_bytes: int = 10485760
    allow_hidden_files: bool = False
    is_enabled: bool = True
    last_scanned_at: datetime | None = None
    last_indexed_at: datetime | None = None
    last_error: str | None = None
    documents_count: int = 0
    chunks_count: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None


class KnowledgeDocumentResponse(BaseModel):
    id: str
    source_id: str
    workspace_id: str | None = None
    path: str
    relative_path: str = ""
    name: str = ""
    extension: str = ""
    mime_type: str = "text/plain"
    checksum: str = ""
    size_bytes: int = 0
    status: str = "pending"
    title: str = ""
    raw_text_length: int = 0
    normalized_text_length: int = 0
    section_count: int = 0
    chunks_count: int = 0
    last_seen_at: datetime | None = None
    last_indexed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class KnowledgeChunkResponse(BaseModel):
    id: str
    document_id: str
    source_id: str
    workspace_id: str | None = None
    chunk_index: int = 0
    content: str
    token_count: int = 0
    char_count: int = 0
    section_path: str = ""
    heading_context: str = ""
    language: str = ""
    metadata_json: dict = {}
    embedding_status: str = "pending"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class IngestionJobResponse(BaseModel):
    id: str
    workspace_id: str | None = None
    source_id: str
    job_type: str
    status: str = "pending"
    documents_discovered: int = 0
    documents_processed: int = 0
    documents_failed: int = 0
    chunks_created: int = 0
    chunks_updated: int = 0
    embeddings_created: int = 0
    error_summary: str | None = None
    triggered_by: str = "manual"
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None


class RetrievalProfileResponse(BaseModel):
    id: str
    name: str
    slug: str
    description: str = ""
    search_mode: str = "semantic"
    top_k: int = 10
    max_context_tokens: int = 4000
    source_scope_mode: str = "workspace"
    allowed_source_ids_json: list[str] = []
    reranking_enabled: bool = False
    diversity_mode: str = "balanced"
    chunk_priority_strategy: str = "relevance"
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RetrievalLogResponse(BaseModel):
    id: str
    workspace_id: str | None = None
    run_id: str | None = None
    step_id: str | None = None
    agent_id: str | None = None
    query_text: str
    retrieval_profile_id: str | None = None
    matched_chunk_ids_json: list[str] = []
    selected_chunk_ids_json: list[str] = []
    total_candidates: int = 0
    selected_count: int = 0
    latency_ms: int = 0
    estimated_context_tokens: int = 0
    truncated: bool = False
    created_at: datetime | None = None


class RetrievalChunkResponse(BaseModel):
    id: str
    document_id: str
    source_id: str
    content: str
    token_count: int = 0
    char_count: int = 0
    score: int = 0


class KnowledgeRetrieveResponse(BaseModel):
    log_id: str
    query_text: str
    latency_ms: int = 0
    selected_count: int = 0
    chunks: list[RetrievalChunkResponse] = []
