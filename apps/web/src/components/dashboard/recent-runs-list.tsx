import { Link, useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import type { RunResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { StatusBadge } from "@/components/shared/status-badge";
import { RelativeTime } from "@/components/shared/relative-time";

interface RecentRunsListProps {
  runs: RunResponse[];
}

function truncate(str: string, max: number) {
  return str.length > max ? str.slice(0, max) + "…" : str;
}

export function RecentRunsList({ runs }: RecentRunsListProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();

  return (
    <div className="rounded-xl border border-border bg-card">
      <div className="flex items-center justify-between px-6 py-4 border-b border-border">
        <h2 className="font-semibold">{t("dashboard.recentRuns")}</h2>
        <Link
          to="/runs"
          className="text-sm text-muted-foreground hover:text-foreground transition-colors flex items-center gap-1"
        >
          {t("dashboard.viewAll")}
          <ArrowRight className="h-3.5 w-3.5" />
        </Link>
      </div>
      {runs.length === 0 ? (
        <p className="text-sm text-muted-foreground text-center py-12">{t("dashboard.noRunsYet")}</p>
      ) : (
        <div className="divide-y divide-border">
          {runs.map((run) => (
            <div
              key={run.id}
              onClick={() => navigate(`/runs/${run.id}`)}
              className="flex items-center gap-4 px-6 py-3.5 hover:bg-muted/50 cursor-pointer transition-colors"
            >
              <StatusBadge status={run.status} />
              <span className="flex-1 text-sm truncate">{truncate(run.display_title || run.user_task, 60)}</span>
              <RelativeTime date={run.created_at} />
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
