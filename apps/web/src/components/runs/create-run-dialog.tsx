import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useAgents } from "@/hooks/use-agents";
import { useCreateRun } from "@/hooks/use-runs";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { QuickRunForm } from "./quick-run-form";
import { VisualPipelineBuilder } from "./visual-pipeline-builder";

interface CreateRunDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateRunDialog({ open, onOpenChange }: CreateRunDialogProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const agentsQuery = useAgents();
  const createRunMutation = useCreateRun();

  const [mode, setMode] = useState<"quick" | "pipeline">("quick");
  const [task, setTask] = useState("");

  function handleRunCreated(runId: string) {
    onOpenChange(false);
    setTask("");
    setMode("quick");
    navigate(`/runs/${runId}`);
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content
          className={cn(
            "fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-full rounded-xl border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95",
            mode === "quick" ? "max-w-3xl" : "max-w-[1320px]"
          )}
        >
          <div className="flex items-center justify-between mb-5">
            <Dialog.Title className="text-lg font-semibold">{t("createRun.title")}</Dialog.Title>
            <Dialog.Close asChild>
              <button className="rounded-lg p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <div className="mb-4">
            <div className="inline-flex rounded-lg border border-border bg-background p-1">
              <button
                type="button"
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm transition-colors",
                  mode === "quick" ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground"
                )}
                onClick={() => setMode("quick")}
              >
                {t("createRun.quickMode")}
              </button>
              <button
                type="button"
                className={cn(
                  "rounded-md px-3 py-1.5 text-sm transition-colors",
                  mode === "pipeline"
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground"
                )}
                onClick={() => setMode("pipeline")}
              >
                {t("createRun.pipelineMode")}
              </button>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">
              {mode === "quick" ? t("createRun.quickModeHelp") : t("createRun.pipelineModeHelp")}
            </p>
          </div>

          {mode === "quick" ? (
            <QuickRunForm
              agents={agentsQuery.data ?? []}
              isPending={createRunMutation.isPending}
              submitLabel={t("createRun.createRun")}
              submittingLabel={t("createRun.creating")}
              cancelLabel={t("createRun.cancel")}
              variant="compact"
              onCancel={() => onOpenChange(false)}
              onSubmit={async (payload) => {
                try {
                  const run = await createRunMutation.mutateAsync(payload);
                  onOpenChange(false);
                  setTask("");
                  navigate(`/runs/${run.id}`);
                } catch {
                  toast.error(t("runs.failedToLoad"));
                  throw new Error("create_run_failed");
                }
              }}
              t={t}
            />
          ) : (
            <VisualPipelineBuilder
              agents={agentsQuery.data ?? []}
              userTask={task}
              onUserTaskChange={setTask}
              onRunCreated={handleRunCreated}
              disabled={createRunMutation.isPending}
              t={t}
            />
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
