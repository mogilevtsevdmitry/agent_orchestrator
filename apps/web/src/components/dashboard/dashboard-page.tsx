import { useRuns } from "@/hooks/use-runs";
import { useApprovals } from "@/hooks/use-approvals";
import { useHealth } from "@/hooks/use-health";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { SummaryCards } from "./summary-cards";
import { RecentRunsList } from "./recent-runs-list";

export function DashboardPage() {
  const { t } = useTranslation();
  const runsQuery = useRuns({ limit: 10 });
  const approvalsQuery = useApprovals("pending");
  const healthQuery = useHealth();

  const runs = runsQuery.data ?? [];
  const pendingApprovals = approvalsQuery.data?.length ?? 0;
  const isHealthy =
    healthQuery.data?.status === "ok" || healthQuery.data?.status === "healthy";

  return (
    <div>
      <PageHeader
        title={t("dashboard.title")}
        description={t("dashboard.description")}
      />
      <SummaryCards
        runs={runs}
        pendingApprovals={pendingApprovals}
        health={isHealthy}
      />
      <RecentRunsList runs={runs} />
    </div>
  );
}
