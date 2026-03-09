import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import * as Dialog from "@radix-ui/react-dialog";
import { Database, FolderOpen, Plus, Play, Pencil, X, Power, PowerOff } from "lucide-react";
import { DirectoryPickerInput } from "@/components/shared/directory-picker-dialog";
import {
  useKnowledgeSources,
  useCreateKnowledgeSource,
  useUpdateKnowledgeSource,
  useEnableKnowledgeSource,
  useDisableKnowledgeSource,
  useTriggerIndexing,
} from "@/hooks/use-knowledge";
import type {
  KnowledgeSourceResponse,
  CreateKnowledgeSourceRequest,
  UpdateKnowledgeSourceRequest,
} from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { cn } from "@/lib/utils";

const SOURCE_TYPES = [
  "local_directory",
  "local_file",
  "git_repo",
  "web_source",
  "database_export",
  "artifact_source",
] as const;

const SYNC_MODES = ["manual", "on_scan", "scheduled"] as const;

const TYPE_LABELS: Record<string, string> = {
  local_directory: "Local Dir",
  local_file: "Local File",
  git_repo: "Git Repo",
  web_source: "Web Source",
  database_export: "DB Export",
  artifact_source: "Artifact",
};

const STATUS_STYLES: Record<string, string> = {
  active: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200",
  indexing: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  error: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  empty: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
  pending: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200",
};

interface SourceFormState {
  name: string;
  type: string;
  root_path: string;
  source_uri: string;
  description: string;
  sync_mode: string;
}

const DEFAULT_FORM: SourceFormState = {
  name: "",
  type: "local_directory",
  root_path: "",
  source_uri: "",
  description: "",
  sync_mode: "manual",
};

interface SourceFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  source?: KnowledgeSourceResponse | null;
}

