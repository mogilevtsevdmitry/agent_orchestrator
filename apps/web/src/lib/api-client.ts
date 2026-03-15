export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export interface AgentResponse {
  name: string;
  version: string;
  description: string;
  capabilities: string[];
  model_name: string;
  temperature: number;
  max_tokens: number;
}

export interface RunResponse {
  id: string;
  user_task: string;
  display_title: string | null;
  idempotency_key: string | null;
  status: string;
  config: Record<string, unknown>;
  workspace_id: string | null;
  blocked_reason: string | null;
  current_step_order: number;
  retry_count: number;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface StepResponse {
  id: string;
  agent_name: string;
  instruction: string;
  status: string;
  order: number;
  title: string;
  duration_ms: number;
  validation_status: string;
  output_summary: string;
  failure_reason: string | null;
  started_at: string | null;
  completed_at: string | null;
}

export interface RunDetailResponse {
  run: RunResponse;
  steps: StepResponse[];
}

export interface EventResponse {
  id: string;
  event_type: string;
  run_id: string;
  step_id: string | null;
  payload: Record<string, unknown>;
  timestamp: string;
}

export interface LogEventResponse {
  id: string;
  run_id: string;
  step_id: string | null;
  agent_id: string | null;
  level: string;
  event_type: string;
  message: string;
  payload_json: Record<string, unknown>;
  created_at: string | null;
}

export interface DecisionTraceResponse {
  id: string;
  run_id: string;
  step_id: string | null;
  decision_type: string;
  summary: string;
  reasoning: string;
  alternatives: Record<string, unknown>[];
  confidence: number | null;
  risk_level: string | null;
  context: Record<string, unknown>;
  autonomy_mode: string;
  created_at: string | null;
}

export interface ExecutionSummaryResponse {
  run_id: string;
  goal: string;
  plan_summary: string;
  key_decisions: DecisionTraceResponse[];
  risks: string[];
  result_summary: string;
}

export interface ArtifactResponse {
  id: string;
  step_id: string;
  run_id: string;
  path: string;
  checksum: string;
  mime_type: string;
  size_bytes: number;
  tags: string[];
  created_at: string | null;
}

export interface ArtifactContentResponse {
  id: string;
  step_id: string;
  run_id: string;
  path: string;
  mime_type: string;
  size_bytes: number;
  content: string;
  truncated: boolean;
}

export interface ApprovalResponse {
  id: string;
  step_id: string;
  run_id: string;
  status: string;
  reviewer: string | null;
  comment: string | null;
  decided_at: string | null;
  expires_at: string | null;
}

export interface UsageStepResponse {
  step_id: string;
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost: number;
}

export interface UsageResponse {
  run_id: string;
  total_tokens_in: number;
  total_tokens_out: number;
  total_cost: number;
  steps: UsageStepResponse[];
}

export interface AgentDetailResponse {
  id: string;
  name: string;
  slug: string | null;
  description: string;
  version: string;
  role: string;
  capabilities: string[];
  system_prompt: string;
  prompt_source: string;
  provider_id: string | null;
  model_name: string;
  temperature: number;
  max_tokens: number;
  enabled: boolean;
  tags_json: string[];
  tool_grants: string[];
  policies: Record<string, unknown>;
  workspace_id: string | null;
  permission_profile_id: string | null;
  working_directory: string;
  root_path: string;
  quality_score: number;
  avg_cost: number;
  avg_latency: number;
  total_runs: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface CreateAgentRequest {
  name: string;
  description?: string;
  version?: string;
  role?: string;
  capabilities?: string[];
  system_prompt?: string;
  prompt_source?: string;
  provider_id?: string;
  model_name?: string;
  temperature?: number;
  max_tokens?: number;
  workspace_id?: string;
  permission_profile_id?: string;
  working_directory?: string;
  tags_json?: string[];
  tool_grants?: string[];
  policies?: Record<string, unknown>;
  enabled?: boolean;
}

export interface UpdateAgentRequest {
  name?: string;
  description?: string;
  version?: string;
  role?: string;
  capabilities?: string[];
  system_prompt?: string;
  prompt_source?: string;
  provider_id?: string;
  model_name?: string;
  temperature?: number;
  max_tokens?: number;
  workspace_id?: string;
  permission_profile_id?: string;
  working_directory?: string;
  tags_json?: string[];
  tool_grants?: string[];
  policies?: Record<string, unknown>;
  enabled?: boolean;
}

export interface ListAgentsParams {
  enabled_only?: boolean;
  workspace_id?: string;
  provider_id?: string;
}

export interface HealthResponse {
  status: string;
  version: string;
}

export interface CreateRunRequest {
  user_task: string;
  agent?: string;
  execution_mode?: "auto" | "direct";
  workspace_id?: string;
  idempotency_key?: string;
  input_files?: RunInputFileInput[];
  project_source?: RunProjectSourceInput;
  config?: Record<string, unknown>;
}

export interface ResumeRunRequest {
  comment?: string;
}

export interface RetryRunStepRequest {
  step_id: string;
}

export interface ImproveTaskRequest {
  task: string;
  agent?: string;
  input_file_names?: string[];
}

export interface ImproveTaskResponse {
  improved_task: string;
}

export interface RunInputFileInput {
  name: string;
  content: string;
  mime_type?: string;
  relative_path?: string;
}

export interface RunProjectSourceInput {
  type: "local_path" | "github_repo";
  local_path?: string;
  connection_id?: string;
  repository_full_name?: string;
  branch_name?: string;
}

export interface PipelineNodeInput {
  id: string;
  type: string;
  name?: string;
  position_x?: number;
  position_y?: number;
  config_json?: Record<string, unknown>;
}

export interface PipelineEdgeInput {
  id: string;
  source_node_id: string;
  target_node_id: string;
  transition_type: string;
  condition_expression?: string | null;
  label?: string;
  priority?: number;
}

export interface PipelineValidationResponse {
  valid: boolean;
  errors: string[];
  warnings: string[];
}

export interface PipelineDefinitionResponse {
  id: string;
  workspace_id: string | null;
  name: string;
  description: string;
  version: number;
  status: string;
  is_template: boolean;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
  nodes: PipelineNodeInput[];
  edges: PipelineEdgeInput[];
  validation: PipelineValidationResponse;
}

export interface CreatePipelineRequest {
  name: string;
  description?: string;
  workspace_id?: string;
  status?: string;
  is_template?: boolean;
  created_by?: string;
  nodes: PipelineNodeInput[];
  edges: PipelineEdgeInput[];
}

export interface UpdatePipelineRequest {
  name?: string;
  description?: string;
  status?: string;
  is_template?: boolean;
  nodes?: PipelineNodeInput[];
  edges?: PipelineEdgeInput[];
}

export interface RunPipelineRequest {
  user_task: string;
  idempotency_key?: string;
  input_files?: RunInputFileInput[];
  config?: Record<string, unknown>;
}

export interface PipelineNodeExecutionResponse {
  id: string;
  pipeline_run_id: string;
  node_id: string;
  agent_id: string | null;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  input_payload: Record<string, unknown>;
  output_payload: Record<string, unknown>;
  error_payload: Record<string, unknown>;
  retry_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface PipelineTransitionResponse {
  id: string;
  pipeline_run_id: string;
  edge_id: string | null;
  from_node_id: string;
  to_node_id: string;
  reason: string;
  created_at: string | null;
}

export interface ApprovalDecision {
  reviewer: string;
  comment: string;
}

export interface ListRunsParams {
  status?: string;
  limit?: number;
  offset?: number;
}

// ── Workspace ────────────────────────────────────────

export interface WorkspaceResponse {
  id: string;
  name: string;
  slug: string;
  description: string;
  status: string;
  root_directory: string;
  agents_directory: string;
  documents_directory: string;
  artifacts_directory: string;
  logs_directory: string;
  default_provider_id: string | null;
  default_permission_profile_id: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface CreateWorkspaceRequest {
  name: string;
  root_directory: string;
  agents_directory: string;
  description?: string;
  documents_directory?: string;
  artifacts_directory?: string;
  logs_directory?: string;
  is_default?: boolean;
}

export interface UpdateWorkspaceRequest {
  name?: string;
  description?: string;
  status?: string;
  root_directory?: string;
  agents_directory?: string;
  documents_directory?: string;
  artifacts_directory?: string;
  logs_directory?: string;
}

export interface WorkspaceValidationResponse {
  valid: boolean;
  errors: string[];
}

export interface WorkspaceScanResponse {
  agents_found: number;
}

// ── Provider ────────────────────────────────────────

export interface ProviderResponse {
  id: string;
  name: string;
  slug: string;
  type: string;
  base_url: string;
  auth_mode: string;
  api_key_ref: string;
  default_model_name: string;
  has_api_key: boolean;
  enabled: boolean;
  is_default: boolean;
  health_status: string;
  last_health_check_at: string | null;
  last_health_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProviderModelResponse {
  id: string;
  provider_id: string;
  model_name: string;
  display_name: string;
  enabled: boolean;
  is_default: boolean;
  metadata_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface CreateProviderRequest {
  name: string;
  type: string;
  base_url?: string;
  auth_mode?: string;
  api_key?: string;
  api_key_ref?: string;
  default_model_name?: string;
  enabled?: boolean;
  is_default?: boolean;
}

export interface UpdateProviderRequest {
  name?: string;
  type?: string;
  base_url?: string;
  auth_mode?: string;
  api_key?: string;
  api_key_ref?: string;
  default_model_name?: string;
}

export interface ModelEntry {
  model_name: string;
  display_name?: string;
  enabled?: boolean;
  is_default?: boolean;
  metadata_json?: Record<string, unknown>;
}

export interface SyncModelsRequest {
  models: ModelEntry[];
}

export interface ProviderTestResponse {
  ok: boolean;
  error?: string;
  latency_ms: number;
}

// ── GitHub ──────────────────────────────────────────

export interface GitHubOAuthUrlResponse {
  authorize_url: string;
}

export interface GitHubConnectionResponse {
  id: string;
  github_user_id: number;
  login: string;
  name: string;
  avatar_url: string;
  html_url: string;
  token_type: string;
  scope: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface GitHubRepositoryResponse {
  id: number | null;
  name: string;
  full_name: string;
  private: boolean;
  default_branch: string;
  html_url: string;
  clone_url: string;
  ssh_url: string;
  updated_at: string | null;
  owner_login: string;
}

export interface ExchangeGitHubOAuthCodeRequest {
  code: string;
  redirect_uri?: string;
}

// ── Permission Profile ──────────────────────────────

export interface PermissionProfileResponse {
  id: string;
  name: string;
  slug: string;
  description: string;
  file_read_scope: string;
  file_write_scope: string;
  allowed_directories_json: string[];
  network_access_mode: string;
  allowed_domains_json: string[];
  shell_access: boolean;
  tool_access_mode: string;
  allowed_tools_json: string[];
  requires_approval_for_write: boolean;
  requires_approval_for_network: boolean;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface CreatePermissionProfileRequest {
  name: string;
  description?: string;
  file_read_scope?: string;
  file_write_scope?: string;
  allowed_directories_json?: string[];
  network_access_mode?: string;
  allowed_domains_json?: string[];
  shell_access?: boolean;
  tool_access_mode?: string;
  allowed_tools_json?: string[];
  requires_approval_for_write?: boolean;
  requires_approval_for_network?: boolean;
  enabled?: boolean;
}

export interface UpdatePermissionProfileRequest {
  name?: string;
  description?: string;
  file_read_scope?: string;
  file_write_scope?: string;
  allowed_directories_json?: string[];
  network_access_mode?: string;
  allowed_domains_json?: string[];
  shell_access?: boolean;
  tool_access_mode?: string;
  allowed_tools_json?: string[];
  requires_approval_for_write?: boolean;
  requires_approval_for_network?: boolean;
}

// ── Knowledge Layer ──────────────────────────────────

export interface KnowledgeSourceResponse {
  id: string;
  workspace_id: string | null;
  name: string;
  slug: string;
  type: string;
  status: string;
  source_uri: string;
  root_path: string;
  description: string;
  sync_mode: string;
  include_patterns: string[];
  exclude_patterns: string[];
  file_type_allowlist: string[];
  max_file_size_bytes: number;
  allow_hidden_files: boolean;
  is_enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeDocumentResponse {
  id: string;
  source_id: string;
  workspace_id: string | null;
  path: string;
  relative_path: string;
  name: string;
  extension: string;
  mime_type: string;
  checksum: string;
  size_bytes: number;
  status: string;
  title: string;
  raw_text_length: number;
  normalized_text_length: number;
  section_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface KnowledgeChunkResponse {
  id: string;
  document_id: string;
  source_id: string;
  workspace_id: string | null;
  chunk_index: number;
  content: string;
  token_count: number;
  char_count: number;
  section_path: string;
  heading_context: string;
  language: string;
  metadata_json: Record<string, unknown>;
  embedding_status: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface IngestionJobResponse {
  id: string;
  workspace_id: string | null;
  source_id: string;
  job_type: string;
  status: string;
  documents_discovered: number;
  documents_processed: number;
  documents_failed: number;
  chunks_created: number;
  chunks_updated: number;
  embeddings_created: number;
  error_summary: string | null;
  triggered_by: string;
  started_at: string | null;
  finished_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface RetrievalProfileResponse {
  id: string;
  name: string;
  slug: string;
  description: string;
  search_mode: string;
  top_k: number;
  max_context_tokens: number;
  source_scope_mode: string;
  allowed_source_ids_json: string[];
  reranking_enabled: boolean;
  diversity_mode: string;
  chunk_priority_strategy: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface RetrievalLogResponse {
  id: string;
  workspace_id: string | null;
  run_id: string | null;
  step_id: string | null;
  agent_id: string | null;
  query_text: string;
  retrieval_profile_id: string | null;
  matched_chunk_ids_json: string[];
  selected_chunk_ids_json: string[];
  total_candidates: number;
  selected_count: number;
  latency_ms: number;
  estimated_context_tokens: number;
  truncated: boolean;
  created_at: string | null;
}

export interface CreateKnowledgeSourceRequest {
  name: string;
  type: string;
  workspace_id?: string;
  root_path?: string;
  source_uri?: string;
  description?: string;
  sync_mode?: string;
  include_patterns?: string[];
  exclude_patterns?: string[];
  file_type_allowlist?: string[];
  max_file_size_bytes?: number;
  allow_hidden_files?: boolean;
  is_enabled?: boolean;
}

export interface UpdateKnowledgeSourceRequest {
  name?: string;
  description?: string;
  root_path?: string;
  source_uri?: string;
  sync_mode?: string;
  include_patterns?: string[];
  exclude_patterns?: string[];
  file_type_allowlist?: string[];
  max_file_size_bytes?: number;
  allow_hidden_files?: boolean;
}

export interface CreateRetrievalProfileRequest {
  name: string;
  description?: string;
  search_mode?: string;
  top_k?: number;
  max_context_tokens?: number;
  source_scope_mode?: string;
  allowed_source_ids_json?: string[];
  reranking_enabled?: boolean;
  diversity_mode?: string;
  chunk_priority_strategy?: string;
}

export interface UpdateRetrievalProfileRequest {
  name?: string;
  description?: string;
  search_mode?: string;
  top_k?: number;
  max_context_tokens?: number;
  source_scope_mode?: string;
  allowed_source_ids_json?: string[];
  reranking_enabled?: boolean;
  diversity_mode?: string;
  chunk_priority_strategy?: string;
}

export interface ListKnowledgeSourcesParams {
  workspace_id?: string;
}

export interface ListIngestionJobsParams {
  source_id?: string;
}

export interface ListRetrievalLogsParams {
  workspace_id?: string;
  run_id?: string;
  limit?: number;
}

// ── Filesystem ──────────────────────────────────────

export interface FsEntry {
  name: string;
  path: string;
  is_dir: boolean;
}

export interface BrowseResponse {
  current: string;
  parent: string | null;
  entries: FsEntry[];
}

const BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const url = `${BASE_URL}${path}`;
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...options?.headers },
    ...options,
  });
  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const body = await response.json();
      message = body.detail ?? body.message ?? message;
    } catch {
      // ignore parse errors
    }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as unknown as T;
  return response.json() as Promise<T>;
}

function buildQuery(params?: Record<string, string | number | undefined>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") {
      search.set(k, String(v));
    }
  }
  const str = search.toString();
  return str ? `?${str}` : "";
}

export const api = {
  health: () => request<HealthResponse>("/health"),

  // Agents
  listAgents: (params?: ListAgentsParams) =>
    request<AgentDetailResponse[]>(`/api/v1/agents${buildQuery(params as Record<string, string | number | undefined>)}`),
  createAgent: (data: CreateAgentRequest) =>
    request<AgentDetailResponse>("/api/v1/agents", { method: "POST", body: JSON.stringify(data) }),
  getAgent: (id: string) => request<AgentDetailResponse>(`/api/v1/agents/${encodeURIComponent(id)}`),
  updateAgent: (id: string, data: UpdateAgentRequest) =>
    request<AgentDetailResponse>(`/api/v1/agents/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(data) }),
  enableAgent: (id: string) =>
    request<AgentDetailResponse>(`/api/v1/agents/${encodeURIComponent(id)}/enable`, { method: "POST" }),
  disableAgent: (id: string) =>
    request<AgentDetailResponse>(`/api/v1/agents/${encodeURIComponent(id)}/disable`, { method: "POST" }),
  scanAgents: () => request<AgentResponse[]>("/api/v1/agents/scan", { method: "POST" }),

  createRun: (data: CreateRunRequest) =>
    request<RunResponse>("/api/v1/runs", { method: "POST", body: JSON.stringify(data) }),
  improveRunTask: (data: ImproveTaskRequest) =>
    request<ImproveTaskResponse>("/api/v1/runs/improve-task", { method: "POST", body: JSON.stringify(data) }),
  listRuns: (params?: ListRunsParams) =>
    request<RunResponse[]>(`/api/v1/runs${buildQuery(params as Record<string, string | number | undefined>)}`),
  getRun: (id: string) => request<RunDetailResponse>(`/api/v1/runs/${id}`),
  pauseRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/pause`, { method: "POST" }),
  resumeRun: (id: string, data?: ResumeRunRequest) =>
    request<RunResponse>(
      `/api/v1/runs/${id}/resume${buildQuery({ comment: data?.comment || undefined })}`,
      { method: "POST" }
    ),
  cancelRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/cancel`, { method: "POST" }),
  retryRunStep: (id: string, stepId: string) =>
    request<RunResponse>(`/api/v1/runs/${id}/steps/${stepId}/retry`, { method: "POST" }),
  getRunSteps: (id: string) => request<StepResponse[]>(`/api/v1/runs/${id}/steps`),
  getRunEvents: (id: string) => request<EventResponse[]>(`/api/v1/runs/${id}/events`),
  getRunLogs: (id: string, level?: string) =>
    request<LogEventResponse[]>(`/api/v1/runs/${id}/logs${buildQuery({ level })}`),
  getRunArtifacts: (id: string) => request<ArtifactResponse[]>(`/api/v1/runs/${id}/artifacts`),
  getRunArtifactContent: (runId: string, artifactId: string, maxChars = 200000) =>
    request<ArtifactContentResponse>(
      `/api/v1/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactId)}/content${buildQuery({ max_chars: maxChars })}`
    ),
  downloadRunArtifact: async (runId: string, artifactId: string) => {
    const url = `${BASE_URL}/api/v1/runs/${encodeURIComponent(runId)}/artifacts/${encodeURIComponent(artifactId)}/download`;
    const response = await fetch(url);
    if (!response.ok) {
      let message = `HTTP ${response.status}`;
      try {
        const body = await response.json();
        message = body.detail ?? body.message ?? message;
      } catch {
        // ignore parse errors
      }
      throw new ApiError(message, response.status);
    }
    return response.blob();
  },
  getRunUsage: (id: string) => request<UsageResponse>(`/api/v1/runs/${id}/usage`),
  getRunDecisions: (id: string) => request<DecisionTraceResponse[]>(`/api/v1/runs/${id}/decisions`),
  getRunSummary: (id: string) => request<ExecutionSummaryResponse>(`/api/v1/runs/${id}/summary`),
  retryRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/retry`, { method: "POST" }),
  replanRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/replan`, { method: "POST" }),

  listPipelines: (workspaceId?: string) =>
    request<PipelineDefinitionResponse[]>(`/api/v1/pipelines${buildQuery({ workspace_id: workspaceId })}`),
  createPipeline: (data: CreatePipelineRequest) =>
    request<PipelineDefinitionResponse>("/api/v1/pipelines", { method: "POST", body: JSON.stringify(data) }),
  getPipeline: (id: string) =>
    request<PipelineDefinitionResponse>(`/api/v1/pipelines/${encodeURIComponent(id)}`),
  updatePipeline: (id: string, data: UpdatePipelineRequest) =>
    request<PipelineDefinitionResponse>(`/api/v1/pipelines/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  validatePipeline: (id: string) =>
    request<PipelineValidationResponse>(`/api/v1/pipelines/${encodeURIComponent(id)}/validate`, { method: "POST" }),
  runPipeline: (id: string, data: RunPipelineRequest) =>
    request<RunResponse>(`/api/v1/pipelines/${encodeURIComponent(id)}/run`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  duplicatePipeline: (id: string) =>
    request<PipelineDefinitionResponse>(`/api/v1/pipelines/${encodeURIComponent(id)}/duplicate`, { method: "POST" }),

  listPipelineTemplates: (workspaceId?: string) =>
    request<PipelineDefinitionResponse[]>(
      `/api/v1/pipeline-templates${buildQuery({ workspace_id: workspaceId })}`
    ),
  createPipelineTemplate: (data: CreatePipelineRequest) =>
    request<PipelineDefinitionResponse>("/api/v1/pipeline-templates", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  usePipelineTemplate: (templateId: string) =>
    request<PipelineDefinitionResponse>(`/api/v1/pipeline-templates/${encodeURIComponent(templateId)}/use`, {
      method: "POST",
    }),

  getPipelineRun: (runId: string) =>
    request<RunResponse>(`/api/v1/pipeline-runs/${encodeURIComponent(runId)}`),
  getPipelineRunNodes: (runId: string) =>
    request<PipelineNodeExecutionResponse[]>(
      `/api/v1/pipeline-runs/${encodeURIComponent(runId)}/nodes`
    ),
  getPipelineRunTransitions: (runId: string) =>
    request<PipelineTransitionResponse[]>(
      `/api/v1/pipeline-runs/${encodeURIComponent(runId)}/transitions`
    ),
  resumePipelineRun: (runId: string) =>
    request<{ status: string }>(`/api/v1/pipeline-runs/${encodeURIComponent(runId)}/resume`, {
      method: "POST",
    }),
  cancelPipelineRun: (runId: string) =>
    request<{ status: string }>(`/api/v1/pipeline-runs/${encodeURIComponent(runId)}/cancel`, {
      method: "POST",
    }),

  listApprovals: (status?: string) =>
    request<ApprovalResponse[]>(`/api/v1/approvals${buildQuery({ status })}`),
  approveApproval: (id: string, data: ApprovalDecision) =>
    request<ApprovalResponse>(`/api/v1/approvals/${id}/approve`, { method: "POST", body: JSON.stringify(data) }),
  rejectApproval: (id: string, data: ApprovalDecision) =>
    request<ApprovalResponse>(`/api/v1/approvals/${id}/reject`, { method: "POST", body: JSON.stringify(data) }),

  // Workspaces
  listWorkspaces: (includeArchived?: boolean) =>
    request<WorkspaceResponse[]>(`/api/v1/workspaces${buildQuery({ include_archived: includeArchived ? "true" : undefined })}`),
  createWorkspace: (data: CreateWorkspaceRequest) =>
    request<WorkspaceResponse>("/api/v1/workspaces", { method: "POST", body: JSON.stringify(data) }),
  getWorkspace: (id: string) =>
    request<WorkspaceResponse>(`/api/v1/workspaces/${id}`),
  updateWorkspace: (id: string, data: UpdateWorkspaceRequest) =>
    request<WorkspaceResponse>(`/api/v1/workspaces/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  scanWorkspace: (id: string) =>
    request<WorkspaceScanResponse>(`/api/v1/workspaces/${id}/scan`, { method: "POST" }),
  validateWorkspace: (id: string) =>
    request<WorkspaceValidationResponse>(`/api/v1/workspaces/${id}/validate`, { method: "POST" }),
  setDefaultWorkspace: (id: string) =>
    request<WorkspaceResponse>(`/api/v1/workspaces/${id}/set-default`, { method: "POST" }),

  // Providers
  listProviders: (enabledOnly?: boolean) =>
    request<ProviderResponse[]>(`/api/v1/providers${buildQuery({ enabled_only: enabledOnly ? "true" : undefined })}`),
  createProvider: (data: CreateProviderRequest) =>
    request<ProviderResponse>("/api/v1/providers", { method: "POST", body: JSON.stringify(data) }),
  getProvider: (id: string) =>
    request<ProviderResponse>(`/api/v1/providers/${id}`),
  updateProvider: (id: string, data: UpdateProviderRequest) =>
    request<ProviderResponse>(`/api/v1/providers/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  testProvider: (id: string) =>
    request<ProviderTestResponse>(`/api/v1/providers/${id}/test`, { method: "POST" }),
  enableProvider: (id: string) =>
    request<ProviderResponse>(`/api/v1/providers/${id}/enable`, { method: "POST" }),
  disableProvider: (id: string) =>
    request<ProviderResponse>(`/api/v1/providers/${id}/disable`, { method: "POST" }),
  deleteProvider: (id: string) =>
    request<void>(`/api/v1/providers/${id}`, { method: "DELETE" }),
  setDefaultProvider: (id: string) =>
    request<ProviderResponse>(`/api/v1/providers/${id}/set-default`, { method: "POST" }),
  listProviderModels: (id: string) =>
    request<ProviderModelResponse[]>(`/api/v1/providers/${id}/models`),
  syncProviderModels: (id: string, data: SyncModelsRequest) =>
    request<ProviderModelResponse[]>(`/api/v1/providers/${id}/models`, { method: "PUT", body: JSON.stringify(data) }),

  // GitHub
  getGitHubOAuthUrl: (params?: { redirect_uri?: string; state?: string; scope?: string }) =>
    request<GitHubOAuthUrlResponse>(`/api/v1/github/oauth/url${buildQuery(params as Record<string, string | number | undefined>)}`),
  exchangeGitHubOAuthCode: (data: ExchangeGitHubOAuthCodeRequest) =>
    request<GitHubConnectionResponse>("/api/v1/github/oauth/exchange", { method: "POST", body: JSON.stringify(data) }),
  listGitHubConnections: () =>
    request<GitHubConnectionResponse[]>("/api/v1/github/connections"),
  deleteGitHubConnection: (id: string) =>
    request<void>(`/api/v1/github/connections/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listGitHubRepositories: (id: string, params?: { per_page?: number; page?: number }) =>
    request<GitHubRepositoryResponse[]>(
      `/api/v1/github/connections/${encodeURIComponent(id)}/repositories${buildQuery(params as Record<string, string | number | undefined>)}`
    ),

  // Permission Profiles
  listPermissionProfiles: (enabledOnly?: boolean) =>
    request<PermissionProfileResponse[]>(`/api/v1/permission-profiles${buildQuery({ enabled_only: enabledOnly ? "true" : undefined })}`),
  createPermissionProfile: (data: CreatePermissionProfileRequest) =>
    request<PermissionProfileResponse>("/api/v1/permission-profiles", { method: "POST", body: JSON.stringify(data) }),
  getPermissionProfile: (id: string) =>
    request<PermissionProfileResponse>(`/api/v1/permission-profiles/${id}`),
  updatePermissionProfile: (id: string, data: UpdatePermissionProfileRequest) =>
    request<PermissionProfileResponse>(`/api/v1/permission-profiles/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  enablePermissionProfile: (id: string) =>
    request<PermissionProfileResponse>(`/api/v1/permission-profiles/${id}/enable`, { method: "POST" }),
  disablePermissionProfile: (id: string) =>
    request<PermissionProfileResponse>(`/api/v1/permission-profiles/${id}/disable`, { method: "POST" }),

  // Knowledge Layer
  listKnowledgeSources: (params?: ListKnowledgeSourcesParams) =>
    request<KnowledgeSourceResponse[]>(`/api/v1/knowledge/sources${buildQuery(params as Record<string, string | number | undefined>)}`),
  createKnowledgeSource: (data: CreateKnowledgeSourceRequest) =>
    request<KnowledgeSourceResponse>("/api/v1/knowledge/sources", { method: "POST", body: JSON.stringify(data) }),
  getKnowledgeSource: (id: string) =>
    request<KnowledgeSourceResponse>(`/api/v1/knowledge/sources/${id}`),
  updateKnowledgeSource: (id: string, data: UpdateKnowledgeSourceRequest) =>
    request<KnowledgeSourceResponse>(`/api/v1/knowledge/sources/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  enableKnowledgeSource: (id: string) =>
    request<KnowledgeSourceResponse>(`/api/v1/knowledge/sources/${id}/enable`, { method: "POST" }),
  disableKnowledgeSource: (id: string) =>
    request<KnowledgeSourceResponse>(`/api/v1/knowledge/sources/${id}/disable`, { method: "POST" }),
  listSourceDocuments: (sourceId: string) =>
    request<KnowledgeDocumentResponse[]>(`/api/v1/knowledge/sources/${sourceId}/documents`),
  listDocumentChunks: (documentId: string) =>
    request<KnowledgeChunkResponse[]>(`/api/v1/knowledge/documents/${documentId}/chunks`),
  triggerIndexing: (sourceId: string, jobType: string) =>
    request<IngestionJobResponse>(`/api/v1/knowledge/sources/${sourceId}/index?job_type=${encodeURIComponent(jobType)}`, { method: "POST" }),
  listIngestionJobs: (params?: ListIngestionJobsParams) =>
    request<IngestionJobResponse[]>(`/api/v1/knowledge/jobs${buildQuery(params as Record<string, string | number | undefined>)}`),
  getIngestionJob: (id: string) =>
    request<IngestionJobResponse>(`/api/v1/knowledge/jobs/${id}`),
  listRetrievalProfiles: () =>
    request<RetrievalProfileResponse[]>("/api/v1/knowledge/retrieval-profiles"),
  createRetrievalProfile: (data: CreateRetrievalProfileRequest) =>
    request<RetrievalProfileResponse>("/api/v1/knowledge/retrieval-profiles", { method: "POST", body: JSON.stringify(data) }),
  getRetrievalProfile: (id: string) =>
    request<RetrievalProfileResponse>(`/api/v1/knowledge/retrieval-profiles/${id}`),
  updateRetrievalProfile: (id: string, data: UpdateRetrievalProfileRequest) =>
    request<RetrievalProfileResponse>(`/api/v1/knowledge/retrieval-profiles/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  listRetrievalLogs: (params?: ListRetrievalLogsParams) =>
    request<RetrievalLogResponse[]>(`/api/v1/knowledge/retrieval-logs${buildQuery(params as Record<string, string | number | undefined>)}`),
  getRetrievalLog: (id: string) =>
    request<RetrievalLogResponse>(`/api/v1/knowledge/retrieval-logs/${id}`),

  // Filesystem
  browseDirectory: (path?: string) =>
    request<BrowseResponse>(`/api/v1/fs/browse${buildQuery({ path } as Record<string, string | number | undefined>)}`),
};
