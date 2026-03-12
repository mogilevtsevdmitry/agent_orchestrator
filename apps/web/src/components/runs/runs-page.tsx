import { useState } from "react";
import { Play, Plus } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useRuns } from "@/hooks/use-runs";
import { RUN_STATUSES } from "@/lib/constants";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { RunTable } from "./run-table";

export function RunsPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [statusFilter, setStatusFilter] = useState<string>("");

  const runsQuery = useRuns(statusFilter ? { status: statusFilter } : undefined);
  const runs = runsQuery.data ?? [];

  return (
    <div>
      <PageHeader title={t("runs.title")} description={t("runs.description")}>
        <button
          onClick={() => navigate("/runs/new")}
          className="inline-flex items-center gap-2 rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90 transition-colors"
        >
          <Plus className="h-4 w-4" />
          {t("runs.newRun")}
        </button>
      </PageHeader>

      <div className="flex items-center gap-3 mb-4">
        <label className="text-sm font-medium text-muted-foreground">{t("runs.filterByStatus")}</label>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
        >
          <option value="">{t("runs.allStatuses")}</option>
          {RUN_STATUSES.map((s) => (
            <option key={s} value={s} className="capitalize">
              {(() => {
                const key = `statuses.${s}`;
                const translated = t(key);
                return translated !== key ? translated : s.replace(/_/g, " ");
              })()}
            </option>
          ))}
        </select>
        {runsQuery.isLoading && (
          <span className="text-xs text-muted-foreground animate-pulse">{t("runs.loading")}</span>
        )}
      </div>

      {runsQuery.isError ? (
        <div className="rounded-xl border border-border bg-card p-8 text-center">
          <p className="text-sm text-muted-foreground">{t("runs.failedToLoad")}</p>
        </div>
      ) : runs.length === 0 && !runsQuery.isLoading ? (
        <EmptyState
          icon={Play}
          title={t("runs.noRunsTitle")}
          description={statusFilter ? t("runs.noRunsFiltered", { status: statusFilter }) : t("runs.noRunsDescription")}
        />
      ) : (
        <RunTable runs={runs} />
      )}
    </div>
  );
}
