import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useApprovals } from "@/hooks/use-approvals";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { ApprovalCard } from "./approval-card";
import { cn } from "@/lib/utils";

type Tab = "pending" | "all";

export function ApprovalsPage() {
  const { t } = useTranslation();
  const [tab, setTab] = useState<Tab>("pending");
  const allApprovalsQuery = useApprovals();
  const pendingApprovalsQuery = useApprovals("pending");

  const approvals = tab === "pending"
    ? (pendingApprovalsQuery.data ?? [])
    : (allApprovalsQuery.data ?? []);

  const isLoading = tab === "pending" ? pendingApprovalsQuery.isLoading : allApprovalsQuery.isLoading;
  const pendingCount = pendingApprovalsQuery.data?.length ?? 0;

  return (
    <div>
      <PageHeader
        title={t("approvals.title")}
        description={t("approvals.description")}
      />

      {/* Tabs */}
      <div className="flex border-b border-border mb-6">
        <button
          onClick={() => setTab("pending")}
          className={cn(
            "px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors",
            tab === "pending"
              ? "text-foreground border-primary"
              : "text-muted-foreground border-transparent hover:text-foreground"
          )}
        >
          {t("approvals.pending")}
          {pendingCount > 0 && (
            <span className="ml-1.5 rounded-full bg-destructive text-destructive-foreground px-1.5 py-0.5 text-xs">
              {pendingCount}
            </span>
          )}
        </button>
        <button
          onClick={() => setTab("all")}
          className={cn(
            "px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors",
            tab === "all"
              ? "text-foreground border-primary"
              : "text-muted-foreground border-transparent hover:text-foreground"
          )}
        >
          {t("approvals.all")}
        </button>
      </div>

      {/* Content */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="rounded-xl border border-border bg-card p-5 animate-pulse">
              <div className="h-5 bg-muted rounded w-1/3 mb-3" />
              <div className="h-4 bg-muted rounded w-1/2" />
            </div>
          ))}
        </div>
      ) : approvals.length === 0 ? (
        <EmptyState
          icon={ShieldCheck}
          title={tab === "pending" ? t("approvals.noPendingTitle") : t("approvals.noApprovalsTitle")}
          description={
            tab === "pending"
              ? t("approvals.noPendingDescription")
              : t("approvals.noApprovalsDescription")
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {approvals.map((approval) => (
            <ApprovalCard key={approval.id} approval={approval} />
          ))}
        </div>
      )}
    </div>
  );
}
