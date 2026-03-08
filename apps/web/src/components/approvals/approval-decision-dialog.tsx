import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { toast } from "sonner";
import { useApprovalDecision } from "@/hooks/use-approvals";
import type { ApprovalResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface ApprovalDecisionDialogProps {
  approval: ApprovalResponse;
  action: "approve" | "reject";
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function ApprovalDecisionDialog({
  approval,
  action,
  open,
  onOpenChange,
}: ApprovalDecisionDialogProps) {
  const { t } = useTranslation();
  const [reviewer, setReviewer] = useState("");
  const [comment, setComment] = useState("");
  const decisionMutation = useApprovalDecision();

  const isApprove = action === "approve";
  const title = isApprove ? t("approvalDialog.approveTitle") : t("approvalDialog.rejectTitle");

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    decisionMutation.mutate(
      {
        id: approval.id,
        action,
        data: { reviewer, comment },
      },
      {
        onSuccess: () => {
          toast.success(isApprove ? t("approvalDialog.approvedSuccess") : t("approvalDialog.rejectedSuccess"));
          onOpenChange(false);
          setReviewer("");
          setComment("");
        },
        onError: () => {
          toast.error(isApprove ? t("approvalDialog.approveFailed") : t("approvalDialog.rejectFailed"));
        },
      }
    );
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-full max-w-md rounded-xl border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
          <div className="flex items-center justify-between mb-5">
            <Dialog.Title className="text-lg font-semibold">{title}</Dialog.Title>
            <Dialog.Close asChild>
              <button className="rounded-lg p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label htmlFor="reviewer" className="block text-sm font-medium mb-1.5">
                {t("approvalDialog.reviewerLabel")} <span className="text-destructive">*</span>
              </label>
              <input
                id="reviewer"
                type="text"
                value={reviewer}
                onChange={(e) => setReviewer(e.target.value)}
                placeholder={t("approvalDialog.reviewerPlaceholder")}
                required
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              />
            </div>

            <div>
              <label htmlFor="comment" className="block text-sm font-medium mb-1.5">
                {t("approvalDialog.commentLabel")}
              </label>
              <textarea
                id="comment"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder={isApprove ? t("approvalDialog.approveCommentPlaceholder") : t("approvalDialog.rejectCommentPlaceholder")}
                rows={3}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent resize-none"
              />
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
                >
                  {t("approvalDialog.cancel")}
                </button>
              </Dialog.Close>
              <button
                type="submit"
                disabled={decisionMutation.isPending || !reviewer.trim()}
                className={cn(
                  "rounded-lg px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed",
                  isApprove
                    ? "bg-emerald-600 text-white hover:bg-emerald-700"
                    : "bg-destructive text-destructive-foreground hover:bg-destructive/90"
                )}
              >
                {decisionMutation.isPending
                  ? t("approvalDialog.submitting")
                  : isApprove
                  ? t("approvals.approve")
                  : t("approvals.reject")}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
