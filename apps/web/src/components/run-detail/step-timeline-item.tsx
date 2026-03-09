import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronRight, Circle, Loader2, PauseCircle, XCircle } from "lucide-react";
import type { StepResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { RelativeTime } from "@/components/shared/relative-time";
import { StepDetailPanel } from "./step-detail-panel";
import { cn } from "@/lib/utils";

interface StepTimelineItemProps {
  step: StepResponse;
  isLast: boolean;
}

function StepIcon({ status }: { status: string }) {
  switch (status) {
    case "completed":
      return <CheckCircle2 className="h-5 w-5 text-emerald-500" />;
    case "running":
      return <Loader2 className="h-5 w-5 text-amber-500 animate-spin" />;
    case "failed":
      return <XCircle className="h-5 w-5 text-red-500" />;
    case "paused":
      return <PauseCircle className="h-5 w-5 text-purple-500" />;
    default:
      return <Circle className="h-5 w-5 text-zinc-400" />;
  }
}

function lineColor(status: string): string {
  switch (status) {
    case "completed":
      return "border-emerald-200 dark:border-emerald-800";
    case "running":
      return "border-amber-200 dark:border-amber-800";
    case "failed":
      return "border-red-200 dark:border-red-800";
    case "paused":
      return "border-purple-200 dark:border-purple-800";
    default:
      return "border-zinc-200 dark:border-zinc-700";
  }
}

export function StepTimelineItem({ step, isLast }: StepTimelineItemProps) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="flex gap-4">
      {/* Left column: icon + line */}
      <div className="flex flex-col items-center flex-shrink-0">
        <div className="flex items-center justify-center">
          <StepIcon status={step.status} />
        </div>
        {!isLast && (
          <div className={cn("flex-1 w-0 border-l-2 mt-1 min-h-8", lineColor(step.status))} />
        )}
      </div>

      {/* Right column: content */}
      <div className="flex-1 pb-6">
        <button
          type="button"
          onClick={() => setExpanded((v) => !v)}
          className="flex items-center gap-2 mb-1 group cursor-pointer w-full text-left"
        >
          {expanded
            ? <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
            : <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
          }
          <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
            {t("runDetail.stepPrefix", { n: step.order + 1 })}
          </span>
          <span className="text-muted-foreground">·</span>
          <span className="text-sm font-semibold group-hover:text-primary transition-colors">{step.agent_name}</span>
          {step.title && (
            <>
              <span className="text-muted-foreground">·</span>
              <span className="text-sm text-muted-foreground">{step.title}</span>
            </>
          )}
        </button>

        <p className="text-sm text-foreground mb-2 leading-relaxed">{step.instruction}</p>

        {step.output_summary && !expanded && (
          <p className="text-xs text-muted-foreground bg-muted rounded-md px-3 py-1.5 mb-2 line-clamp-2">
            {step.output_summary}
          </p>
        )}

        {step.failure_reason && !expanded && (
          <p className="text-xs text-red-600 dark:text-red-400 bg-red-500/10 rounded-md px-3 py-1.5 mb-2">
            {step.failure_reason}
          </p>
        )}

        {!expanded && (
          <div className="flex items-center gap-4 text-xs text-muted-foreground flex-wrap">
            {step.started_at && (
              <span>
                {t("runDetail.started")} <RelativeTime date={step.started_at} />
              </span>
            )}
            {step.completed_at && (
              <span>
                {t("runDetail.completed")} <RelativeTime date={step.completed_at} />
              </span>
            )}
            {step.duration_ms > 0 && (
              <span>{step.duration_ms}ms</span>
            )}
          </div>
        )}

        {expanded && <StepDetailPanel step={step} />}
      </div>
    </div>
  );
}
