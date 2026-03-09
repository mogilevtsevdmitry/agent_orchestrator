import { useState, useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Plus, Pencil, Search, X, RefreshCw, BookOpen } from "lucide-react";
import {
  useRetrievalProfiles,
  useCreateRetrievalProfile,
  useUpdateRetrievalProfile,
  useRetrievalLogs,
} from "@/hooks/use-knowledge";
import type {
  RetrievalProfileResponse,
  CreateRetrievalProfileRequest,
  UpdateRetrievalProfileRequest,
} from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { cn } from "@/lib/utils";

const SEARCH_MODES = ["semantic", "keyword", "hybrid"] as const;
const DIVERSITY_MODES = ["none", "mmr", "cluster"] as const;
const CHUNK_PRIORITY_STRATEGIES = ["score", "recency", "section"] as const;
const SCOPE_MODES = ["all", "allowlist"] as const;

interface ProfileFormState {
  name: string;
  description: string;
  search_mode: string;
  top_k: number;
  max_context_tokens: number;
  source_scope_mode: string;
  reranking_enabled: boolean;
  diversity_mode: string;
  chunk_priority_strategy: string;
}

const DEFAULT_PROFILE_FORM: ProfileFormState = {
  name: "",
  description: "",
  search_mode: "semantic",
  top_k: 10,
  max_context_tokens: 4000,
  source_scope_mode: "all",
  reranking_enabled: false,
  diversity_mode: "none",
  chunk_priority_strategy: "score",
};

interface ProfileFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profile?: RetrievalProfileResponse | null;
}

