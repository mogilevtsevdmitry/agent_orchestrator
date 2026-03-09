import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type ExchangeGitHubOAuthCodeRequest,
} from "@/lib/api-client";

export function useGitHubConnections() {
  return useQuery({
    queryKey: ["github", "connections"],
    queryFn: () => api.listGitHubConnections(),
  });
}

export function useGitHubRepositories(connectionId: string, enabled = true) {
  return useQuery({
    queryKey: ["github", "connections", connectionId, "repositories"],
    queryFn: () => api.listGitHubRepositories(connectionId),
    enabled: !!connectionId && enabled,
  });
}

export function useGitHubOAuthUrl() {
  return useMutation({
    mutationFn: (params: { redirect_uri?: string; state?: string; scope?: string }) =>
      api.getGitHubOAuthUrl(params),
  });
}

export function useExchangeGitHubOAuthCode() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ExchangeGitHubOAuthCodeRequest) => api.exchangeGitHubOAuthCode(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["github", "connections"] });
    },
  });
}

export function useDeleteGitHubConnection() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.deleteGitHubConnection(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["github", "connections"] });
    },
  });
}
