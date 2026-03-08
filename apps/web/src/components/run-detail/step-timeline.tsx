import type { StepResponse } from "@/lib/api-client";
import { StepTimelineItem } from "./step-timeline-item";

interface StepTimelineProps {
  steps: StepResponse[];
}

export function StepTimeline({ steps }: StepTimelineProps) {
  if (steps.length === 0) {
    return (
      <p className="text-sm text-muted-foreground py-8 text-center">
        No steps have been generated yet.
      </p>
    );
  }

  const sorted = [...steps].sort((a, b) => a.order - b.order);

  return (
    <div className="space-y-0 pt-2">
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
