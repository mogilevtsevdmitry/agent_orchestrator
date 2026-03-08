import { useState } from "react";
import { Link } from "react-router-dom";
import { formatDistanceToNow } from "date-fns";
import type { ApprovalResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { StatusBadge } from "@/components/shared/status-badge";
import { TruncatedId } from "@/components/shared/truncated-id";
import { RelativeTime } from "@/components/shared/relative-time";
import { ApprovalDecisionDialog } from "./approval-decision-dialog";

interface ApprovalCardProps {
  approval: ApprovalResponse;
}

function ExpiresIn({ expiresAt }: { expiresAt: string | null }) {
  const { t } = useTranslation();
  if (!expiresAt) return null;
  const date = new Date(expiresAt);
  const isPast = date < new Date();
  const timeStr = formatDistanceToNow(date, { addSuffix: true });
  return (
    <span className={isPast ? "text-red-600 dark:text-red-400" : "text-muted-foreground"}>
      {isPast ? t("approvals.expired", { time: timeStr }) : t("approvals.expires", { time: timeStr })}
    </span>
  );
}

export function ApprovalCard({ approval }: ApprovalCardProps) {
  const { t } = useTranslation();
  const [approveOpen, setApproveOpen] = useState(false);
  const [rejectOpen, setRejectOpen] = useState(false);
  const isPending = approval.status === "pending";

  return (
    <div className="rounded-xl border border-border bg-card p-5">
      {/* Header row */}
      <div className="flex items-start justify-between gap-3 mb-3">
        <div className="flex-1 min-w-0 space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <StatusBadge status={approval.status} />
            <span className="text-xs text-muted-foreground">
              {t("approvals.runLabel")}{" "}
              <Link
                to={`/runs/${approval.run_id}`}
                className="text-primary hover:underline font-mono"
                onClick={(e) => e.stopPropagation()}
              >
                {approval.run_id.slice(0, 8)}
              </Link>
            </span>
          </div>
          <div className="flex items-center gap-2 text-xs text-muted-foreground">
            <span>{t("approvals.stepLabel")}</span>
            <TruncatedId id={approval.step_id} />
          </div>
        </div>
        <div className="text-xs text-muted-foreground text-right flex-shrink-0">
          <ExpiresIn expiresAt={approval.expires_at} />
        </div>
      </div>

      {/* Decision info (non-pending) */}
      {!isPending && (
        <div className="mt-3 rounded-lg bg-muted p-3 space-y-1">
          {approval.reviewer && (
            <p className="text-sm">
              <span className="font-medium">{t("approvals.reviewer")}</span>{" "}
              <span className="text-muted-foreground">{approval.reviewer}</span>
            </p>
          )}
          {approval.comment && (
            <p className="text-sm">
              <span className="font-medium">{t("approvals.comment")}</span>{" "}
              <span className="text-muted-foreground">{approval.comment}</span>
            </p>
          )}
          {approval.decided_at && (
            <p className="text-sm text-muted-foreground">
              {t("approvals.decided")} <RelativeTime date={approval.decided_at} />
            </p>
          )}
        </div>
      )}

      {/* Action buttons for pending */}
      {isPending && (
        <div className="flex items-center gap-2 mt-4">
          <button
            onClick={() => setApproveOpen(true)}
            className="flex-1 rounded-lg bg-emerald-600 text-white px-3 py-2 text-sm font-medium hover:bg-emerald-700 transition-colors"
          >
            {t("approvals.approve")}
          </button>
          <button
            onClick={() => setRejectOpen(true)}
            className="flex-1 rounded-lg bg-destructive text-destructive-foreground px-3 py-2 text-sm font-medium hover:bg-destructive/90 transition-colors"
          >
            {t("approvals.reject")}
          </button>
        </div>
      )}

      <ApprovalDecisionDialog
        approval={approval}
        action="approve"
        open={approveOpen}
        onOpenChange={setApproveOpen}
      />
      <ApprovalDecisionDialog
        approval={approval}
        action="reject"
        open={rejectOpen}
        onOpenChange={setRejectOpen}
      />
    </div>
  );
}
