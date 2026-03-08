import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";

export function useRunEvents(id: string | undefined) {
  return useQuery({
    queryKey: ["run-events", id],
    queryFn: () => api.getRunEvents(id!),
    enabled: Boolean(id),
  });
}
