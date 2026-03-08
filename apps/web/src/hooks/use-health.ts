import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import { POLLING } from "@/lib/constants";

export function useHealth() {
  return useQuery({
    queryKey: ["health"],
    queryFn: () => api.health(),
    refetchInterval: POLLING.HEALTH,
  });
}
