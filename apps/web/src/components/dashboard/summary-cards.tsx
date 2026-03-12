import { Heart, PauseCircle, PlayCircle, ShieldCheck } from "lucide-react";
import type { RunResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface SummaryCardsProps {
  runs: RunResponse[];
  pendingApprovals: number;
  health: boolean;
}

interface CardProps {
  icon: typeof Heart;
  title: string;
  value: string | number;
  valueClassName?: string;
}

function StatCard({ icon: Icon, title, value, valueClassName }: CardProps) {
  return (
    <div className="rounded-xl border border-border bg-card p-6">
      <div className="flex items-center justify-between mb-4">
        <p className="text-sm font-medium text-muted-foreground">{title}</p>
        <Icon className="size-4 text-muted-foreground" />
      </div>
      <p className={cn("text-2xl font-bold", valueClassName)}>{value}</p>
    </div>
  );
}

export function SummaryCards({ runs, pendingApprovals, health }: SummaryCardsProps) {
  const { t } = useTranslation();
  const activeCount = runs.filter((r) =>
    ["created", "planning", "ready", "running"].includes(r.status)
  ).length;
  const pausedCount = runs.filter((r) => r.status === "paused").length;

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
      <StatCard
        icon={PlayCircle}
        title={t("dashboard.activeRuns")}
        value={activeCount}
        valueClassName={activeCount > 0 ? "text-amber-600 dark:text-amber-400" : undefined}
      />
      <StatCard
        icon={PauseCircle}
        title={t("dashboard.pausedRuns")}
        value={pausedCount}
        valueClassName={pausedCount > 0 ? "text-violet-600 dark:text-violet-400" : undefined}
      />
      <StatCard
        icon={ShieldCheck}
        title={t("dashboard.pendingApprovals")}
        value={pendingApprovals}
        valueClassName={pendingApprovals > 0 ? "text-red-600 dark:text-red-400" : undefined}
      />
      <StatCard
        icon={Heart}
        title={t("dashboard.systemHealth")}
        value={health ? t("header.healthy") : t("header.unhealthy")}
        valueClassName={health ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}
      />
    </div>
  );
}
