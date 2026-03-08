import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CreateRunRequest, type ListRunsParams } from "@/lib/api-client";
import { POLLING } from "@/lib/constants";

export function useRuns(params?: ListRunsParams) {
  return useQuery({
    queryKey: ["runs", params],
    queryFn: () => api.listRuns(params),
    refetchInterval: POLLING.ACTIVE_RUNS,
  });
}

export function useCreateRun() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreateRunRequest) => api.createRun(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["runs"] });
    },
  });
}

type RunAction = "pause" | "resume" | "cancel";

export function useRunAction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: string; action: RunAction }) => {
      switch (action) {
        case "pause":
          return api.pauseRun(id);
        case "resume":
          return api.resumeRun(id);
        case "cancel":
          return api.cancelRun(id);
      }
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["runs"] });
      queryClient.invalidateQueries({ queryKey: ["run", variables.id] });
    },
  });
}
