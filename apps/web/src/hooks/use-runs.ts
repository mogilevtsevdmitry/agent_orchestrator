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

type RunAction = "pause" | "resume" | "cancel" | "retry_step";

export function useRunAction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (
      { id, action, comment, stepId }: { id: string; action: RunAction; comment?: string; stepId?: string }
    ) => {
      switch (action) {
        case "pause":
          return api.pauseRun(id);
        case "resume":
          return api.resumeRun(id, { comment });
        case "cancel":
          return api.cancelRun(id);
        case "retry_step":
          if (!stepId) {
            throw new Error("stepId is required for retry_step");
          }
          return api.retryRunStep(id, stepId);
      }
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["runs"] });
      queryClient.invalidateQueries({ queryKey: ["run", variables.id] });
    },
  });
}
