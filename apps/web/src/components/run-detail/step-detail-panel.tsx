import type { StepResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { RelativeTime } from "@/components/shared/relative-time";
import { StatusBadge } from "@/components/shared/status-badge";

interface StepDetailPanelProps {
  step: StepResponse;
}

export function StepDetailPanel({ step }: StepDetailPanelProps) {
  const { t } = useTranslation();

  return (
    <div className="rounded-lg border border-border bg-muted/30 p-4 mt-2 space-y-4 text-sm">
      {/* Overview Row */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div>
          <dt className="text-xs text-muted-foreground">{t("stepDetail.status")}</dt>
          <dd className="mt-1"><StatusBadge status={step.status} /></dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">{t("stepDetail.agent")}</dt>
          <dd className="mt-1 font-medium">{step.agent_name || "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">{t("stepDetail.duration")}</dt>
          <dd className="mt-1 font-mono">{step.duration_ms > 0 ? `${step.duration_ms}ms` : "—"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">{t("stepDetail.validation")}</dt>
          <dd className="mt-1 font-mono">{step.validation_status || "—"}</dd>
        </div>
      </div>

      {/* Instruction */}
      <div>
        <dt className="text-xs text-muted-foreground mb-1">{t("stepDetail.instruction")}</dt>
        <dd className="rounded bg-muted p-3 font-mono text-xs whitespace-pre-wrap">
          {step.instruction || "—"}
        </dd>
      </div>

      {/* Output Summary */}
      {step.output_summary && (
        <div>
          <dt className="text-xs text-muted-foreground mb-1">{t("stepDetail.outputSummary")}</dt>
          <dd className="rounded bg-muted p-3 text-xs whitespace-pre-wrap">
            {step.output_summary}
          </dd>
        </div>
      )}

      {/* Failure Reason */}
      {step.failure_reason && (
        <div>
          <dt className="text-xs text-red-600 dark:text-red-400 mb-1">{t("stepDetail.failureReason")}</dt>
          <dd className="rounded bg-red-500/10 p-3 text-xs text-red-700 dark:text-red-300 whitespace-pre-wrap">
            {step.failure_reason}
          </dd>
        </div>
      )}

      {/* Timestamps */}
      <div className="flex items-center gap-6 text-xs text-muted-foreground pt-1">
        {step.started_at && (
          <span>{t("runDetail.started")}: <RelativeTime date={step.started_at} /></span>
        )}
        {step.completed_at && (
          <span>{t("runDetail.completed")}: <RelativeTime date={step.completed_at} /></span>
        )}
      </div>
    </div>
  );
}
