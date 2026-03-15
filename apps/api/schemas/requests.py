"""API request schemas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class RunInputFile(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="File name")
    content: str = Field(description="UTF-8 file content")
    mime_type: str = Field("text/plain", description="MIME type")
    relative_path: str | None = Field(None, description="Optional relative path for folder uploads")


class RunProjectSource(BaseModel):
    type: Literal["local_path", "github_repo"]
    local_path: str | None = Field(None, description="Local project path within workspace")
    connection_id: str | None = Field(None, description="GitHub connection ID")
    repository_full_name: str | None = Field(None, description="Repository full name owner/repo")
    branch_name: str | None = Field(None, description="Branch name to create for work")

    @model_validator(mode="after")
    def validate_source(self) -> RunProjectSource:
        if self.type == "local_path" and not (self.local_path or "").strip():
            raise ValueError("project_source.local_path is required for local_path")
        if self.type == "github_repo":
            if not (self.connection_id or "").strip():
                raise ValueError("project_source.connection_id is required for github_repo")
            if not (self.repository_full_name or "").strip():
                raise ValueError("project_source.repository_full_name is required for github_repo")
        return self


class CreateRunRequest(BaseModel):
    user_task: str = Field("", description="Task description")
    agent: str | None = Field(None, description="Agent name to use")
    execution_mode: Literal["auto", "direct", "planned"] = Field("auto", description="Execution mode for selected agent")
    workspace_id: str | None = Field(None, description="Workspace ID for project-scoped runs")
    parent_run_id: str | None = Field(None, description="Parent run ID for child runs")
    idempotency_key: str | None = Field(
        None,
        min_length=1,
        max_length=128,
        description="Idempotency key for safe retries of run creation",
    )
    input_files: list[RunInputFile] = Field(default_factory=list, description="Additional input files")
    project_source: RunProjectSource | None = Field(None, description="Project source bootstrap")
    config: dict | None = Field(None, description="Run configuration overrides")
    autonomy_mode: str | None = Field(None, description="Autonomy mode: manual, assisted, autonomous")

    @model_validator(mode="after")
    def validate_task_inputs(self) -> CreateRunRequest:
        if not self.user_task.strip() and not self.input_files:
            raise ValueError("Either user_task or input_files must be provided")
        if self.project_source and not (self.workspace_id or "").strip():
            raise ValueError("workspace_id is required when project_source is provided")
        return self


class ApprovalDecision(BaseModel):
    reviewer: str = ""
    comment: str = ""


class ResumeRunRequest(BaseModel):
    comment: str = ""


class ImproveTaskRequest(BaseModel):
    task: str = Field(min_length=1, description="Raw task text")
    agent: str | None = Field(None, description="Optional selected agent")
    input_file_names: list[str] = Field(default_factory=list, description="Attached input file names")


# ── Pipeline ────────────────────────────────────────


class PipelineNodeInput(BaseModel):
    id: str = Field(min_length=1, description="Node ID")
    type: str = Field(min_length=1, description="Node type")
    name: str = Field("", description="Display name")
    position_x: float = Field(0.0, description="Canvas X position")
    position_y: float = Field(0.0, description="Canvas Y position")
    config_json: dict = Field(default_factory=dict, description="Node configuration")


class PipelineEdgeInput(BaseModel):
    id: str = Field(min_length=1, description="Edge ID")
    source_node_id: str = Field(min_length=1, description="Source node ID")
    target_node_id: str = Field(min_length=1, description="Target node ID")
    transition_type: str = Field("on_success", description="Transition type")
    condition_expression: str | None = Field(None, description="Optional expression")
    label: str = Field("", description="Edge label")
    priority: int = Field(0, description="Transition priority")


class CreatePipelineRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Pipeline name")
    description: str = Field("", description="Pipeline description")
    workspace_id: str | None = Field(None, description="Workspace ID")
    status: str = Field("draft", description="Pipeline lifecycle status")
    is_template: bool = Field(False, description="Template flag")
    created_by: str = Field("user", description="Creator")
    nodes: list[PipelineNodeInput] = Field(default_factory=list, description="Pipeline nodes")
    edges: list[PipelineEdgeInput] = Field(default_factory=list, description="Pipeline edges")


class UpdatePipelineRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Pipeline name")
    description: str | None = Field(None, description="Pipeline description")
    status: str | None = Field(None, description="Pipeline lifecycle status")
    is_template: bool | None = Field(None, description="Template flag")
    nodes: list[PipelineNodeInput] | None = Field(None, description="Pipeline nodes")
    edges: list[PipelineEdgeInput] | None = Field(None, description="Pipeline edges")


class RunPipelineRequest(BaseModel):
    user_task: str = Field("", description="Task description for run context")
    idempotency_key: str | None = Field(
        None,
        min_length=1,
        max_length=128,
        description="Idempotency key for safe run creation",
    )
    input_files: list[RunInputFile] = Field(default_factory=list, description="Additional input files")
    config: dict | None = Field(None, description="Run configuration overrides")

    @model_validator(mode="after")
    def validate_task_inputs(self) -> RunPipelineRequest:
        if not self.user_task.strip() and not self.input_files:
            raise ValueError("Either user_task or input_files must be provided")
        return self


# ── Workspace ────────────────────────────────────────


class CreateWorkspaceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Workspace name")
    root_directory: str = Field(min_length=1, description="Root directory path")
    agents_directory: str = Field(min_length=1, description="Agents directory path")
    description: str = Field("", description="Workspace description")
    documents_directory: str = Field("", description="Documents directory path")
    artifacts_directory: str = Field("", description="Artifacts directory path")
    logs_directory: str = Field("", description="Logs directory path")
    is_default: bool = Field(False, description="Set as default workspace")


class UpdateWorkspaceRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Workspace name")
    description: str | None = Field(None, description="Workspace description")
    status: str | None = Field(None, description="Workspace status")
    root_directory: str | None = Field(None, description="Root directory path")
    agents_directory: str | None = Field(None, description="Agents directory path")
    documents_directory: str | None = Field(None, description="Documents directory path")
    artifacts_directory: str | None = Field(None, description="Artifacts directory path")
    logs_directory: str | None = Field(None, description="Logs directory path")


# ── Provider ────────────────────────────────────────


class CreateProviderRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Provider name")
    type: str = Field(min_length=1, description="Provider type (openai, anthropic, etc.)")
    base_url: str = Field("", description="Base URL for API calls")
    auth_mode: str = Field("api_key", description="Authentication mode")
    api_key: str = Field("", description="Provider API key stored in DB")
    api_key_ref: str = Field("", description="Environment variable name for API key")
    default_model_name: str = Field("", description="Default model name for provider health checks and agent defaults")
    enabled: bool = Field(True, description="Whether provider is enabled")
    is_default: bool = Field(False, description="Set as default provider")


class UpdateProviderRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Provider name")
    type: str | None = Field(None, description="Provider type")
    base_url: str | None = Field(None, description="Base URL for API calls")
    auth_mode: str | None = Field(None, description="Authentication mode")
    api_key: str | None = Field(None, description="Provider API key stored in DB")
    api_key_ref: str | None = Field(None, description="Environment variable name")
    default_model_name: str | None = Field(None, description="Default model name for provider health checks and agent defaults")


class ModelEntry(BaseModel):
    model_name: str = Field(min_length=1, description="Model identifier")
    display_name: str = Field("", description="Display name")
    enabled: bool = Field(True, description="Whether model is enabled")
    is_default: bool = Field(False, description="Set as default model")
    metadata_json: dict = Field(default_factory=dict, description="Additional metadata")


class SyncModelsRequest(BaseModel):
    models: list[ModelEntry] = Field(..., description="Models to sync")


# ── GitHub ──────────────────────────────────────────


class GitHubOAuthExchangeRequest(BaseModel):
    code: str = Field(min_length=1, description="OAuth code from GitHub callback")
    redirect_uri: str | None = Field(None, description="Redirect URI used in OAuth flow")


# ── Permission Profile ──────────────────────────────


class CreatePermissionProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Profile name")
    description: str = Field("", description="Profile description")
    file_read_scope: str = Field("workspace_only", description="File read scope")
    file_write_scope: str = Field("none", description="File write scope")
    allowed_directories_json: list[str] = Field(default_factory=list, description="Allowed directories")
    network_access_mode: str = Field("denied", description="Network access mode")
    allowed_domains_json: list[str] = Field(default_factory=list, description="Allowed domains")
    shell_access: bool = Field(False, description="Shell access")
    tool_access_mode: str = Field("none", description="Tool access mode")
    allowed_tools_json: list[str] = Field(default_factory=list, description="Allowed tools")
    requires_approval_for_write: bool = Field(False, description="Require approval for writes")
    requires_approval_for_network: bool = Field(False, description="Require approval for network")
    enabled: bool = Field(True, description="Whether profile is enabled")


class UpdatePermissionProfileRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Profile name")
    description: str | None = Field(None, description="Profile description")
    file_read_scope: str | None = Field(None, description="File read scope")
    file_write_scope: str | None = Field(None, description="File write scope")
    allowed_directories_json: list[str] | None = Field(None, description="Allowed directories")
    network_access_mode: str | None = Field(None, description="Network access mode")
    allowed_domains_json: list[str] | None = Field(None, description="Allowed domains")
    shell_access: bool | None = Field(None, description="Shell access")
    tool_access_mode: str | None = Field(None, description="Tool access mode")
    allowed_tools_json: list[str] | None = Field(None, description="Allowed tools")
    requires_approval_for_write: bool | None = Field(None, description="Require approval for writes")
    requires_approval_for_network: bool | None = Field(None, description="Require approval for network")


# ── Agent ──────────────────────────────────────────


class CreateAgentRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Agent name")
    description: str = Field("", description="Agent description")
    version: str = Field("0.0.1", description="Agent version")
    role: str = Field("", description="Agent role")
    capabilities: list[str] = Field(default_factory=list, description="Agent capabilities")
    system_prompt: str = Field("", description="System prompt")
    prompt_source: str = Field("manual", description="Prompt source (file/manual/inherited)")
    provider_id: str | None = Field(None, description="Provider ID")
    model_name: str = Field("", description="Model name")
    temperature: float = Field(0.3, description="Temperature")
    max_tokens: int = Field(4096, description="Max tokens")
    workspace_id: str | None = Field(None, description="Workspace ID")
    permission_profile_id: str | None = Field(None, description="Permission profile ID")
    working_directory: str = Field("", description="Working directory")
    tags_json: list[str] = Field(default_factory=list, description="Tags")
    tool_grants: list[str] = Field(default_factory=list, description="Tool and capability grants")
    policies: dict[str, object] = Field(default_factory=dict, description="Agent policies")
    enabled: bool = Field(True, description="Whether agent is enabled")


class UpdateAgentRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Agent name")
    description: str | None = Field(None, description="Agent description")
    version: str | None = Field(None, description="Agent version")
    role: str | None = Field(None, description="Agent role")
    capabilities: list[str] | None = Field(None, description="Agent capabilities")
    system_prompt: str | None = Field(None, description="System prompt")
    prompt_source: str | None = Field(None, description="Prompt source")
    provider_id: str | None = Field(None, description="Provider ID")
    model_name: str | None = Field(None, description="Model name")
    temperature: float | None = Field(None, description="Temperature")
    max_tokens: int | None = Field(None, description="Max tokens")
    workspace_id: str | None = Field(None, description="Workspace ID")
    permission_profile_id: str | None = Field(None, description="Permission profile ID")
    working_directory: str | None = Field(None, description="Working directory")
    tags_json: list[str] | None = Field(None, description="Tags")
    tool_grants: list[str] | None = Field(None, description="Tool and capability grants")
    policies: dict[str, object] | None = Field(None, description="Agent policies")
    enabled: bool | None = Field(None, description="Whether agent is enabled")


# ── Knowledge ──────────────────────────────────────


class CreateKnowledgeSourceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Source name")
    type: str = Field(min_length=1, description="Source type")
    workspace_id: str | None = Field(None, description="Workspace ID")
    root_path: str = Field("", description="Root path for local sources")
    source_uri: str = Field("", description="Source URI")
    description: str = Field("", description="Source description")
    sync_mode: str = Field("manual", description="Sync mode")
    include_patterns: list[str] = Field(default_factory=list, description="Include patterns")
    exclude_patterns: list[str] = Field(default_factory=list, description="Exclude patterns")
    file_type_allowlist: list[str] = Field(default_factory=list, description="File type allowlist")
    max_file_size_bytes: int = Field(10485760, description="Max file size in bytes")
    allow_hidden_files: bool = Field(False, description="Allow hidden files")
    is_enabled: bool = Field(True, description="Whether source is enabled")


class UpdateKnowledgeSourceRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Source name")
    description: str | None = Field(None, description="Description")
    root_path: str | None = Field(None, description="Root path")
    source_uri: str | None = Field(None, description="Source URI")
    sync_mode: str | None = Field(None, description="Sync mode")
    include_patterns: list[str] | None = Field(None, description="Include patterns")
    exclude_patterns: list[str] | None = Field(None, description="Exclude patterns")
    file_type_allowlist: list[str] | None = Field(None, description="File type allowlist")
    max_file_size_bytes: int | None = Field(None, description="Max file size")
    allow_hidden_files: bool | None = Field(None, description="Allow hidden files")


class CreateRetrievalProfileRequest(BaseModel):
    name: str = Field(min_length=1, max_length=255, description="Profile name")
    description: str = Field("", description="Description")
    search_mode: str = Field("semantic", description="Search mode")
    top_k: int = Field(10, description="Top K results")
    max_context_tokens: int = Field(4000, description="Max context tokens")
    source_scope_mode: str = Field("workspace", description="Source scope mode")
    allowed_source_ids_json: list[str] = Field(default_factory=list, description="Allowed source IDs")
    reranking_enabled: bool = Field(False, description="Enable reranking")
    diversity_mode: str = Field("balanced", description="Diversity mode")
    chunk_priority_strategy: str = Field("relevance", description="Chunk priority strategy")


class UpdateRetrievalProfileRequest(BaseModel):
    name: str | None = Field(None, max_length=255, description="Profile name")
    description: str | None = Field(None, description="Description")
    search_mode: str | None = Field(None, description="Search mode")
    top_k: int | None = Field(None, description="Top K results")
    max_context_tokens: int | None = Field(None, description="Max context tokens")
    source_scope_mode: str | None = Field(None, description="Source scope mode")
    allowed_source_ids_json: list[str] | None = Field(None, description="Allowed source IDs")
    reranking_enabled: bool | None = Field(None, description="Enable reranking")
    diversity_mode: str | None = Field(None, description="Diversity mode")
    chunk_priority_strategy: str | None = Field(None, description="Chunk priority strategy")


class KnowledgeRetrieveRequest(BaseModel):
    query_text: str = Field(min_length=1, description="Query text for retrieval")
    workspace_id: str | None = Field(None, description="Workspace ID filter")
    run_id: str | None = Field(None, description="Run ID for logging")
    step_id: str | None = Field(None, description="Step ID for logging")
    agent_id: str | None = Field(None, description="Agent ID for logging")
    top_k: int = Field(5, ge=1, le=50, description="Number of chunks to return")
    source_ids: list[str] = Field(default_factory=list, description="Optional source ID allowlist")
