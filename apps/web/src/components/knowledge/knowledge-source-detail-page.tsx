import { useParams, Link } from "react-router-dom";
import * as Tabs from "@radix-ui/react-tabs";
import { ArrowLeft, Database, FileText, Play, RefreshCw } from "lucide-react";
import {
  useKnowledgeSource,
  useSourceDocuments,
  useIngestionJobs,
  useTriggerIndexing,
} from "@/hooks/use-knowledge";
import type { KnowledgeDocumentResponse, IngestionJobResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { useState } from "react";

const TAB_KEYS = ["overview", "documents", "jobs"] as const;

const STATUS_BADGE: Record<string, string> = {
  active: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200",
  indexing: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  error: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
  empty: "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300",
  pending: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200",
  completed: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200",
  running: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  failed: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
};

const TYPE_LABELS: Record<string, string> = {
  local_directory: "Local Dir",
  local_file: "Local File",
  git_repo: "Git Repo",
  web_source: "Web Source",
  database_export: "DB Export",
  artifact_source: "Artifact",
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function StatusBadge({ status }: { status: string }) {
  const style = STATUS_BADGE[status] ?? STATUS_BADGE.empty;
  return (
    <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", style)}>
      {status}
    </span>
  );
}

function DocumentRow({ doc }: { doc: KnowledgeDocumentResponse }) {
  return (
    <tr className="border-b border-border last:border-0 hover:bg-muted/40 transition-colors">
      <td className="py-3 px-4 text-sm font-medium max-w-[260px]">
        <div className="flex items-center gap-2">
          <FileText className="h-3.5 w-3.5 text-muted-foreground flex-shrink-0" />
          <span className="truncate">{doc.name || doc.relative_path}</span>
        </div>
      </td>
      <td className="py-3 px-4 text-xs text-muted-foreground font-mono">{doc.extension || "—"}</td>
      <td className="py-3 px-4">
        <StatusBadge status={doc.status} />
      </td>
      <td className="py-3 px-4 text-xs text-muted-foreground">{formatBytes(doc.size_bytes)}</td>
      <td className="py-3 px-4 text-xs text-muted-foreground">{doc.section_count}</td>
      <td className="py-3 px-4 text-xs text-muted-foreground">
        {doc.created_at ? new Date(doc.created_at).toLocaleString() : "—"}
      </td>
    </tr>
  );
}

function JobRow({ job }: { job: IngestionJobResponse }) {
  return (
    <tr className="border-b border-border last:border-0 hover:bg-muted/40 transition-colors">
      <td className="py-3 px-4 text-xs font-mono text-muted-foreground">{job.job_type}</td>
      <td className="py-3 px-4">
        <StatusBadge status={job.status} />
      </td>
      <td className="py-3 px-4 text-xs text-muted-foreground">
        {job.documents_discovered} / {job.documents_processed} / {job.documents_failed}
      </td>
      <td className="py-3 px-4 text-xs text-muted-foreground">{job.chunks_created}</td>
      <td className="py-3 px-4 text-xs text-muted-foreground">{job.triggered_by}</td>
      <td className="py-3 px-4 text-xs text-muted-foreground">
        {job.created_at ? new Date(job.created_at).toLocaleString() : "—"}
      </td>
    </tr>
  );
}

export function KnowledgeSourceDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const sourceQuery = useKnowledgeSource(id ?? "");
  const documentsQuery = useSourceDocuments(id ?? "");
  const jobsQuery = useIngestionJobs(id);
  const triggerMutation = useTriggerIndexing();

  const [feedback, setFeedback] = useState<{ ok: boolean; message: string } | null>(null);

  if (sourceQuery.isLoading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-6 bg-muted rounded w-1/4" />
        <div className="h-8 bg-muted rounded w-1/3" />
        <div className="h-4 bg-muted rounded w-1/2" />
      </div>
    );
  }

  if (sourceQuery.isError || !sourceQuery.data) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-sm text-muted-foreground">{t("knowledge.sourceNotFound")}</p>
      </div>
    );
  }

  const source = sourceQuery.data;
  const documents = documentsQuery.data ?? [];
  const jobs = jobsQuery.data ?? [];

  const handleTriggerIndex = async () => {
    if (!id) return;
    try {
      await triggerMutation.mutateAsync({ sourceId: id, jobType: "full" });
      setFeedback({ ok: true, message: t("knowledge.indexTriggered") });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Unknown error";
      setFeedback({ ok: false, message });
    }
  };

  return (
    <div>
      {/* Back link */}
      <Link
        to="/knowledge"
        className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground mb-4 transition-colors"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("knowledge.backToSources")}
      </Link>

      {/* Header */}
      <div className="flex items-start justify-between gap-4 mb-6">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
            <Database className="h-5 w-5 text-primary" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold">{source.name}</h1>
              <span className="inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200">
                {TYPE_LABELS[source.type] ?? source.type}
              </span>
              <StatusBadge status={source.status} />
            </div>
            {source.description && (
              <p className="text-sm text-muted-foreground mt-0.5">{source.description}</p>
            )}
          </div>
        </div>

        <button
          onClick={handleTriggerIndex}
          disabled={triggerMutation.isPending}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary text-primary-foreground px-3 py-1.5 text-sm font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
        >
          <Play className="h-3.5 w-3.5" />
          {triggerMutation.isPending ? t("knowledge.indexing") : t("knowledge.triggerIndex")}
        </button>
      </div>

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

      {/* Tabs */}
      <Tabs.Root defaultValue="overview">
        <Tabs.List className="flex border-b border-border mb-6">
          {TAB_KEYS.map((tab) => (
            <Tabs.Trigger
              key={tab}
              value={tab}
              className={cn(
                "px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px",
                "text-muted-foreground border-transparent",
                "hover:text-foreground",
                "data-[state=active]:text-foreground data-[state=active]:border-primary"
              )}
            >
              {t(`knowledge.tab_${tab}`)}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        {/* Overview Tab */}
        <Tabs.Content value="overview">
          <div className="grid gap-4 md:grid-cols-2 max-w-3xl">
            <div className="rounded-xl border border-border bg-card p-5">
              <h3 className="text-sm font-medium mb-4">{t("knowledge.sourceDetails")}</h3>
              <dl className="space-y-3">
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.typeLabel")}</dt>
                  <dd className="text-sm font-medium mt-0.5">{TYPE_LABELS[source.type] ?? source.type}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.syncModeLabel")}</dt>
                  <dd className="text-sm font-medium mt-0.5">{source.sync_mode}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.statusLabel")}</dt>
                  <dd className="mt-0.5">
                    <StatusBadge status={source.status} />
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.enabledLabel")}</dt>
                  <dd className="text-sm font-medium mt-0.5">
                    {source.is_enabled ? t("knowledge.enabled") : t("knowledge.disabled")}
                  </dd>
                </div>
                {source.root_path && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("knowledge.rootPathLabel")}</dt>
                    <dd className="text-sm font-mono mt-0.5 break-all">{source.root_path}</dd>
                  </div>
                )}
                {source.source_uri && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("knowledge.sourceUriLabel")}</dt>
                    <dd className="text-sm font-mono mt-0.5 break-all">{source.source_uri}</dd>
                  </div>
                )}
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.createdAt")}</dt>
                  <dd className="text-sm mt-0.5">{new Date(source.created_at).toLocaleString()}</dd>
                </div>
              </dl>
            </div>

            <div className="rounded-xl border border-border bg-card p-5">
              <h3 className="text-sm font-medium mb-4">{t("knowledge.fileSettings")}</h3>
              <dl className="space-y-3">
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.maxFileSize")}</dt>
                  <dd className="text-sm font-medium mt-0.5">{formatBytes(source.max_file_size_bytes)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">{t("knowledge.allowHidden")}</dt>
                  <dd className="text-sm font-medium mt-0.5">
                    {source.allow_hidden_files ? t("knowledge.yes") : t("knowledge.no")}
                  </dd>
                </div>
                {source.include_patterns.length > 0 && (
                  <div>
                    <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.includePatterns")}</dt>
                    <div className="flex flex-wrap gap-1">
                      {source.include_patterns.map((p) => (
                        <span key={p} className="rounded bg-muted px-2 py-0.5 text-xs font-mono">{p}</span>
                      ))}
                    </div>
                  </div>
                )}
                {source.exclude_patterns.length > 0 && (
                  <div>
                    <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.excludePatterns")}</dt>
                    <div className="flex flex-wrap gap-1">
                      {source.exclude_patterns.map((p) => (
                        <span key={p} className="rounded bg-muted px-2 py-0.5 text-xs font-mono">{p}</span>
                      ))}
                    </div>
                  </div>
                )}
                {source.file_type_allowlist.length > 0 && (
                  <div>
                    <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.fileTypeAllowlist")}</dt>
                    <div className="flex flex-wrap gap-1">
                      {source.file_type_allowlist.map((ft) => (
                        <span key={ft} className="rounded bg-muted px-2 py-0.5 text-xs font-mono">{ft}</span>
                      ))}
                    </div>
                  </div>
                )}
              </dl>
            </div>
          </div>
        </Tabs.Content>

        {/* Documents Tab */}
        <Tabs.Content value="documents">
          <div className="flex items-center justify-between mb-4">
            <p className="text-sm text-muted-foreground">
              {documents.length} {t("knowledge.documentsFound")}
            </p>
            <button
              onClick={() => documentsQuery.refetch()}
              className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
            >
              <RefreshCw className={cn("h-3 w-3", documentsQuery.isFetching && "animate-spin")} />
              {t("knowledge.refresh")}
            </button>
          </div>

          {documentsQuery.isLoading ? (
            <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
          ) : documents.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border p-8 text-center">
              <FileText className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
              <p className="text-sm text-muted-foreground">{t("knowledge.noDocuments")}</p>
            </div>
          ) : (
            <div className="rounded-xl border border-border overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.docName")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.docExt")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.statusLabel")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.docSize")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.docSections")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.createdAt")}</th>
                  </tr>
                </thead>
                <tbody>
                  {documents.map((doc) => (
                    <DocumentRow key={doc.id} doc={doc} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Tabs.Content>

        {/* Jobs Tab */}
        <Tabs.Content value="jobs">
          <div className="flex items-center justify-between mb-4">
            <p className="text-sm text-muted-foreground">
              {jobs.length} {t("knowledge.jobsFound")}
            </p>
            <div className="flex items-center gap-2">
              <button
                onClick={() => jobsQuery.refetch()}
                className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
              >
                <RefreshCw className={cn("h-3 w-3", jobsQuery.isFetching && "animate-spin")} />
                {t("knowledge.refresh")}
              </button>
              <button
                onClick={handleTriggerIndex}
                disabled={triggerMutation.isPending}
                className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium bg-primary text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
              >
                <Play className="h-3 w-3" />
                {t("knowledge.triggerIndex")}
              </button>
            </div>
          </div>

          {jobsQuery.isLoading ? (
            <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
          ) : jobs.length === 0 ? (
            <div className="rounded-xl border border-dashed border-border p-8 text-center">
              <p className="text-sm text-muted-foreground">{t("knowledge.noJobs")}</p>
            </div>
          ) : (
            <div className="rounded-xl border border-border overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.jobType")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.statusLabel")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.jobDocs")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.chunks")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.triggeredBy")}</th>
                    <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.createdAt")}</th>
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((job) => (
                    <JobRow key={job.id} job={job} />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Tabs.Content>
      </Tabs.Root>
    </div>
  );
}
