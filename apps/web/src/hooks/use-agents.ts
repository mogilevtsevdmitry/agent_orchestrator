import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import type { CreateAgentRequest, ListAgentsParams, UpdateAgentRequest } from "@/lib/api-client";

export function useAgents(params?: ListAgentsParams) {
  return useQuery({
    queryKey: ["agents", params],
    queryFn: () => api.listAgents(params),
  });
}

export function useAgent(id: string) {
  return useQuery({
    queryKey: ["agents", id],
    queryFn: () => api.getAgent(id),
    enabled: !!id,
  });
}

export function useCreateAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateAgentRequest) => api.createAgent(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agents"] });
    },
  });
}

export function useUpdateAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateAgentRequest }) =>
      api.updateAgent(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["agents"] });
      queryClient.invalidateQueries({ queryKey: ["agents", variables.id] });
    },
  });
}

export function useEnableAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.enableAgent(id),
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ["agents"] });
      queryClient.invalidateQueries({ queryKey: ["agents", id] });
    },
  });
}

export function useDisableAgent() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.disableAgent(id),
    onSuccess: (_data, id) => {
      queryClient.invalidateQueries({ queryKey: ["agents"] });
      queryClient.invalidateQueries({ queryKey: ["agents", id] });
    },
  });
}

export function useScanAgents() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => api.scanAgents(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["agents"] });
    },
  });
}