function SourceFormDialog({ open, onOpenChange, source }: SourceFormDialogProps) {
  const { t } = useTranslation();
  const createMutation = useCreateKnowledgeSource();
  const updateMutation = useUpdateKnowledgeSource();
  const isEdit = !!source;

  const [form, setForm] = useState<SourceFormState>(DEFAULT_FORM);

  useEffect(() => {
    if (source) {
      setForm({
        name: source.name,
        type: source.type,
        root_path: source.root_path ?? "",
        source_uri: source.source_uri ?? "",
        description: source.description ?? "",
        sync_mode: source.sync_mode ?? "manual",
      });
    } else {
      setForm(DEFAULT_FORM);
    }
  }, [source, open]);

  const set = (key: keyof SourceFormState) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>
  ) => setForm((prev) => ({ ...prev, [key]: e.target.value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isEdit && source) {
      const data: UpdateKnowledgeSourceRequest = {
        name: form.name,
        description: form.description,
        root_path: form.root_path || undefined,
        source_uri: form.source_uri || undefined,
        sync_mode: form.sync_mode,
      };
      await updateMutation.mutateAsync({ id: source.id, data });
    } else {
      const data: CreateKnowledgeSourceRequest = {
        name: form.name,
        type: form.type,
        root_path: form.root_path || undefined,
        source_uri: form.source_uri || undefined,
        description: form.description || undefined,
        sync_mode: form.sync_mode,
      };
      await createMutation.mutateAsync(data);
    }
    onOpenChange(false);
  };

  const isPending = createMutation.isPending || updateMutation.isPending;

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
          <Dialog.Title className="text-lg font-semibold mb-4">
            {isEdit ? t("knowledge.editSource") : t("knowledge.createSource")}
          </Dialog.Title>
          <Dialog.Close className="absolute right-4 top-4 rounded-sm opacity-70 hover:opacity-100 transition-opacity">
            <X className="h-4 w-4" />
          </Dialog.Close>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.nameLabel")}</label>
              <input
                type="text"
                value={form.name}
                onChange={set("name")}
                required
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                placeholder={t("knowledge.namePlaceholder")}
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.typeLabel")}</label>
              <select
                value={form.type}
                onChange={set("type")}
                disabled={isEdit}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-60"
              >
                {SOURCE_TYPES.map((st) => (
                  <option key={st} value={st}>
                    {TYPE_LABELS[st] ?? st}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.rootPathLabel")}</label>
              {form.type === "local_directory" || form.type === "local_file" ? (
                <DirectoryPickerInput
                  value={form.root_path}
                  onChange={(val) => setForm((prev) => ({ ...prev, root_path: val }))}
                  placeholder="/data/knowledge"
                />
              ) : (
                <input
                  type="text"
                  value={form.root_path}
                  onChange={set("root_path")}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder="/data/knowledge"
                />
              )}
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.sourceUriLabel")}</label>
              <input
                type="text"
                value={form.source_uri}
                onChange={set("source_uri")}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                placeholder="https://example.com or git@github.com:org/repo.git"
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.descriptionLabel")}</label>
              <textarea
                value={form.description}
                onChange={set("description")}
                rows={2}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary resize-none"
                placeholder={t("knowledge.descriptionPlaceholder")}
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.syncModeLabel")}</label>
              <select
                value={form.sync_mode}
                onChange={set("sync_mode")}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {SYNC_MODES.map((sm) => (
                  <option key={sm} value={sm}>
                    {sm === "manual" ? "Manual" : sm === "on_scan" ? "On Scan" : "Scheduled"}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => onOpenChange(false)}
                className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
              >
                {t("common.cancel")}
              </button>
              <button
                type="submit"
                disabled={isPending || !form.name.trim()}
                className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
              >
                {isPending ? t("common.saving") : isEdit ? t("common.save") : t("common.create")}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

interface SourceCardProps {
  source: KnowledgeSourceResponse;
  onEdit: (s: KnowledgeSourceResponse) => void;
  onToggle: (s: KnowledgeSourceResponse) => void;
  onIndex: (s: KnowledgeSourceResponse) => void;
  onClick: (s: KnowledgeSourceResponse) => void;
}

function SourceCard({ source, onEdit, onToggle, onIndex, onClick }: SourceCardProps) {
  const { t } = useTranslation();
  const statusStyle = STATUS_STYLES[source.status] ?? STATUS_STYLES.empty;

  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-card p-5 transition-colors cursor-pointer hover:border-primary/40",
        !source.is_enabled && "opacity-60"
      )}
      onClick={() => onClick(source)}
    >
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          {source.type === "local_directory" || source.type === "local_file" ? (
            <FolderOpen className="h-4 w-4 text-muted-foreground flex-shrink-0" />
          ) : (
            <Database className="h-4 w-4 text-muted-foreground flex-shrink-0" />
          )}
          <h3 className="text-sm font-semibold truncate max-w-[160px]">{source.name}</h3>
        </div>
        <div className="flex items-center gap-1.5 flex-shrink-0">
          <span className="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200">
            {TYPE_LABELS[source.type] ?? source.type}
          </span>
          <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", statusStyle)}>
            {source.status}
          </span>
        </div>
      </div>

      {source.description && (
        <p className="text-xs text-muted-foreground mb-2 line-clamp-2">{source.description}</p>
      )}

      {(source.root_path || source.source_uri) && (
        <p className="text-xs font-mono text-muted-foreground mb-3 truncate">
          {source.root_path || source.source_uri}
        </p>
      )}

      <div className="flex items-center gap-1 text-xs text-muted-foreground mb-3">
        <span
          className={cn(
            "h-1.5 w-1.5 rounded-full flex-shrink-0",
            source.is_enabled ? "bg-emerald-500" : "bg-zinc-400"
          )}
        />
        <span>{source.is_enabled ? t("knowledge.enabled") : t("knowledge.disabled")}</span>
        <span className="text-border mx-1">·</span>
        <span>{source.sync_mode}</span>
      </div>

      <div
        className="flex items-center gap-1.5 border-t border-border pt-3"
        onClick={(e) => e.stopPropagation()}
      >
        <button
          onClick={() => onEdit(source)}
          className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
        >
          <Pencil className="h-3 w-3" />
          {t("common.edit")}
        </button>
        <button
          onClick={() => onIndex(source)}
          className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
        >
          <Play className="h-3 w-3" />
          {t("knowledge.index")}
        </button>
        <button
          onClick={() => onToggle(source)}
          className={cn(
            "flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium ml-auto transition-colors",
            source.is_enabled
              ? "text-red-500 hover:bg-red-500/10"
              : "text-emerald-500 hover:bg-emerald-500/10"
          )}
        >
          {source.is_enabled ? (
            <>
              <PowerOff className="h-3 w-3" />
              {t("knowledge.disable")}
            </>
          ) : (
            <>
              <Power className="h-3 w-3" />
              {t("knowledge.enable")}
            </>
          )}
        </button>
      </div>
    </div>
  );
}

export function KnowledgeSourcesPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const sourcesQuery = useKnowledgeSources();
  const enableMutation = useEnableKnowledgeSource();
  const disableMutation = useDisableKnowledgeSource();
  const triggerMutation = useTriggerIndexing();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingSource, setEditingSource] = useState<KnowledgeSourceResponse | null>(null);
  const [feedback, setFeedback] = useState<{ ok: boolean; message: string } | null>(null);

  const sources = sourcesQuery.data ?? [];

  const handleCreate = () => {
    setEditingSource(null);
    setDialogOpen(true);
  };

  const handleEdit = (s: KnowledgeSourceResponse) => {
    setEditingSource(s);
    setDialogOpen(true);
  };

  const handleToggle = async (s: KnowledgeSourceResponse) => {
    try {
      if (s.is_enabled) {
        await disableMutation.mutateAsync(s.id);
      } else {
        await enableMutation.mutateAsync(s.id);
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      setFeedback({ ok: false, message });
    }
  };

  const handleIndex = async (s: KnowledgeSourceResponse) => {
    try {
      await triggerMutation.mutateAsync({ sourceId: s.id, jobType: "full" });
      setFeedback({ ok: true, message: t("knowledge.indexTriggered") });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      setFeedback({ ok: false, message });
    }
  };

  const handleCardClick = (s: KnowledgeSourceResponse) => {
    navigate(`/knowledge/sources/${s.id}`);
  };

  return (
    <div>
      <PageHeader
        title={t("knowledge.sourcesTitle")}
        description={t("knowledge.sourcesDescription")}
      >
        <button
          onClick={handleCreate}
          className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
        >
          <Plus className="h-4 w-4" />
          {t("knowledge.addSource")}
        </button>
      </PageHeader>

      {feedback && (
        <div
          className={cn(
            "mb-4 rounded-lg border p-3 text-sm flex items-center justify-between",
            feedback.ok
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
              : "border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-400"
          )}
        >
          <span>{feedback.message}</span>
          <button onClick={() => setFeedback(null)} className="ml-2 underline text-xs">
            {t("common.dismiss")}
          </button>
        </div>
      )}

      {sourcesQuery.isLoading ? (
        <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
      ) : sources.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-8 text-center">
          <Database className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">{t("knowledge.noSources")}</p>
          <button
            onClick={handleCreate}
            className="mt-3 text-sm text-primary hover:underline font-medium"
          >
            {t("knowledge.addFirst")}
          </button>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {sources.map((s) => (
            <SourceCard
              key={s.id}
              source={s}
              onEdit={handleEdit}
              onToggle={handleToggle}
              onIndex={handleIndex}
              onClick={handleCardClick}
            />
          ))}
        </div>
      )}

      <SourceFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        source={editingSource}
      />
    </div>
  );
}
