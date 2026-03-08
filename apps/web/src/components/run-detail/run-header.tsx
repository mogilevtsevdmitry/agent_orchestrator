import { useState } from "react";
import { PauseCircle, PlayCircle, XCircle } from "lucide-react";
import type { RunResponse } from "@/lib/api-client";
import { RUN_ACTIONS } from "@/lib/constants";
import { StatusBadge } from "@/components/shared/status-badge";
import { RelativeTime } from "@/components/shared/relative-time";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { cn } from "@/lib/utils";

interface RunHeaderProps {
  run: RunResponse;
  onAction: (action: string) => void;
}

export function RunHeader({ run, onAction }: RunHeaderProps) {
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false);
  const actions = RUN_ACTIONS[run.status] ?? [];

  return (
    <div className="flex items-start justify-between gap-4 mb-6">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-3 mb-2">
          <StatusBadge status={run.status} size="md" />
        </div>
        <h2 className="text-xl font-semibold leading-tight mb-3 break-words">
          {run.user_task}
        </h2>
        <div className="flex items-center gap-4 text-sm text-muted-foreground flex-wrap">
          <span>
            Created <RelativeTime date={run.created_at} />
          </span>
          {run.updated_at !== run.created_at && (
            <span>
              Updated <RelativeTime date={run.updated_at} />
            </span>
          )}
        </div>
      </div>

      {/* Action buttons */}
      {actions.length > 0 && (
        <div className="flex items-center gap-2 flex-shrink-0">
          {actions.includes("pause") && (
            <button
              onClick={() => onAction("pause")}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium",
                "hover:bg-muted transition-colors"
              )}
            >
              <PauseCircle className="h-4 w-4" />
              Pause
            </button>
          )}
          {actions.includes("resume") && (
            <button
              onClick={() => onAction("resume")}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg bg-primary text-primary-foreground px-3 py-2 text-sm font-medium",
                "hover:bg-primary/90 transition-colors"
              )}
            >
              <PlayCircle className="h-4 w-4" />
              Resume
            </button>
          )}
          {actions.includes("cancel") && (
            <>
              <button
                onClick={() => setCancelDialogOpen(true)}
                className={cn(
                  "inline-flex items-center gap-2 rounded-lg bg-destructive text-destructive-foreground px-3 py-2 text-sm font-medium",
                  "hover:bg-destructive/90 transition-colors"
                )}
              >
                <XCircle className="h-4 w-4" />
                Cancel
              </button>
              <ConfirmDialog
                open={cancelDialogOpen}
                onOpenChange={setCancelDialogOpen}
                title="Cancel Run"
                description="Are you sure you want to cancel this run? This action cannot be undone."
                onConfirm={() => onAction("cancel")}
                variant="destructive"
              />
            </>
          )}
        </div>
      )}
    </div>
  );
}
