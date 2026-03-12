import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { RelativeTime } from "@/components/shared/relative-time";

interface LogsTabProps {
  runId: string;
}

const LEVEL_STYLES: Record<string, string> = {
  debug: "text-zinc-500 bg-zinc-500/10",
  info: "text-blue-600 dark:text-blue-400 bg-blue-500/10",
  warn: "text-amber-600 dark:text-amber-400 bg-amber-500/10",
  error: "text-red-600 dark:text-red-400 bg-red-500/10",
};

const LEVEL_OPTIONS = ["", "debug", "info", "warn", "error"] as const;

export function LogsTab({ runId }: LogsTabProps) {
  const { t } = useTranslation();
  const [levelFilter, setLevelFilter] = useState("");

  const logsQuery = useQuery({
    queryKey: ["run-logs", runId, levelFilter],
    queryFn: () => api.getRunLogs(runId, levelFilter || undefined),
  });

  const logs = logsQuery.data ?? [];

  return (
    <div>
      <div className="flex items-center gap-3 mb-4">
        <label className="text-sm font-medium text-muted-foreground">{t("runDetail.filterLevel")}</label>
        <select
          value={levelFilter}
          onChange={(e) => setLevelFilter(e.target.value)}
          className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
        >
          {LEVEL_OPTIONS.map((lvl) => (
            <option key={lvl} value={lvl}>
              {lvl || t("runDetail.allLevels")}
            </option>
          ))}
        </select>
      </div>

      {logsQuery.isLoading ? (
        <div className="text-sm text-muted-foreground animate-pulse py-4">{t("common.loading")}</div>
      ) : logs.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-8 text-center">
          <p className="text-sm text-muted-foreground">{t("runDetail.noLogs")}</p>
        </div>
      ) : (
        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <div className="divide-y divide-border overflow-y-auto scrollbar-hidden">
            {logs.map((log) => (
              <div key={log.id} className="px-4 py-3 flex items-start gap-3">
                <span
                  className={cn(
                    "rounded px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider flex-shrink-0 mt-0.5",
                    LEVEL_STYLES[log.level] ?? "text-muted-foreground bg-muted"
                  )}
                >
                  {log.level}
                </span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm break-words">{log.message}</p>
                  <div className="flex items-center gap-3 mt-1 text-xs text-muted-foreground">
                    {log.event_type && <span className="font-mono">{log.event_type}</span>}
                    {log.created_at && <RelativeTime date={log.created_at} />}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
