import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CreateWorkspaceRequest, type UpdateWorkspaceRequest } from "@/lib/api-client";

export function useWorkspaces(includeArchived = false) {
  return useQuery({
    queryKey: ["workspaces", { includeArchived }],
    queryFn: () => api.listWorkspaces(includeArchived),
  });
}

export function useWorkspace(id: string) {
  return useQuery({
    queryKey: ["workspaces", id],
    queryFn: () => api.getWorkspace(id),
    enabled: !!id,
  });
}

export function useCreateWorkspace() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateWorkspaceRequest) => api.createWorkspace(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workspaces"] });
    },
  });
}

export function useUpdateWorkspace() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateWorkspaceRequest }) =>
      api.updateWorkspace(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["workspaces"] });
      queryClient.invalidateQueries({ queryKey: ["workspaces", variables.id] });
    },
  });
}

export function useScanWorkspace() {
  return useMutation({
    mutationFn: (id: string) => api.scanWorkspace(id),
  });
}

export function useValidateWorkspace() {
  return useMutation({
    mutationFn: (id: string) => api.validateWorkspace(id),
  });
}

export function useSetDefaultWorkspace() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.setDefaultWorkspace(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["workspaces"] });
    },
  });
}
