import { useState } from "react";
import { ArrowLeft, GitBranch, Play } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useAgents } from "@/hooks/use-agents";
import { useCreateRun } from "@/hooks/use-runs";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { VisualPipelineBuilder } from "./visual-pipeline-builder";

export function NewRunPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const agentsQuery = useAgents();
  const createRunMutation = useCreateRun();

  const [mode, setMode] = useState<"quick" | "pipeline">("quick");
  const [task, setTask] = useState("");
  const [selectedAgent, setSelectedAgent] = useState("");

  function handleQuickSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!task.trim()) {
      toast.error(t("createRun.taskRequired"));
      return;
    }

    createRunMutation.mutate(
      {
        user_task: task.trim(),
        agent: selectedAgent || undefined,
      },
      {
        onSuccess: (run) => {
          navigate(`/runs/${run.id}`);
        },
        onError: () => {
          toast.error(t("runs.failedToLoad"));
        },
      }
    );
  }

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
          <form onSubmit={handleQuickSubmit} className="mx-auto w-full max-w-3xl rounded-xl border border-border bg-card p-6 space-y-5">
            <div>
              <label htmlFor="task" className="block text-sm font-medium mb-1.5">
                {t("createRun.taskLabel")} <span className="text-destructive">*</span>
              </label>
              <textarea
                id="task"
                value={task}
                onChange={(e) => setTask(e.target.value)}
                placeholder={t("createRun.taskPlaceholder")}
                required
                rows={7}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent resize-none"
              />
            </div>

            <div>
              <label htmlFor="agent" className="block text-sm font-medium mb-1.5">
                {t("createRun.agentLabel")}
              </label>
              <select
                id="agent"
                value={selectedAgent}
                onChange={(e) => setSelectedAgent(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              >
                <option value="">{t("createRun.autoSelect")}</option>
                {agentsQuery.data?.map((agent) => (
                  <option key={agent.name} value={agent.name}>
                    {agent.name} (v{agent.version})
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-muted-foreground">{t("createRun.agentHelp")}</p>
            </div>

            <div className="flex justify-end gap-3 pt-2">
              <Link
                to="/runs"
                className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
              >
                {t("createRun.cancel")}
              </Link>
              <button
                type="submit"
                disabled={createRunMutation.isPending || !task.trim()}
                className={cn(
                  "rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium transition-colors",
                  "hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed"
                )}
              >
                {createRunMutation.isPending ? t("createRun.creating") : t("createRun.createRun")}
              </button>
            </div>
          </form>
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
