import { useState } from "react";
import { ArrowLeft, GitBranch, Play } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useAgents } from "@/hooks/use-agents";
import { useCreateRun } from "@/hooks/use-runs";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { QuickRunForm } from "./quick-run-form";
import { VisualPipelineBuilder } from "./visual-pipeline-builder";

export function NewRunPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const agentsQuery = useAgents();
  const createRunMutation = useCreateRun();

  const [mode, setMode] = useState<"quick" | "pipeline">("quick");
  const [task, setTask] = useState("");

  return (
    <div className="h-full flex flex-col">
      <div className="border-b border-border px-6 py-4 bg-background/90 backdrop-blur supports-[backdrop-filter]:bg-background/60">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link
              to="/runs"
              className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-1.5 text-sm text-muted-foreground hover:text-foreground hover:bg-muted transition-colors"
            >
              <ArrowLeft className="h-4 w-4" />
              {t("createRun.backToRuns")}
            </Link>
            <div>
              <h1 className="text-xl font-semibold tracking-tight">{t("createRun.title")}</h1>
              <p className="text-xs text-muted-foreground mt-0.5">{t("createRun.workspaceModeHint")}</p>
            </div>
          </div>

          <div className="inline-flex rounded-lg border border-border bg-background p-1">
            <button
              type="button"
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                mode === "quick"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              )}
              onClick={() => setMode("quick")}
            >
              <Play className="h-3.5 w-3.5" />
              {t("createRun.quickMode")}
            </button>
            <button
              type="button"
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                mode === "pipeline"
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground"
              )}
              onClick={() => setMode("pipeline")}
            >
              <GitBranch className="h-3.5 w-3.5" />
              {t("createRun.pipelineMode")}
            </button>
          </div>
        </div>
      </div>

      {mode === "quick" ? (
        <div className="flex-1 overflow-auto p-6">
          <div className="h-full min-h-full">
            <QuickRunForm
              agents={agentsQuery.data ?? []}
              isPending={createRunMutation.isPending}
              submitLabel={t("createRun.createRun")}
              submittingLabel={t("createRun.creating")}
              cancelLabel={t("createRun.cancel")}
              variant="workspace"
              onCancel={() => navigate("/runs")}
              onSubmit={async (payload) => {
                try {
                  const run = await createRunMutation.mutateAsync(payload);
                  navigate(`/runs/${run.id}`);
                } catch {
                  toast.error(t("runs.failedToLoad"));
                  throw new Error("create_run_failed");
                }
              }}
              t={t}
            />
          </div>
        </div>
      ) : (
        <div className="flex-1 min-h-0">
          <VisualPipelineBuilder
            agents={agentsQuery.data ?? []}
            userTask={task}
            onUserTaskChange={setTask}
            onRunCreated={(runId) => navigate(`/runs/${runId}`)}
            t={t}
          />
        </div>
      )}
    </div>
  );
}
