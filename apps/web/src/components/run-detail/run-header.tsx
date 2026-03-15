import { useEffect, useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Bot, PauseCircle, PlayCircle, RotateCcw, Shield, XCircle, Zap } from "lucide-react";
import type { RunResponse } from "@/lib/api-client";
import { RUN_ACTIONS } from "@/lib/constants";
import { useTranslation } from "@/lib/i18n";
import { StatusBadge } from "@/components/shared/status-badge";
import { RelativeTime } from "@/components/shared/relative-time";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { cn } from "@/lib/utils";

interface RunHeaderProps {
  run: RunResponse;
  failedStepId?: string | null;
  onAction: (action: string, comment?: string, stepId?: string) => void;
}

const AUTONOMY_CONFIG: Record<string, { icon: typeof Shield; label: string; className: string }> = {
  manual: { icon: Shield, label: "Manual", className: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300" },
  assisted: { icon: Zap, label: "Assisted", className: "bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300" },
  autonomous: { icon: Bot, label: "Autonomous", className: "bg-purple-100 text-purple-700 dark:bg-purple-900 dark:text-purple-300" },
};

function AutonomyBadge({ mode }: { mode: string }) {
  const config = AUTONOMY_CONFIG[mode];
  if (!config) return null;
  const Icon = config.icon;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${config.className}`}>
      <Icon className="h-3 w-3" />
      {config.label}
    </span>
  );
}

export function RunHeader({ run, failedStepId, onAction }: RunHeaderProps) {
  const { t } = useTranslation();
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false);
  const [resumeDialogOpen, setResumeDialogOpen] = useState(false);
  const [resumeComment, setResumeComment] = useState("");
  const [questionAnswers, setQuestionAnswers] = useState<string[]>([]);
  const actions = RUN_ACTIONS[run.status] ?? [];
  const clarificationQuestions = useMemo(() => {
    const raw = run.config?.clarification_questions;
    if (!Array.isArray(raw)) {
      return [];
    }
    return raw.map((item) => String(item).trim()).filter(Boolean);
  }, [run.config]);
  const clarificationDiagnostics = useMemo(() => {
    const raw = run.config?.clarification_diagnostics;
    if (!Array.isArray(raw)) {
      return [];
    }
    return raw.map((item) => String(item).trim()).filter(Boolean);
  }, [run.config]);
  const resumeLabel = clarificationQuestions.length > 0
    ? t("runDetail.answerQuestions")
    : t("runDetail.provideClarification");
  const canRetryStep = actions.includes("retry_step") && Boolean(failedStepId);
  const hasVisibleActions = actions.some((action) => {
    if (action === "retry_step") {
      return canRetryStep;
    }
    return true;
  });

  useEffect(() => {
    if (!resumeDialogOpen) {
      return;
    }
    setQuestionAnswers(clarificationQuestions.map(() => ""));
  }, [clarificationQuestions, resumeDialogOpen]);

  function handleResume() {
    const comment = clarificationQuestions.length > 0
      ? clarificationQuestions
        .map((question, index) => {
          const answer = (questionAnswers[index] ?? "").trim();
          return `Вопрос: ${question}\nОтвет: ${answer}`;
        })
        .join("\n\n")
      : resumeComment.trim();
    onAction("resume", comment);
    setResumeDialogOpen(false);
    setResumeComment("");
    setQuestionAnswers([]);
  }

  const canSubmitClarification = clarificationQuestions.length > 0
    ? questionAnswers.length === clarificationQuestions.length
      && questionAnswers.every((answer) => answer.trim().length > 0)
    : resumeComment.trim().length > 0;

  return (
    <div className="flex items-start justify-between gap-4 mb-6">
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-3 mb-2">
          <StatusBadge status={run.status} size="md" />
          {run.config?.autonomy_mode && (
            <AutonomyBadge mode={run.config.autonomy_mode as string} />
          )}
        </div>
        <h2 className="text-xl font-semibold leading-tight mb-3 break-words">
          {run.display_title || run.user_task}
        </h2>
        <div className="flex items-center gap-4 text-sm text-muted-foreground flex-wrap">
          <span>
            {t("runDetail.created")} <RelativeTime date={run.created_at} />
          </span>
          {run.updated_at !== run.created_at && (
            <span>
              {t("runDetail.updated")} <RelativeTime date={run.updated_at} />
            </span>
          )}
        </div>
        {run.blocked_reason && (
          <p className="mt-3 max-w-3xl rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
            {run.blocked_reason}
          </p>
        )}
      </div>

      {/* Action buttons */}
      {hasVisibleActions && (
        <div className="flex items-center gap-2 flex-shrink-0">
          {actions.includes("pause") && (
            <button
              onClick={() => onAction("pause")}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium",
                "hover:bg-muted transition-colors"
              )}
            >
              <PauseCircle className="h-4 w-4" />
              {t("runDetail.pause")}
            </button>
          )}
          {actions.includes("resume") && (
            <>
              <button
                onClick={() => setResumeDialogOpen(true)}
                className={cn(
                  "inline-flex items-center gap-2 rounded-lg bg-primary text-primary-foreground px-3 py-2 text-sm font-medium",
                  "hover:bg-primary/90 transition-colors"
                )}
              >
                <PlayCircle className="h-4 w-4" />
                {resumeLabel}
              </button>
              <Dialog.Root open={resumeDialogOpen} onOpenChange={setResumeDialogOpen}>
                <Dialog.Portal>
                  <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50" />
                  <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-full max-w-lg -translate-x-1/2 -translate-y-1/2 rounded-xl border border-border bg-card p-6 shadow-lg">
                    <Dialog.Title className="text-lg font-semibold">{resumeLabel}</Dialog.Title>
                    <Dialog.Description className="mt-2 text-sm text-muted-foreground">
                      {clarificationQuestions.length > 0
                        ? t("runDetail.answerQuestionsHelp")
                        : t("runDetail.resumeCommentHelp")}
                    </Dialog.Description>
                    {clarificationDiagnostics.length > 0 && (
                      <div className="mt-4 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3">
                        <p className="text-sm font-medium text-amber-100">
                          {t("runDetail.blockedDiagnosticsTitle")}
                        </p>
                        <ul className="mt-2 space-y-1 text-sm text-amber-200">
                          {clarificationDiagnostics.map((item, index) => (
                            <li key={`${item}-${index}`}>{item}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {clarificationQuestions.length > 0 ? (
                      <div className="mt-4 space-y-4">
                        {clarificationQuestions.map((question, index) => (
                          <div key={`${question}-${index}`} className="space-y-2">
                            <label className="block text-sm font-medium text-foreground">
                              {question}
                            </label>
                            <textarea
                              value={questionAnswers[index] ?? ""}
                              onChange={(event) =>
                                setQuestionAnswers((current) => {
                                  const next = clarificationQuestions.map((_, answerIndex) => current[answerIndex] ?? "");
                                  next[index] = event.target.value;
                                  return next;
                                })
                              }
                              placeholder={t("runDetail.answerPlaceholder")}
                              className="min-h-24 w-full resize-y rounded-lg border border-border bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
                            />
                          </div>
                        ))}
                      </div>
                    ) : (
                      <textarea
                        value={resumeComment}
                        onChange={(event) => setResumeComment(event.target.value)}
                        placeholder={t("runDetail.resumeCommentPlaceholder")}
                        className="mt-4 min-h-32 w-full resize-y rounded-lg border border-border bg-background px-3 py-2 text-sm outline-none transition-colors focus:border-primary focus:ring-2 focus:ring-primary/20"
                      />
                    )}
                    <div className="mt-6 flex items-center justify-end gap-3">
                      <Dialog.Close asChild>
                        <button className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors">
                          {t("shared.cancel")}
                        </button>
                      </Dialog.Close>
                      <button
                        type="button"
                        onClick={handleResume}
                        disabled={!canSubmitClarification}
                        className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors disabled:pointer-events-none disabled:opacity-50"
                      >
                        {resumeLabel}
                      </button>
                    </div>
                  </Dialog.Content>
                </Dialog.Portal>
              </Dialog.Root>
            </>
          )}
          {actions.includes("cancel") && (
            <>
              <button
                onClick={() => setCancelDialogOpen(true)}
                className={cn(
                  "inline-flex items-center gap-2 rounded-lg bg-destructive text-destructive-foreground px-3 py-2 text-sm font-medium",
                  "hover:bg-destructive/90 transition-colors"
                )}
              >
                <XCircle className="h-4 w-4" />
                {t("runDetail.cancel")}
              </button>
              <ConfirmDialog
                open={cancelDialogOpen}
                onOpenChange={setCancelDialogOpen}
                title={t("runDetail.cancelRunTitle")}
                description={t("runDetail.cancelRunDescription")}
                onConfirm={() => onAction("cancel")}
                variant="destructive"
              />
            </>
          )}
          {actions.includes("retry_step") && failedStepId && (
            <button
              onClick={() => onAction("retry_step", undefined, failedStepId)}
              className={cn(
                "inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium",
                "hover:bg-muted transition-colors"
              )}
            >
              <RotateCcw className="h-4 w-4" />
              {t("runDetail.retryStep")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
