import { useEffect } from "react";
import { useParams } from "react-router-dom";
import * as Tabs from "@radix-ui/react-tabs";
import { useQuery } from "@tanstack/react-query";
import { Download, FileText } from "lucide-react";
import { toast } from "sonner";
import { useRunDetail } from "@/hooks/use-run-detail";
import { useRunAction } from "@/hooks/use-runs";
import { api } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { RunHeader } from "./run-header";
import { StepTimeline } from "./step-timeline";
import { EventsTab } from "./events-tab";
import { LogsTab } from "./logs-tab";
import { ArtifactsTab } from "./artifacts-tab";
import { UsageTab } from "./usage-tab";
import { WhyTab } from "./why-tab";
import { cn } from "@/lib/utils";

const TAB_KEYS = ["steps", "events", "logs", "artifacts", "usage", "why"] as const;
const TAB_I18N: Record<string, string> = {
  steps: "runDetail.steps",
  events: "runDetail.events",
  logs: "runDetail.logs",
  artifacts: "runDetail.artifacts",
  usage: "runDetail.usage",
  why: "runDetail.why",
};

export function RunDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const runDetailQuery = useRunDetail(id);
  const artifactsQuery = useQuery({
    queryKey: ["run-artifacts", id],
    queryFn: () => api.getRunArtifacts(id as string),
    enabled: Boolean(id),
  });
  const runActionMutation = useRunAction();
  const liveRun = runDetailQuery.data?.run;

  useEffect(() => {
    if (!id || !liveRun) return;
    void artifactsQuery.refetch();
  }, [artifactsQuery.refetch, id, liveRun?.status, liveRun?.updated_at]);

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

  const runData = runDetailQuery.data;
  const run = runData.run;
  const steps = runData.steps;
  const artifacts = artifactsQuery.data ?? [];
  const reportArtifacts = artifacts.filter((artifact) => {
    const tags = Array.isArray(artifact.tags) ? artifact.tags : [];
    if (tags.includes("report")) {
      return true;
    }
    return /(?:^|[-_/])(report|review-report|отчет|отчёт)(?:[-_.\/]|$)/i.test(artifact.path);
  });
  const failedStepId = [...steps]
    .sort((a, b) => b.order - a.order)
    .find((step) => step.status === "failed")?.id ?? null;

  async function downloadArtifact(artifactId: string, path: string) {
    try {
      const blob = await api.downloadRunArtifact(run.id, artifactId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = path.split("/").pop() || `${artifactId}.txt`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      const message = error instanceof Error ? error.message : t("runDetail.downloadFailed");
      toast.error(message);
    }
  }

  return (
    <div>
      <RunHeader run={run} failedStepId={failedStepId} onAction={handleAction} />

      {reportArtifacts.length > 0 && (
        <section className="mb-6 rounded-2xl border border-emerald-500/20 bg-emerald-500/5 p-4">
          <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
            <div className="min-w-0">
              <div className="text-sm font-semibold text-foreground">{t("runDetail.generatedReportsTitle")}</div>
              <p className="mt-1 text-sm text-muted-foreground">{t("runDetail.generatedReportsDescription")}</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {reportArtifacts.map((artifact) => {
                const filename = artifact.path.split("/").pop() || artifact.id;
                return (
                  <button
                    key={artifact.id}
                    type="button"
                    onClick={() => void downloadArtifact(artifact.id, artifact.path)}
                    className="inline-flex max-w-full items-center gap-2 rounded-lg border border-emerald-500/30 bg-background/70 px-3 py-2 text-sm font-medium text-foreground transition-colors hover:bg-background"
                  >
                    <FileText className="h-4 w-4 flex-shrink-0 text-emerald-400" />
                    <span className="max-w-[18rem] truncate">{filename}</span>
                    <Download className="h-4 w-4 flex-shrink-0 text-muted-foreground" />
                  </button>
                );
              })}
            </div>
          </div>
        </section>
      )}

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
              {tab === "artifacts" && artifacts.length > 0 && (
                <span className="ml-1.5 rounded-full bg-muted px-1.5 py-0.5 text-xs">
                  {artifacts.length}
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
        <Tabs.Content value="why">
          <WhyTab runId={run.id} />
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