function ProfileFormDialog({ open, onOpenChange, profile }: ProfileFormDialogProps) {
  const { t } = useTranslation();
  const createMutation = useCreateRetrievalProfile();
  const updateMutation = useUpdateRetrievalProfile();
  const isEdit = !!profile;

  const [form, setForm] = useState<ProfileFormState>(DEFAULT_PROFILE_FORM);

  useEffect(() => {
    if (profile) {
      setForm({
        name: profile.name,
        description: profile.description ?? "",
        search_mode: profile.search_mode,
        top_k: profile.top_k,
        max_context_tokens: profile.max_context_tokens,
        source_scope_mode: profile.source_scope_mode,
        reranking_enabled: profile.reranking_enabled,
        diversity_mode: profile.diversity_mode,
        chunk_priority_strategy: profile.chunk_priority_strategy,
      });
    } else {
      setForm(DEFAULT_PROFILE_FORM);
    }
  }, [profile, open]);

  const setStr = (key: keyof ProfileFormState) => (
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>
  ) => setForm((prev) => ({ ...prev, [key]: e.target.value }));

  const setNum = (key: keyof ProfileFormState) => (
    e: React.ChangeEvent<HTMLInputElement>
  ) => setForm((prev) => ({ ...prev, [key]: Number(e.target.value) }));

  const setBool = (key: keyof ProfileFormState) => (
    e: React.ChangeEvent<HTMLInputElement>
  ) => setForm((prev) => ({ ...prev, [key]: e.target.checked }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isEdit && profile) {
      const data: UpdateRetrievalProfileRequest = {
        name: form.name,
        description: form.description || undefined,
        search_mode: form.search_mode,
        top_k: form.top_k,
        max_context_tokens: form.max_context_tokens,
        source_scope_mode: form.source_scope_mode,
        reranking_enabled: form.reranking_enabled,
        diversity_mode: form.diversity_mode,
        chunk_priority_strategy: form.chunk_priority_strategy,
      };
      await updateMutation.mutateAsync({ id: profile.id, data });
    } else {
      const data: CreateRetrievalProfileRequest = {
        name: form.name,
        description: form.description || undefined,
        search_mode: form.search_mode,
        top_k: form.top_k,
        max_context_tokens: form.max_context_tokens,
        source_scope_mode: form.source_scope_mode,
        reranking_enabled: form.reranking_enabled,
        diversity_mode: form.diversity_mode,
        chunk_priority_strategy: form.chunk_priority_strategy,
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
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 max-h-[90vh] overflow-y-auto">
          <Dialog.Title className="text-lg font-semibold mb-4">
            {isEdit ? t("knowledge.editProfile") : t("knowledge.createProfile")}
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
                onChange={setStr("name")}
                required
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                placeholder={t("knowledge.profileNamePlaceholder")}
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.descriptionLabel")}</label>
              <textarea
                value={form.description}
                onChange={setStr("description")}
                rows={2}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary resize-none"
                placeholder={t("knowledge.descriptionPlaceholder")}
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.searchMode")}</label>
              <select
                value={form.search_mode}
                onChange={setStr("search_mode")}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {SEARCH_MODES.map((sm) => (
                  <option key={sm} value={sm}>
                    {sm.charAt(0).toUpperCase() + sm.slice(1)}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-sm font-medium mb-1 block">{t("knowledge.topK")}</label>
                <input
                  type="number"
                  min={1}
                  max={100}
                  value={form.top_k}
                  onChange={setNum("top_k")}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>
              <div>
                <label className="text-sm font-medium mb-1 block">{t("knowledge.maxContextTokens")}</label>
                <input
                  type="number"
                  min={100}
                  max={128000}
                  value={form.max_context_tokens}
                  onChange={setNum("max_context_tokens")}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                />
              </div>
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.sourceScopeMode")}</label>
              <select
                value={form.source_scope_mode}
                onChange={setStr("source_scope_mode")}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {SCOPE_MODES.map((sm) => (
                  <option key={sm} value={sm}>
                    {sm === "all" ? "All Sources" : "Allowlist"}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.diversityMode")}</label>
              <select
                value={form.diversity_mode}
                onChange={setStr("diversity_mode")}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {DIVERSITY_MODES.map((dm) => (
                  <option key={dm} value={dm}>
                    {dm === "none" ? "None" : dm === "mmr" ? "MMR" : "Cluster"}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("knowledge.chunkPriority")}</label>
              <select
                value={form.chunk_priority_strategy}
                onChange={setStr("chunk_priority_strategy")}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              >
                {CHUNK_PRIORITY_STRATEGIES.map((cps) => (
                  <option key={cps} value={cps}>
                    {cps.charAt(0).toUpperCase() + cps.slice(1)}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <input
                type="checkbox"
                id="reranking"
                checked={form.reranking_enabled}
                onChange={setBool("reranking_enabled")}
                className="h-4 w-4 rounded border-border"
              />
              <label htmlFor="reranking" className="text-sm font-medium cursor-pointer">
                {t("knowledge.rerankingEnabled")}
              </label>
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

function ProfileCard({
  profile,
  onEdit,
}: {
  profile: RetrievalProfileResponse;
  onEdit: (p: RetrievalProfileResponse) => void;
}) {
  const { t } = useTranslation();

  const searchModeBadgeStyle: Record<string, string> = {
    semantic: "bg-purple-100 text-purple-800 dark:bg-purple-900 dark:text-purple-200",
    keyword: "bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-200",
    hybrid: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  };

  const modeStyle = searchModeBadgeStyle[profile.search_mode] ?? "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300";

  return (
    <div className="rounded-xl border border-border bg-card p-5 transition-colors">
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          <BookOpen className="h-4 w-4 text-muted-foreground flex-shrink-0" />
          <h3 className="text-sm font-semibold">{profile.name}</h3>
        </div>
        <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", modeStyle)}>
          {profile.search_mode}
        </span>
      </div>

      {profile.description && (
        <p className="text-xs text-muted-foreground mb-3 line-clamp-2">{profile.description}</p>
      )}

      <dl className="grid grid-cols-2 gap-2 mb-4">
        <div className="rounded-lg bg-muted p-2.5">
          <dt className="text-xs text-muted-foreground mb-0.5">{t("knowledge.topK")}</dt>
          <dd className="text-sm font-semibold">{profile.top_k}</dd>
        </div>
        <div className="rounded-lg bg-muted p-2.5">
          <dt className="text-xs text-muted-foreground mb-0.5">{t("knowledge.maxContextTokens")}</dt>
          <dd className="text-sm font-semibold">{profile.max_context_tokens.toLocaleString()}</dd>
        </div>
      </dl>

      <div className="flex flex-wrap gap-1.5 mb-3 text-xs text-muted-foreground">
        {profile.reranking_enabled && (
          <span className="rounded-full bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200 px-2 py-0.5">
            {t("knowledge.reranking")}
          </span>
        )}
        <span className="rounded-full bg-muted px-2 py-0.5">{profile.diversity_mode}</span>
        <span className="rounded-full bg-muted px-2 py-0.5">{profile.chunk_priority_strategy}</span>
      </div>

      <div className="flex items-center gap-1.5 border-t border-border pt-3">
        <button
          onClick={() => onEdit(profile)}
          className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
        >
          <Pencil className="h-3 w-3" />
          {t("common.edit")}
        </button>
      </div>
    </div>
  );
}

export function KnowledgeRetrievalPage() {
  const { t } = useTranslation();
  const profilesQuery = useRetrievalProfiles();
  const logsQuery = useRetrievalLogs();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingProfile, setEditingProfile] = useState<RetrievalProfileResponse | null>(null);

  const profiles = profilesQuery.data ?? [];
  const logs = logsQuery.data ?? [];

  const handleCreate = () => {
    setEditingProfile(null);
    setDialogOpen(true);
  };

  const handleEdit = (p: RetrievalProfileResponse) => {
    setEditingProfile(p);
    setDialogOpen(true);
  };

  return (
    <div>
      <PageHeader
        title={t("knowledge.retrievalTitle")}
        description={t("knowledge.retrievalDescription")}
      />

      {/* Retrieval Profiles Section */}
      <div className="mb-8">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold">{t("knowledge.retrievalProfiles")}</h2>
          <button
            onClick={handleCreate}
            className="flex items-center gap-2 rounded-lg bg-primary px-3 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
          >
            <Plus className="h-4 w-4" />
            {t("knowledge.addProfile")}
          </button>
        </div>

        {profilesQuery.isLoading ? (
          <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
        ) : profiles.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center">
            <BookOpen className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
            <p className="text-sm text-muted-foreground">{t("knowledge.noProfiles")}</p>
            <button
              onClick={handleCreate}
              className="mt-3 text-sm text-primary hover:underline font-medium"
            >
              {t("knowledge.addFirstProfile")}
            </button>
          </div>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {profiles.map((p) => (
              <ProfileCard key={p.id} profile={p} onEdit={handleEdit} />
            ))}
          </div>
        )}
      </div>

      {/* Retrieval Logs Section */}
      <div>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold">{t("knowledge.retrievalLogs")}</h2>
          <button
            onClick={() => logsQuery.refetch()}
            className="flex items-center gap-2 rounded-lg border border-border px-3 py-1.5 text-sm font-medium hover:bg-muted transition-colors"
          >
            <RefreshCw className={cn("h-4 w-4", logsQuery.isFetching && "animate-spin")} />
            {t("knowledge.refresh")}
          </button>
        </div>

        {logsQuery.isLoading ? (
          <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
        ) : logs.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center">
            <Search className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
            <p className="text-sm text-muted-foreground">{t("knowledge.noLogs")}</p>
          </div>
        ) : (
          <div className="rounded-xl border border-border overflow-x-auto">
            <table className="w-full text-sm min-w-[640px]">
              <thead className="bg-muted/50">
                <tr>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.queryText")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.totalCandidates")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.selectedCount")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.latencyMs")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.truncated")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.createdAt")}</th>
                </tr>
              </thead>
              <tbody>
                {logs.map((log) => (
                  <tr
                    key={log.id}
                    className="border-b border-border last:border-0 hover:bg-muted/40 transition-colors"
                  >
                    <td className="py-3 px-4 text-sm max-w-[240px]">
                      <span className="truncate block text-muted-foreground italic">
                        {log.query_text.length > 60
                          ? log.query_text.slice(0, 60) + "..."
                          : log.query_text}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs font-medium text-muted-foreground">
                      {log.total_candidates}
                    </td>
                    <td className="py-3 px-4 text-xs font-medium text-muted-foreground">
                      {log.selected_count}
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      <span
                        className={cn(
                          "font-medium",
                          log.latency_ms > 1000
                            ? "text-red-600 dark:text-red-400"
                            : log.latency_ms > 500
                            ? "text-yellow-600 dark:text-yellow-400"
                            : "text-emerald-600 dark:text-emerald-400"
                        )}
                      >
                        {log.latency_ms}ms
                      </span>
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      {log.truncated ? (
                        <span className="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200">
                          {t("knowledge.yes")}
                        </span>
                      ) : (
                        <span className="text-muted-foreground">{t("knowledge.no")}</span>
                      )}
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      {log.created_at ? new Date(log.created_at).toLocaleString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <ProfileFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        profile={editingProfile}
      />
    </div>
  );
}
