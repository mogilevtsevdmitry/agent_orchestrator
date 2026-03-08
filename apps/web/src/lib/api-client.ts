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
  status: string;
  config: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface StepResponse {
  id: string;
  agent_name: string;
  instruction: string;
  status: string;
  order: number;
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

export interface HealthResponse {
  status: string;
  version: string;
}

export interface CreateRunRequest {
  user_task: string;
  agent?: string;
  config?: Record<string, unknown>;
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

  listAgents: () => request<AgentResponse[]>("/api/v1/agents"),
  getAgent: (name: string) => request<AgentResponse>(`/api/v1/agents/${encodeURIComponent(name)}`),
  scanAgents: () => request<AgentResponse[]>("/api/v1/agents/scan", { method: "POST" }),

  createRun: (data: CreateRunRequest) =>
    request<RunResponse>("/api/v1/runs", { method: "POST", body: JSON.stringify(data) }),
  listRuns: (params?: ListRunsParams) =>
    request<RunResponse[]>(`/api/v1/runs${buildQuery(params as Record<string, string | number | undefined>)}`),
  getRun: (id: string) => request<RunDetailResponse>(`/api/v1/runs/${id}`),
  pauseRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/pause`, { method: "POST" }),
  resumeRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/resume`, { method: "POST" }),
  cancelRun: (id: string) => request<RunResponse>(`/api/v1/runs/${id}/cancel`, { method: "POST" }),
  getRunEvents: (id: string) => request<EventResponse[]>(`/api/v1/runs/${id}/events`),
  getRunUsage: (id: string) => request<UsageResponse>(`/api/v1/runs/${id}/usage`),

  listApprovals: (status?: string) =>
    request<ApprovalResponse[]>(`/api/v1/approvals${buildQuery({ status })}`),
  approveApproval: (id: string, data: ApprovalDecision) =>
    request<ApprovalResponse>(`/api/v1/approvals/${id}/approve`, { method: "POST", body: JSON.stringify(data) }),
  rejectApproval: (id: string, data: ApprovalDecision) =>
    request<ApprovalResponse>(`/api/v1/approvals/${id}/reject`, { method: "POST", body: JSON.stringify(data) }),
};
