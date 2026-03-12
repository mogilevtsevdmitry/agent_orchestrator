import type { StepResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { StepTimelineItem } from "./step-timeline-item";

interface StepTimelineProps {
  steps: StepResponse[];
}

export function StepTimeline({ steps }: StepTimelineProps) {
  const { t } = useTranslation();

  if (steps.length === 0) {
    return (
      <p className="text-sm text-muted-foreground py-8 text-center">
        {t("runDetail.noSteps")}
      </p>
    );
  }

  const sorted = [...steps].sort((a, b) => a.order - b.order);

  return (
    <div className="space-y-0 pt-2 scrollbar-hidden">
      {sorted.map((step, i) => (
        <StepTimelineItem
          key={step.id}
          step={step}
          isLast={i === sorted.length - 1}
        />
      ))}
    </div>
  );
}
