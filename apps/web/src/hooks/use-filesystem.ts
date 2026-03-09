import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";

export function useBrowseDirectory(path: string) {
  return useQuery({
    queryKey: ["fs", "browse", path],
    queryFn: () => api.browseDirectory(path || undefined),
    placeholderData: (prev) => prev,
  });
}
