import { DollarSign } from "lucide-react";
import { useRunUsage } from "@/hooks/use-run-usage";
import { useTranslation } from "@/lib/i18n";
import { formatCost, formatNumber } from "@/lib/utils";
import { TruncatedId } from "@/components/shared/truncated-id";
import { EmptyState } from "@/components/shared/empty-state";

interface UsageTabProps {
  runId: string;
}

interface SummaryCardProps {
  label: string;
  value: string;
}

function SummaryCard({ label, value }: SummaryCardProps) {
  return (
    <div className="rounded-xl border border-border bg-card p-4">
      <p className="text-xs font-medium text-muted-foreground mb-1">{label}</p>
      <p className="text-xl font-bold">{value}</p>
    </div>
  );
}

export function UsageTab({ runId }: UsageTabProps) {
  const { t } = useTranslation();
  const usageQuery = useRunUsage(runId);
  const usage = usageQuery.data;

  if (usageQuery.isLoading) {
    return <p className="text-sm text-muted-foreground py-8 text-center animate-pulse">{t("usageTab.loadingUsage")}</p>;
  }

  if (!usage) {
    return (
      <EmptyState
        icon={DollarSign}
        title={t("usageTab.noUsageTitle")}
        description={t("usageTab.noUsageDescription")}
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <SummaryCard
          label={t("usageTab.totalTokensIn")}
          value={formatNumber(usage.total_tokens_in)}
        />
        <SummaryCard
          label={t("usageTab.totalTokensOut")}
          value={formatNumber(usage.total_tokens_out)}
        />
        <SummaryCard
          label={t("usageTab.totalCost")}
          value={formatCost(usage.total_cost)}
        />
      </div>

      {/* Per-step table */}
      {usage.steps.length > 0 && (
        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <div className="overflow-x-auto scrollbar-hidden">
          <table className="w-full">
            <thead>
              <tr className="border-b border-border bg-muted/50">
                <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("usageTab.stepId")}</th>
                <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("usageTab.model")}</th>
                <th className="text-right text-sm font-medium text-muted-foreground px-4 py-3">{t("usageTab.tokensIn")}</th>
                <th className="text-right text-sm font-medium text-muted-foreground px-4 py-3">{t("usageTab.tokensOut")}</th>
                <th className="text-right text-sm font-medium text-muted-foreground px-4 py-3">{t("usageTab.cost")}</th>
              </tr>
            </thead>
            <tbody>
              {usage.steps.map((step) => (
                <tr key={step.step_id} className="border-b border-border last:border-0 hover:bg-muted/50 transition-colors">
                  <td className="px-4 py-3">
                    <TruncatedId id={step.step_id} />
                  </td>
                  <td className="px-4 py-3">
                    <span className="text-sm font-mono">{step.model}</span>
                  </td>
                  <td className="px-4 py-3 text-right text-sm">{formatNumber(step.tokens_in)}</td>
                  <td className="px-4 py-3 text-right text-sm">{formatNumber(step.tokens_out)}</td>
                  <td className="px-4 py-3 text-right text-sm">{formatCost(step.cost)}</td>
                </tr>
              ))}
              {/* Total row */}
              <tr className="border-t-2 border-border bg-muted/30 font-semibold">
                <td className="px-4 py-3 text-sm" colSpan={2}>{t("usageTab.total")}</td>
                <td className="px-4 py-3 text-right text-sm">{formatNumber(usage.total_tokens_in)}</td>
                <td className="px-4 py-3 text-right text-sm">{formatNumber(usage.total_tokens_out)}</td>
                <td className="px-4 py-3 text-right text-sm">{formatCost(usage.total_cost)}</td>
              </tr>
            </tbody>
          </table>
          </div>
        </div>
      )}
    </div>
  );
}
