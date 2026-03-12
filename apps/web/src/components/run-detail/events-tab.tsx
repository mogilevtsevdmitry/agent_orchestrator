import { Activity } from "lucide-react";
import { useRunEvents } from "@/hooks/use-run-events";
import { useTranslation } from "@/lib/i18n";
import { RelativeTime } from "@/components/shared/relative-time";
import { TruncatedId } from "@/components/shared/truncated-id";
import { JsonViewer } from "@/components/shared/json-viewer";
import { EmptyState } from "@/components/shared/empty-state";

interface EventsTabProps {
  runId: string;
}

const EVENT_COLORS: Record<string, string> = {
  run_started: "bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300",
  run_completed: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300",
  run_failed: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300",
  run_cancelled: "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400",
  step_started: "bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300",
  step_completed: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300",
  step_failed: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300",
  action_started: "bg-sky-100 text-sky-700 dark:bg-sky-900 dark:text-sky-300",
  action_completed: "bg-cyan-100 text-cyan-700 dark:bg-cyan-900 dark:text-cyan-300",
  action_failed: "bg-rose-100 text-rose-700 dark:bg-rose-900 dark:text-rose-300",
  approval_requested: "bg-purple-100 text-purple-700 dark:bg-purple-900 dark:text-purple-300",
  approval_granted: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300",
  approval_denied: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300",
};

export function EventsTab({ runId }: EventsTabProps) {
  const { t } = useTranslation();
  const eventsQuery = useRunEvents(runId);
  const events = eventsQuery.data ?? [];

  if (eventsQuery.isLoading) {
    return <p className="text-sm text-muted-foreground py-8 text-center animate-pulse">{t("eventsTab.loadingEvents")}</p>;
  }

  if (events.length === 0) {
    return (
      <EmptyState
        icon={Activity}
        title={t("eventsTab.noEventsTitle")}
        description={t("eventsTab.noEventsDescription")}
      />
    );
  }

  return (
    <div className="rounded-xl border border-border bg-card overflow-hidden">
      <div className="overflow-x-auto scrollbar-hidden">
      <table className="w-full">
        <thead>
          <tr className="border-b border-border bg-muted/50">
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("eventsTab.time")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("eventsTab.type")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("eventsTab.step")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("eventsTab.details")}</th>
          </tr>
        </thead>
        <tbody>
          {events.map((event) => {
            const colorClass = EVENT_COLORS[event.event_type] ?? "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400";
            return (
              <tr key={event.id} className="border-b border-border last:border-0">
                <td className="px-4 py-3 whitespace-nowrap">
                  <RelativeTime date={event.timestamp} />
                </td>
                <td className="px-4 py-3">
                  <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${colorClass}`}>
                    {event.event_type}
                  </span>
                </td>
                <td className="px-4 py-3">
                  {event.step_id ? <TruncatedId id={event.step_id} /> : <span className="text-muted-foreground text-sm">—</span>}
                </td>
                <td className="px-4 py-3">
                  {Object.keys(event.payload).length > 0 ? (
                    <JsonViewer data={event.payload} />
                  ) : (
                    <span className="text-muted-foreground text-sm">—</span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      </div>
    </div>
  );
}
