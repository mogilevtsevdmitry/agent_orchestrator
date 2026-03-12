import { useEffect, useMemo, useRef, useState } from "react";
import { FolderOpen, Github, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { api, type AgentResponse, type CreateRunRequest } from "@/lib/api-client";
import { DirectoryPickerInput } from "@/components/shared/directory-picker-dialog";
import { TaskMarkdownEditor } from "@/components/runs/task-markdown-editor";
import { cn } from "@/lib/utils";
import { useGitHubConnections, useGitHubRepositories } from "@/hooks/use-github";
import { useWorkspaces } from "@/hooks/use-workspaces";

interface QuickRunFormProps {
  agents: AgentResponse[];
  isPending: boolean;
  submitLabel: string;
  submittingLabel: string;
  cancelLabel: string;
  onCancel: () => void;
  onSubmit: (payload: CreateRunRequest) => Promise<void>;
  t: (key: string, params?: Record<string, string | number>) => string;
  variant?: "compact" | "workspace";
}

type SourceMode = "none" | "local" | "github";
type DraftState = "idle" | "saving" | "saved";

type QuickRunDraft = {
  task: string;
  agent: string;
  workspace: string;
  sourceMode: SourceMode;
  localPath: string;
  connection: string;
  repository: string;
  branchName: string;
};

const QUICK_RUN_DRAFT_KEY = "agent-orchestrator:quick-run-draft:v2";

export function QuickRunForm({
  agents,
  isPending,
  submitLabel,
  submittingLabel,
  cancelLabel,
  onCancel,
  onSubmit,
  t,
  variant = "compact",
}: QuickRunFormProps) {
  const workspacesQuery = useWorkspaces();
  const githubConnectionsQuery = useGitHubConnections();
  const draftHydratedRef = useRef(false);

  const [task, setTask] = useState("");
  const [selectedAgent, setSelectedAgent] = useState("");
  const [selectedWorkspace, setSelectedWorkspace] = useState("");
  const [sourceMode, setSourceMode] = useState<SourceMode>("none");
  const [localPath, setLocalPath] = useState("");
  const [selectedConnection, setSelectedConnection] = useState("");
  const [selectedRepository, setSelectedRepository] = useState("");
  const [branchName, setBranchName] = useState("");
  const [inputFiles, setInputFiles] = useState<File[]>([]);
  const [draftState, setDraftState] = useState<DraftState>("idle");
  const [isImprovingTask, setIsImprovingTask] = useState(false);

  const reposQuery = useGitHubRepositories(
    selectedConnection,
    sourceMode === "github" && !!selectedConnection,
  );

  useEffect(() => {
    if (typeof window === "undefined" || draftHydratedRef.current) {
      return;
    }
    draftHydratedRef.current = true;
    const raw = window.localStorage.getItem(QUICK_RUN_DRAFT_KEY);
    if (!raw) {
      return;
    }
    try {
      const draft = JSON.parse(raw) as Partial<QuickRunDraft>;
      setTask(draft.task ?? "");
      setSelectedAgent(draft.agent ?? "");
      setSelectedWorkspace(draft.workspace ?? "");
      setSourceMode(draft.sourceMode ?? "none");
      setLocalPath(draft.localPath ?? "");
      setSelectedConnection(draft.connection ?? "");
      setSelectedRepository(draft.repository ?? "");
      setBranchName(draft.branchName ?? "");
      setDraftState("saved");
    } catch {
      window.localStorage.removeItem(QUICK_RUN_DRAFT_KEY);
    }
  }, []);

  useEffect(() => {
    if (!selectedWorkspace && workspacesQuery.data?.length === 1) {
      setSelectedWorkspace(workspacesQuery.data[0].id);
    }
  }, [selectedWorkspace, workspacesQuery.data]);

  useEffect(() => {
    if (!selectedConnection && githubConnectionsQuery.data?.length === 1) {
      setSelectedConnection(githubConnectionsQuery.data[0].id);
    }
  }, [selectedConnection, githubConnectionsQuery.data]);

  useEffect(() => {
    setSelectedRepository("");
  }, [selectedConnection]);

  useEffect(() => {
    if (typeof window === "undefined" || !draftHydratedRef.current) {
      return;
    }
    setDraftState("saving");
    const timeoutId = window.setTimeout(() => {
      const draft: QuickRunDraft = {
        task,
        agent: selectedAgent,
        workspace: selectedWorkspace,
        sourceMode,
        localPath,
        connection: selectedConnection,
        repository: selectedRepository,
        branchName,
      };
      window.localStorage.setItem(QUICK_RUN_DRAFT_KEY, JSON.stringify(draft));
      setDraftState("saved");
    }, 800);
    return () => window.clearTimeout(timeoutId);
  }, [task, selectedAgent, selectedWorkspace, sourceMode, localPath, selectedConnection, selectedRepository, branchName]);

  const validationErrors = useMemo(() => {
    const errors: string[] = [];
    if (!task.trim() && inputFiles.length === 0) {
      errors.push(t("createRun.taskRequired"));
    }
    if (sourceMode !== "none" && !selectedWorkspace) {
      errors.push(t("createRun.workspaceRequiredForProject"));
    }
    if (sourceMode === "local" && !localPath.trim()) {
      errors.push(t("createRun.localPathRequired"));
    }
    if (sourceMode === "github" && !selectedConnection) {
      errors.push(t("createRun.githubConnectionRequired"));
    }
    if (sourceMode === "github" && selectedConnection && !selectedRepository) {
      errors.push(t("createRun.githubRepoRequired"));
    }
    return errors;
  }, [
    inputFiles.length,
    localPath,
    selectedConnection,
    selectedRepository,
    selectedWorkspace,
    sourceMode,
    t,
    task,
  ]);

  const canSubmit = validationErrors.length === 0;

  const draftStateLabel = useMemo(() => {
    if (draftState === "saving") {
      return t("createRun.draftSaving");
    }
    if (draftState === "saved") {
      return t("createRun.draftSaved");
    }
    return t("createRun.draftIdle");
  }, [draftState, t]);

  const hasWorkspaces = (workspacesQuery.data?.length ?? 0) > 0;

  function clearDraft() {
    if (typeof window !== "undefined") {
      window.localStorage.removeItem(QUICK_RUN_DRAFT_KEY);
    }
    setTask("");
    setSelectedAgent("");
    setSelectedWorkspace("");
    setSourceMode("none");
    setLocalPath("");
    setSelectedConnection("");
    setSelectedRepository("");
    setBranchName("");
    setInputFiles([]);
    setDraftState("idle");
  }

  async function handleImproveTask() {
    if (!task.trim()) {
      toast.error(t("createRun.taskRequired"));
      return;
    }
    setIsImprovingTask(true);
    try {
      const response = await api.improveRunTask({
        task,
        agent: selectedAgent || undefined,
        input_file_names: inputFiles.map((file) => {
          const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath?.trim();
          return relativePath || file.name;
        }),
      });
      setTask(response.improved_task);
      toast.success(t("createRun.taskImproved"));
    } catch {
      toast.error(t("createRun.taskImproveFailed"));
    } finally {
      setIsImprovingTask(false);
    }
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    const payload: CreateRunRequest = {
      user_task: task.trim(),
      agent: selectedAgent || undefined,
      execution_mode: selectedAgent ? "direct" : "auto",
      workspace_id: selectedWorkspace || undefined,
      input_files:
        inputFiles.length > 0
          ? await Promise.all(
              inputFiles.map(async (file) => ({
                name: file.name,
                relative_path:
                  (file as File & { webkitRelativePath?: string }).webkitRelativePath?.trim() || undefined,
                content: await file.text(),
                mime_type: file.type || "text/plain",
              })),
            )
          : undefined,
      project_source:
        sourceMode === "local"
          ? {
              type: "local_path",
              local_path: localPath.trim(),
            }
          : sourceMode === "github"
            ? {
                type: "github_repo",
                connection_id: selectedConnection,
                repository_full_name: selectedRepository,
                branch_name: branchName.trim() || undefined,
              }
            : undefined,
    };
    await onSubmit(payload);
    clearDraft();
  }

  return (
    <form
      onSubmit={handleSubmit}
      className={cn(
        "space-y-5",
        variant === "workspace" && "h-full min-h-0 grid gap-6 lg:grid-cols-[minmax(0,1.55fr)_380px] lg:space-y-0",
      )}
    >
      <div className="min-h-0 space-y-5">
        <TaskMarkdownEditor
          value={task}
          onChange={setTask}
          label={t("createRun.taskLabel")}
          placeholder={t("createRun.taskPlaceholder")}
          helperText={t("createRun.taskOrFileHelp")}
          workspace={variant === "workspace"}
          inputFiles={inputFiles}
          onInputFilesChange={setInputFiles}
          inputFilesLabel={t("createRun.inputFilesLabel")}
          inputFilesHelp={t("createRun.inputFilesHelp")}
          emptyPreviewLabel={t("createRun.previewPlaceholder")}
          draftStatusLabel={draftStateLabel}
          headerActions={(
            <button
              type="button"
              onClick={handleImproveTask}
              disabled={isImprovingTask}
              className="inline-flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:pointer-events-none disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              <span>{isImprovingTask ? t("createRun.improvingTask") : t("createRun.improveTask")}</span>
            </button>
          )}
        />
      </div>

      <div className={cn("space-y-5", variant === "workspace" && "flex min-h-0 flex-col") }>
        <div className="rounded-xl border border-border bg-card p-5 space-y-5">
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-1">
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
                {agents.map((agent) => (
                  <option key={agent.name} value={agent.name}>
                    {agent.name} (v{agent.version})
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-muted-foreground">
                {selectedAgent ? t("createRun.agentDirectHelp") : t("createRun.agentHelp")}
              </p>
            </div>

            <div>
              <label htmlFor="workspace" className="block text-sm font-medium mb-1.5">
                {t("createRun.workspaceLabel")}
              </label>
              <select
                id="workspace"
                value={selectedWorkspace}
                onChange={(e) => setSelectedWorkspace(e.target.value)}
                className={cn(
                  "w-full rounded-lg border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent",
                  sourceMode !== "none" && !selectedWorkspace ? "border-red-500/60" : "border-border",
                )}
              >
                <option value="">{t("createRun.workspaceOptional")}</option>
                {workspacesQuery.data?.map((workspace) => (
                  <option key={workspace.id} value={workspace.id}>
                    {workspace.name}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-muted-foreground">{t("createRun.workspaceHelp")}</p>
              {!hasWorkspaces && (
                <div className="mt-2 rounded-lg border border-border bg-background/60 px-3 py-2">
                  <p className="text-xs text-muted-foreground">{t("createRun.workspaceEmptyHelp")}</p>
                  <Link
                    to="/settings"
                    className="mt-2 inline-flex items-center rounded-md border border-border px-2.5 py-1.5 text-xs text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
                  >
                    {t("createRun.workspaceCreateAction")}
                  </Link>
                </div>
              )}
              {sourceMode !== "none" && !selectedWorkspace && (
                <p className="mt-1 text-xs text-red-400">{t("createRun.workspaceRequiredForProject")}</p>
              )}
            </div>
          </div>
        </div>

        <div className="space-y-3 rounded-xl border border-border bg-background/40 p-4">
          <div>
            <p className="text-sm font-medium mb-2">{t("createRun.projectSourceLabel")}</p>
            <div className="inline-flex rounded-lg border border-border bg-background p-1">
              {[
                { key: "none" as const, label: t("createRun.projectSourceNone"), icon: FolderOpen },
                { key: "local" as const, label: t("createRun.projectSourceLocal"), icon: FolderOpen },
                { key: "github" as const, label: t("createRun.projectSourceGitHub"), icon: Github },
              ].map((option) => {
                const Icon = option.icon;
                return (
                  <button
                    key={option.key}
                    type="button"
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm transition-colors",
                      sourceMode === option.key
                        ? "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:text-foreground",
                    )}
                    onClick={() => setSourceMode(option.key)}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {option.label}
                  </button>
                );
              })}
            </div>
            <p className="mt-2 text-xs text-muted-foreground">{t("createRun.projectSourceHelp")}</p>
          </div>

          {sourceMode === "local" && (
            <div>
              <label className="block text-sm font-medium mb-1.5">{t("createRun.localPathLabel")}</label>
              <DirectoryPickerInput
                value={localPath}
                onChange={setLocalPath}
                placeholder={t("createRun.localPathPlaceholder")}
                allowManualInput={false}
                readOnly
                dialogTitle={t("createRun.localPathLabel")}
              />
              {!localPath.trim() && (
                <p className="mt-1 text-xs text-red-400">{t("createRun.localPathRequired")}</p>
              )}
            </div>
          )}

          {sourceMode === "github" && (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-1">
              <div>
                <label htmlFor="github-connection" className="block text-sm font-medium mb-1.5">
                  {t("createRun.githubConnectionLabel")}
                </label>
                <select
                  id="github-connection"
                  value={selectedConnection}
                  onChange={(e) => setSelectedConnection(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
                >
                  <option value="">{t("createRun.githubConnectionPlaceholder")}</option>
                  {githubConnectionsQuery.data?.map((connection) => (
                    <option key={connection.id} value={connection.id}>
                      {connection.name || connection.login}
                    </option>
                  ))}
                </select>
                {!selectedConnection && (
                  <p className="mt-1 text-xs text-red-400">{t("createRun.githubConnectionRequired")}</p>
                )}
              </div>

              <div>
                <label htmlFor="github-repo" className="block text-sm font-medium mb-1.5">
                  {t("createRun.githubRepoLabel")}
                </label>
                <select
                  id="github-repo"
                  value={selectedRepository}
                  onChange={(e) => setSelectedRepository(e.target.value)}
                  disabled={!selectedConnection}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent disabled:opacity-50"
                >
                  <option value="">{t("createRun.githubRepoPlaceholder")}</option>
                  {reposQuery.data?.map((repo) => (
                    <option key={repo.full_name} value={repo.full_name}>
                      {repo.full_name}
                    </option>
                  ))}
                </select>
                {selectedConnection && !selectedRepository && (
                  <p className="mt-1 text-xs text-red-400">{t("createRun.githubRepoRequired")}</p>
                )}
              </div>

              <div className="md:col-span-2 lg:col-span-1">
                <label htmlFor="branch-name" className="block text-sm font-medium mb-1.5">
                  {t("createRun.branchNameLabel")}
                </label>
                <input
                  id="branch-name"
                  value={branchName}
                  onChange={(e) => setBranchName(e.target.value)}
                  placeholder={t("createRun.branchNamePlaceholder")}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
                />
              </div>
            </div>
          )}
        </div>

        <div className="rounded-xl border border-border bg-card p-5 space-y-4">
          <div>
            <p className="text-sm font-medium">{t("createRun.readinessLabel")}</p>
            <p className="mt-1 text-xs text-muted-foreground">{t("createRun.readinessHelp")}</p>
          </div>
          {validationErrors.length > 0 ? (
            <ul className="space-y-2 text-sm text-red-300">
              {validationErrors.map((error) => (
                <li key={error} className="rounded-lg border border-red-500/20 bg-red-500/10 px-3 py-2">
                  {error}
                </li>
              ))}
            </ul>
          ) : (
            <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-300">
              {t("createRun.readyToCreate")}
            </div>
          )}

          <div className="flex justify-end gap-3 pt-2">
            <button
              type="button"
              onClick={onCancel}
              className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
            >
              {cancelLabel}
            </button>
            <button
              type="submit"
              disabled={isPending || !canSubmit}
              className={cn(
                "rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors",
                "hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50",
              )}
            >
              {isPending ? submittingLabel : submitLabel}
            </button>
          </div>
        </div>
      </div>
    </form>
  );
}
