import { DollarSign } from "lucide-react";
import { useRunUsage } from "@/hooks/use-run-usage";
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
  const usageQuery = useRunUsage(runId);
  const usage = usageQuery.data;

  if (usageQuery.isLoading) {
    return <p className="text-sm text-muted-foreground py-8 text-center animate-pulse">Loading usage...</p>;
  }

  if (!usage) {
    return (
      <EmptyState
        icon={DollarSign}
        title="No usage data"
        description="Usage information will appear here once the run has completed."
      />
    );
  }

  return (
    <div className="space-y-6">
      {/* Summary cards */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <SummaryCard
          label="Total Tokens In"
          value={formatNumber(usage.total_tokens_in)}
        />
        <SummaryCard
          label="Total Tokens Out"
          value={formatNumber(usage.total_tokens_out)}
        />
        <SummaryCard
          label="Total Cost"
          value={formatCost(usage.total_cost)}
        />
      </div>

      {/* Per-step table */}
      {usage.steps.length > 0 && (
        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <table className="w-full">
            <thead>
              <tr className="border-b border-border bg-muted/50">
                <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">Step ID</th>
                <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">Model</th>
                <th className="text-right text-sm font-medium text-muted-foreground px-4 py-3">Tokens In</th>
                <th className="text-right text-sm font-medium text-muted-foreground px-4 py-3">Tokens Out</th>
                <th className="text-right text-sm font-medium text-muted-foreground px-4 py-3">Cost</th>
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
                <td className="px-4 py-3 text-sm" colSpan={2}>Total</td>
                <td className="px-4 py-3 text-right text-sm">{formatNumber(usage.total_tokens_in)}</td>
                <td className="px-4 py-3 text-right text-sm">{formatNumber(usage.total_tokens_out)}</td>
                <td className="px-4 py-3 text-right text-sm">{formatCost(usage.total_cost)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
