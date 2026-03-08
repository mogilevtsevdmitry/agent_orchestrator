import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApprovalDecision } from "@/lib/api-client";
import { POLLING } from "@/lib/constants";

export function useApprovals(status?: string) {
  return useQuery({
    queryKey: ["approvals", status],
    queryFn: () => api.listApprovals(status),
    refetchInterval: POLLING.APPROVALS,
  });
}

type ApprovalDecisionInput = {
  id: string;
  action: "approve" | "reject";
  data: ApprovalDecision;
};

export function useApprovalDecision() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, data }: ApprovalDecisionInput) => {
      if (action === "approve") return api.approveApproval(id, data);
      return api.rejectApproval(id, data);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["approvals"] });
    },
  });
}
