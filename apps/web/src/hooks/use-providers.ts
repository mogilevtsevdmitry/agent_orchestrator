import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type CreateProviderRequest,
  type SyncModelsRequest,
  type UpdateProviderRequest,
} from "@/lib/api-client";

export function useProviders(enabledOnly = false) {
  return useQuery({
    queryKey: ["providers", { enabledOnly }],
    queryFn: () => api.listProviders(enabledOnly),
  });
}

export function useProvider(id: string) {
  return useQuery({
    queryKey: ["providers", id],
    queryFn: () => api.getProvider(id),
    enabled: !!id,
  });
}

export function useCreateProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateProviderRequest) => api.createProvider(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });
}

export function useUpdateProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdateProviderRequest }) =>
      api.updateProvider(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
      queryClient.invalidateQueries({ queryKey: ["providers", variables.id] });
    },
  });
}

export function useTestProvider() {
  return useMutation({
    mutationFn: (id: string) => api.testProvider(id),
  });
}

export function useEnableProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.enableProvider(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });
}

export function useDisableProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.disableProvider(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });
}

export function useDeleteProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteProvider(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });
}

export function useSetDefaultProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.setDefaultProvider(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["providers"] });
    },
  });
}

export function useProviderModels(providerId: string) {
  return useQuery({
    queryKey: ["providers", providerId, "models"],
    queryFn: () => api.listProviderModels(providerId),
    enabled: !!providerId,
  });
}

export function useSyncProviderModels() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: SyncModelsRequest }) =>
      api.syncProviderModels(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["providers", variables.id, "models"] });
    },
  });
}
