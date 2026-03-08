import { useState } from "react";
import { Play, Plus } from "lucide-react";
import { useRuns } from "@/hooks/use-runs";
import { RUN_STATUSES } from "@/lib/constants";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { RunTable } from "./run-table";
import { CreateRunDialog } from "./create-run-dialog";
import { cn } from "@/lib/utils";

export function RunsPage() {
  const [statusFilter, setStatusFilter] = useState<string>("");
  const [dialogOpen, setDialogOpen] = useState(false);

  const runsQuery = useRuns(statusFilter ? { status: statusFilter } : undefined);
  const runs = runsQuery.data ?? [];

  return (
    <div>
      <PageHeader title="Runs" description="All agent execution runs">
        <button
          onClick={() => setDialogOpen(true)}
          className="inline-flex items-center gap-2 rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90 transition-colors"
        >
          <Plus className="h-4 w-4" />
          New Run
        </button>
      </PageHeader>

      {/* Filter bar */}
      <div className="flex items-center gap-3 mb-4">
        <label className="text-sm font-medium text-muted-foreground">Filter by status:</label>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
        >
          <option value="">All statuses</option>
          {RUN_STATUSES.map((s) => (
            <option key={s} value={s} className="capitalize">
              {s}
            </option>
          ))}
        </select>
        {runsQuery.isLoading && (
          <span className="text-xs text-muted-foreground animate-pulse">Loading...</span>
        )}
      </div>

      {/* Content */}
      {runsQuery.isError ? (
        <div className="rounded-xl border border-border bg-card p-8 text-center">
          <p className="text-sm text-muted-foreground">
            Failed to load runs. Make sure the API server is running.
          </p>
        </div>
      ) : runs.length === 0 && !runsQuery.isLoading ? (
        <EmptyState
          icon={Play}
          title="No runs found"
          description={statusFilter ? `No runs with status "${statusFilter}".` : "Click 'New Run' to create your first run."}
        />
      ) : (
        <RunTable runs={runs} />
      )}

      <CreateRunDialog open={dialogOpen} onOpenChange={setDialogOpen} />
    </div>
  );
}
