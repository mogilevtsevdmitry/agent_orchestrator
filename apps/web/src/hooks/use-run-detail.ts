import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import { POLLING } from "@/lib/constants";

const ACTIVE_STATUSES = new Set(["running", "planning", "ready", "paused", "needs_clarification", "created"]);

export function useRunDetail(id: string | undefined) {
  return useQuery({
    queryKey: ["run", id],
    queryFn: () => api.getRun(id!),
    enabled: Boolean(id),
    refetchInterval: (query) => {
      const data = query.state.data;
      if (!data) return POLLING.RUN_DETAIL;
      return ACTIVE_STATUSES.has(data.run.status) ? POLLING.RUN_DETAIL : false;
    },
  });
}
