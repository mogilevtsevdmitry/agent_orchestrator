import { CheckCircle2, Circle, Loader2, PauseCircle, XCircle } from "lucide-react";
import type { StepResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { RelativeTime } from "@/components/shared/relative-time";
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
        <div className="flex items-center gap-2 mb-1">
          <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
            {t("runDetail.stepPrefix", { n: step.order + 1 })}
          </span>
          <span className="text-muted-foreground">·</span>
          <span className="text-sm font-semibold">{step.agent_name}</span>
        </div>
        <p className="text-sm text-foreground mb-2 leading-relaxed">{step.instruction}</p>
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
        </div>
      </div>
    </div>
  );
}
