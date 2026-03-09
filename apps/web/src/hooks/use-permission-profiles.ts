import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  api,
  type CreatePermissionProfileRequest,
  type UpdatePermissionProfileRequest,
} from "@/lib/api-client";

export function usePermissionProfiles(enabledOnly = false) {
  return useQuery({
    queryKey: ["permission-profiles", { enabledOnly }],
    queryFn: () => api.listPermissionProfiles(enabledOnly),
  });
}

export function usePermissionProfile(id: string) {
  return useQuery({
    queryKey: ["permission-profiles", id],
    queryFn: () => api.getPermissionProfile(id),
    enabled: !!id,
  });
}

export function useCreatePermissionProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: CreatePermissionProfileRequest) => api.createPermissionProfile(data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["permission-profiles"] });
    },
  });
}

export function useUpdatePermissionProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id: string; data: UpdatePermissionProfileRequest }) =>
      api.updatePermissionProfile(id, data),
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ["permission-profiles"] });
      queryClient.invalidateQueries({ queryKey: ["permission-profiles", variables.id] });
    },
  });
}

export function useEnablePermissionProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.enablePermissionProfile(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["permission-profiles"] });
    },
  });
}

export function useDisablePermissionProfile() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.disablePermissionProfile(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["permission-profiles"] });
    },
  });
}
