import { useRuns } from "@/hooks/use-runs";
import { useApprovals } from "@/hooks/use-approvals";
import { useHealth } from "@/hooks/use-health";
import { PageHeader } from "@/components/shared/page-header";
import { SummaryCards } from "./summary-cards";
import { RecentRunsList } from "./recent-runs-list";

export function DashboardPage() {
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
        title="Dashboard"
        description="Overview of your agent orchestration system"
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
