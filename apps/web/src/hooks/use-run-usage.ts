import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";

export function useRunUsage(id: string | undefined) {
  return useQuery({
    queryKey: ["run-usage", id],
    queryFn: () => api.getRunUsage(id!),
    enabled: Boolean(id),
  });
}
