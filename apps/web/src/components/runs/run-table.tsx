import { useNavigate } from "react-router-dom";
import type { RunResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { StatusBadge } from "@/components/shared/status-badge";
import { RelativeTime } from "@/components/shared/relative-time";
import { TruncatedId } from "@/components/shared/truncated-id";

interface RunTableProps {
  runs: RunResponse[];
}

function truncate(str: string, max: number) {
  return str.length > max ? str.slice(0, max) + "…" : str;
}

export function RunTable({ runs }: RunTableProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();

  return (
    <div className="rounded-xl border border-border bg-card overflow-hidden">
      <div className="overflow-x-auto scrollbar-hidden">
      <table className="w-full">
        <thead>
          <tr className="border-b border-border bg-muted/50">
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runs.idColumn")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runs.taskColumn")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runs.statusColumn")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runs.createdColumn")}</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr
              key={run.id}
              onClick={() => navigate(`/runs/${run.id}`)}
              className="border-b border-border hover:bg-muted/50 cursor-pointer transition-colors last:border-0"
            >
              <td className="px-4 py-3">
                <TruncatedId id={run.id} />
              </td>
              <td className="px-4 py-3">
                <span className="text-sm">{truncate(run.display_title || run.user_task, 60)}</span>
              </td>
              <td className="px-4 py-3">
                <StatusBadge status={run.status} />
              </td>
              <td className="px-4 py-3">
                <RelativeTime date={run.created_at} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </div>
  );
}
