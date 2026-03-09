import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { RefreshCw, Briefcase } from "lucide-react";
import { useIngestionJobs } from "@/hooks/use-knowledge";
import type { IngestionJobResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { cn } from "@/lib/utils";

const JOB_STATUS_STYLES: Record<string, string> = {
  pending: "bg-yellow-100 text-yellow-800 dark:bg-yellow-900 dark:text-yellow-200",
  running: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200",
  completed: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900 dark:text-emerald-200",
  failed: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200",
};

const STATUS_FILTERS = ["all", "pending", "running", "completed", "failed"] as const;
type StatusFilter = (typeof STATUS_FILTERS)[number];

function StatusBadge({ status }: { status: string }) {
  const style = JOB_STATUS_STYLES[status] ?? "bg-zinc-100 text-zinc-700 dark:bg-zinc-800 dark:text-zinc-300";
  return (
    <span className={cn("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", style)}>
      {status}
    </span>
  );
}

function JobRow({
  job,
  onRowClick,
}: {
  job: IngestionJobResponse;
  onRowClick: (job: IngestionJobResponse) => void;
}) {
  return (
    <tr
      className="border-b border-border last:border-0 hover:bg-muted/40 transition-colors cursor-pointer"
      onClick={() => onRowClick(job)}
    >
      <td className="py-3 px-4 text-xs font-mono text-muted-foreground max-w-[180px]">
        <span className="truncate block">{job.source_id}</span>
      </td>
      <td className="py-3 px-4 text-xs font-medium">{job.job_type}</td>
      <td className="py-3 px-4">
        <StatusBadge status={job.status} />
      </td>
      <td className="py-3 px-4 text-xs text-muted-foreground">
        <span className="text-foreground font-medium">{job.documents_discovered}</span>
        {" / "}
        <span className="text-emerald-600 dark:text-emerald-400 font-medium">{job.documents_processed}</span>
        {" / "}
        <span className="text-red-600 dark:text-red-400 font-medium">{job.documents_failed}</span>
      </td>
      <td className="py-3 px-4 text-xs text-muted-foreground">{job.chunks_created}</td>
      <td className="py-3 px-4 text-xs text-muted-foreground">{job.triggered_by}</td>
      <td className="py-3 px-4 text-xs text-muted-foreground">
        {job.created_at ? new Date(job.created_at).toLocaleString() : "—"}
      </td>
    </tr>
  );
}

interface JobDetailPanelProps {
  job: IngestionJobResponse;
  onClose: () => void;
}

function JobDetailPanel({ job, onClose }: JobDetailPanelProps) {
  const { t } = useTranslation();

  return (
    <div className="mt-4 rounded-xl border border-border bg-card p-5">
      <div className="flex items-center justify-between mb-4">
        <h3 className="text-sm font-semibold">{t("knowledge.jobDetail")}</h3>
        <button
          onClick={onClose}
          className="text-xs text-muted-foreground hover:text-foreground transition-colors"
        >
          {t("knowledge.close")}
        </button>
      </div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.jobType")}</dt>
          <dd className="text-sm font-medium">{job.job_type}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.statusLabel")}</dt>
          <dd className="mt-0.5">
            <StatusBadge status={job.status} />
          </dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.triggeredBy")}</dt>
          <dd className="text-sm font-medium">{job.triggered_by}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.docsDiscovered")}</dt>
          <dd className="text-lg font-semibold">{job.documents_discovered}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.docsProcessed")}</dt>
          <dd className="text-lg font-semibold text-emerald-600 dark:text-emerald-400">{job.documents_processed}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.docsFailed")}</dt>
          <dd className="text-lg font-semibold text-red-600 dark:text-red-400">{job.documents_failed}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.chunksCreated")}</dt>
          <dd className="text-lg font-semibold">{job.chunks_created}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.chunksUpdated")}</dt>
          <dd className="text-lg font-semibold">{job.chunks_updated}</dd>
        </div>
        <div className="rounded-lg bg-muted p-3">
          <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.embeddingsCreated")}</dt>
          <dd className="text-lg font-semibold">{job.embeddings_created}</dd>
        </div>
        {job.started_at && (
          <div className="rounded-lg bg-muted p-3">
            <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.startedAt")}</dt>
            <dd className="text-xs font-medium">{new Date(job.started_at).toLocaleString()}</dd>
          </div>
        )}
        {job.finished_at && (
          <div className="rounded-lg bg-muted p-3">
            <dt className="text-xs text-muted-foreground mb-1">{t("knowledge.finishedAt")}</dt>
            <dd className="text-xs font-medium">{new Date(job.finished_at).toLocaleString()}</dd>
          </div>
        )}
      </dl>
      {job.error_summary && (
        <div className="mt-3 rounded-lg border border-red-500/30 bg-red-500/5 p-3">
          <p className="text-xs text-muted-foreground mb-1">{t("knowledge.errorSummary")}</p>
          <p className="text-sm text-red-700 dark:text-red-400 font-mono">{job.error_summary}</p>
        </div>
      )}
    </div>
  );
}

export function KnowledgeJobsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const jobsQuery = useIngestionJobs();

  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [selectedJob, setSelectedJob] = useState<IngestionJobResponse | null>(null);

  const allJobs = jobsQuery.data ?? [];
  const filteredJobs =
    statusFilter === "all" ? allJobs : allJobs.filter((j) => j.status === statusFilter);

  const handleRowClick = (job: IngestionJobResponse) => {
    setSelectedJob((prev) => (prev?.id === job.id ? null : job));
  };

  const handleSourceClick = (e: React.MouseEvent, sourceId: string) => {
    e.stopPropagation();
    navigate(`/knowledge/sources/${sourceId}`);
  };

  return (
    <div>
      <PageHeader
        title={t("knowledge.jobsTitle")}
        description={t("knowledge.jobsDescription")}
      >
        <button
          onClick={() => jobsQuery.refetch()}
          className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 text-sm font-medium hover:bg-muted transition-colors"
        >
          <RefreshCw className={cn("h-4 w-4", jobsQuery.isFetching && "animate-spin")} />
          {t("knowledge.refresh")}
        </button>
      </PageHeader>

      {/* Status filter tabs */}
      <div className="flex items-center gap-1 mb-4 overflow-x-auto pb-1">
        {STATUS_FILTERS.map((sf) => (
          <button
            key={sf}
            onClick={() => setStatusFilter(sf)}
            className={cn(
              "rounded-lg px-3 py-1.5 text-xs font-medium transition-colors whitespace-nowrap",
              statusFilter === sf
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:bg-muted"
            )}
          >
            {sf === "all" ? t("knowledge.allStatuses") : sf}
            {sf !== "all" && (
              <span className="ml-1.5 rounded-full bg-current/20 px-1.5 py-0.5 text-xs">
                {allJobs.filter((j) => j.status === sf).length}
              </span>
            )}
          </button>
        ))}
      </div>

      {jobsQuery.isLoading ? (
        <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
      ) : filteredJobs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-8 text-center">
          <Briefcase className="h-8 w-8 text-muted-foreground mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">
            {statusFilter === "all" ? t("knowledge.noJobs") : t("knowledge.noJobsFiltered")}
          </p>
        </div>
      ) : (
        <>
          <div className="rounded-xl border border-border overflow-x-auto">
            <table className="w-full text-sm min-w-[700px]">
              <thead className="bg-muted/50">
                <tr>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.source")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.jobType")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.statusLabel")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">
                    {t("knowledge.docsDiscovered")} / {t("knowledge.docsProcessed")} / {t("knowledge.docsFailed")}
                  </th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.chunks")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.triggeredBy")}</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-muted-foreground">{t("knowledge.createdAt")}</th>
                </tr>
              </thead>
              <tbody>
                {filteredJobs.map((job) => (
                  <tr
                    key={job.id}
                    className={cn(
                      "border-b border-border last:border-0 hover:bg-muted/40 transition-colors cursor-pointer",
                      selectedJob?.id === job.id && "bg-primary/5"
                    )}
                    onClick={() => handleRowClick(job)}
                  >
                    <td className="py-3 px-4 text-xs font-mono text-muted-foreground max-w-[180px]">
                      <button
                        className="truncate block text-primary hover:underline"
                        onClick={(e) => handleSourceClick(e, job.source_id)}
                      >
                        {job.source_id.slice(0, 12)}...
                      </button>
                    </td>
                    <td className="py-3 px-4 text-xs font-medium">{job.job_type}</td>
                    <td className="py-3 px-4">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      <span className="text-foreground font-medium">{job.documents_discovered}</span>
                      {" / "}
                      <span className="text-emerald-600 dark:text-emerald-400 font-medium">{job.documents_processed}</span>
                      {" / "}
                      <span className="text-red-600 dark:text-red-400 font-medium">{job.documents_failed}</span>
                    </td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">{job.chunks_created}</td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">{job.triggered_by}</td>
                    <td className="py-3 px-4 text-xs text-muted-foreground">
                      {job.created_at ? new Date(job.created_at).toLocaleString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selectedJob && (
            <JobDetailPanel job={selectedJob} onClose={() => setSelectedJob(null)} />
          )}
        </>
      )}
    </div>
  );
}
