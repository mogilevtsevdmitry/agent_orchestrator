import { useParams } from "react-router-dom";
import * as Tabs from "@radix-ui/react-tabs";
import { toast } from "sonner";
import { useRunDetail } from "@/hooks/use-run-detail";
import { useRunAction } from "@/hooks/use-runs";
import { useTranslation } from "@/lib/i18n";
import { RunHeader } from "./run-header";
import { StepTimeline } from "./step-timeline";
import { EventsTab } from "./events-tab";
import { LogsTab } from "./logs-tab";
import { ArtifactsTab } from "./artifacts-tab";
import { UsageTab } from "./usage-tab";
import { cn } from "@/lib/utils";

const TAB_KEYS = ["steps", "events", "logs", "artifacts", "usage"] as const;
const TAB_I18N: Record<string, string> = {
  steps: "runDetail.steps",
  events: "runDetail.events",
  logs: "runDetail.logs",
  artifacts: "runDetail.artifacts",
  usage: "runDetail.usage",
};

export function RunDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const runDetailQuery = useRunDetail(id);
  const runActionMutation = useRunAction();

  function handleAction(action: string, comment?: string, stepId?: string) {
    if (!id) return;
    runActionMutation.mutate(
      { id, action: action as "pause" | "resume" | "cancel" | "retry_step", comment, stepId },
      {
        onSuccess: () => {
          toast.success(t("runDetail.actionSuccess", { action }));
        },
        onError: () => {
          toast.error(t("runDetail.actionFailed", { action }));
        },
      }
    );
  }

  if (runDetailQuery.isLoading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-8 bg-muted rounded w-1/3" />
        <div className="h-6 bg-muted rounded w-2/3" />
        <div className="h-4 bg-muted rounded w-1/4" />
      </div>
    );
  }

  if (runDetailQuery.isError || !runDetailQuery.data) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-sm text-muted-foreground">
          {id ? t("runDetail.notFound") : t("runDetail.invalidId")}
        </p>
      </div>
    );
  }

  const { run, steps } = runDetailQuery.data;
  const failedStepId = [...steps]
    .sort((a, b) => b.order - a.order)
    .find((step) => step.status === "failed")?.id ?? null;

  return (
    <div>
      <RunHeader run={run} failedStepId={failedStepId} onAction={handleAction} />

      <Tabs.Root defaultValue="steps">
        <Tabs.List className="flex border-b border-border mb-6 -mt-2">
          {TAB_KEYS.map((tab) => (
            <Tabs.Trigger
              key={tab}
              value={tab}
              className={cn(
                "px-4 py-2 text-sm font-medium capitalize transition-colors border-b-2 -mb-px",
                "text-muted-foreground border-transparent",
                "hover:text-foreground",
                "data-[state=active]:text-foreground data-[state=active]:border-primary"
              )}
            >
              {t(TAB_I18N[tab])}
              {tab === "steps" && steps.length > 0 && (
                <span className="ml-1.5 rounded-full bg-muted px-1.5 py-0.5 text-xs">
                  {steps.length}
                </span>
              )}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        <Tabs.Content value="steps">
          <StepTimeline steps={steps} />
        </Tabs.Content>
        <Tabs.Content value="events">
          <EventsTab runId={run.id} />
        </Tabs.Content>
        <Tabs.Content value="logs">
          <LogsTab runId={run.id} />
        </Tabs.Content>
        <Tabs.Content value="artifacts">
          <ArtifactsTab runId={run.id} />
        </Tabs.Content>
        <Tabs.Content value="usage">
          <UsageTab runId={run.id} />
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
