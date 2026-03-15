import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type CreatePipelineRequest,
  type RunPipelineRequest,
  type UpdatePipelineRequest,
} from "@/lib/api-client";

export function usePipelines(workspaceId?: string) {
  return useQuery({
    queryKey: ["pipelines", workspaceId],
    queryFn: () => api.listPipelines(workspaceId),
  });
}

export function usePipelineTemplates(workspaceId?: string) {
  return useQuery({
    queryKey: ["pipeline-templates", workspaceId],
    queryFn: () => api.listPipelineTemplates(workspaceId),
  });
}

export function useCreatePipeline() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreatePipelineRequest) => api.createPipeline(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["pipelines"] });
    },
  });
}

export function useUpdatePipeline() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdatePipelineRequest }) =>
      api.updatePipeline(id, data),
    onSuccess: (_data, vars) => {
      queryClient.invalidateQueries({ queryKey: ["pipelines"] });
      queryClient.invalidateQueries({ queryKey: ["pipeline", vars.id] });
    },
  });
}

export function useValidatePipeline() {
  return useMutation({
    mutationFn: (id: string) => api.validatePipeline(id),
  });
}

export function useRunPipeline() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: RunPipelineRequest }) =>
      api.runPipeline(id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}

export function useCreatePipelineTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreatePipelineRequest) => api.createPipelineTemplate(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["pipeline-templates"] });
    },
  });
}

export function useUsePipelineTemplate() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (templateId: string) => api.usePipelineTemplate(templateId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["pipelines"] });
    },
  });
}
