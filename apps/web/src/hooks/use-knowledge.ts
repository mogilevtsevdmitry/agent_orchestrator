import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type CreateKnowledgeSourceRequest,
  type UpdateKnowledgeSourceRequest,
  type CreateRetrievalProfileRequest,
  type UpdateRetrievalProfileRequest,
} from "@/lib/api-client";

// ── Knowledge Sources ─────────────────────────────────

export function useKnowledgeSources(workspaceId?: string) {
  return useQuery({
    queryKey: ["knowledge-sources", { workspaceId }],
    queryFn: () => api.listKnowledgeSources(workspaceId ? { workspace_id: workspaceId } : undefined),
  });
}

export function useKnowledgeSource(id: string) {
  return useQuery({
    queryKey: ["knowledge-sources", id],
    queryFn: () => api.getKnowledgeSource(id),
    enabled: !!id,
  });
}

export function useCreateKnowledgeSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateKnowledgeSourceRequest) => api.createKnowledgeSource(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
    },
  });
}

export function useUpdateKnowledgeSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateKnowledgeSourceRequest }) =>
      api.updateKnowledgeSource(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
      queryClient.invalidateQueries({ queryKey: ["knowledge-sources", variables.id] });
    },
  });
}

export function useEnableKnowledgeSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.enableKnowledgeSource(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
    },
  });
}

export function useDisableKnowledgeSource() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.disableKnowledgeSource(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
    },
  });
}

// ── Documents & Chunks ────────────────────────────────

export function useSourceDocuments(sourceId: string) {
  return useQuery({
    queryKey: ["knowledge-documents", sourceId],
    queryFn: () => api.listSourceDocuments(sourceId),
    enabled: !!sourceId,
  });
}

export function useDocumentChunks(documentId: string) {
  return useQuery({
    queryKey: ["knowledge-chunks", documentId],
    queryFn: () => api.listDocumentChunks(documentId),
    enabled: !!documentId,
  });
}

// ── Ingestion Jobs ────────────────────────────────────

export function useIngestionJobs(sourceId?: string) {
  return useQuery({
    queryKey: ["ingestion-jobs", { sourceId }],
    queryFn: () => api.listIngestionJobs(sourceId ? { source_id: sourceId } : undefined),
  });
}

export function useIngestionJob(id: string) {
  return useQuery({
    queryKey: ["ingestion-jobs", id],
    queryFn: () => api.getIngestionJob(id),
    enabled: !!id,
  });
}

export function useTriggerIndexing() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ sourceId, jobType }: { sourceId: string; jobType: string }) =>
      api.triggerIndexing(sourceId, jobType),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["ingestion-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["knowledge-sources"] });
    },
  });
}

// ── Retrieval Profiles ────────────────────────────────

export function useRetrievalProfiles() {
  return useQuery({
    queryKey: ["retrieval-profiles"],
    queryFn: () => api.listRetrievalProfiles(),
  });
}

export function useRetrievalProfile(id: string) {
  return useQuery({
    queryKey: ["retrieval-profiles", id],
    queryFn: () => api.getRetrievalProfile(id),
    enabled: !!id,
  });
}

export function useCreateRetrievalProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateRetrievalProfileRequest) => api.createRetrievalProfile(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["retrieval-profiles"] });
    },
  });
}

export function useUpdateRetrievalProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateRetrievalProfileRequest }) =>
      api.updateRetrievalProfile(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["retrieval-profiles"] });
      queryClient.invalidateQueries({ queryKey: ["retrieval-profiles", variables.id] });
    },
  });
}

// ── Retrieval Logs ────────────────────────────────────

export function useRetrievalLogs(workspaceId?: string, runId?: string) {
  return useQuery({
    queryKey: ["retrieval-logs", { workspaceId, runId }],
    queryFn: () => api.listRetrievalLogs({ workspace_id: workspaceId, run_id: runId }),
  });
}

export function useRetrievalLog(id: string) {
  return useQuery({
    queryKey: ["retrieval-logs", id],
    queryFn: () => api.getRetrievalLog(id),
    enabled: !!id,
  });
}
