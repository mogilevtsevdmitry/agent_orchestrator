import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";

export function useRunDecisions(id: string | undefined) {
  return useQuery({
    queryKey: ["run-decisions", id],
    queryFn: () => api.getRunDecisions(id!),
    enabled: Boolean(id),
  });
}

export function useRunSummary(id: string | undefined) {
  return useQuery({
    queryKey: ["run-summary", id],
    queryFn: () => api.getRunSummary(id!),
    enabled: Boolean(id),
  });
}
