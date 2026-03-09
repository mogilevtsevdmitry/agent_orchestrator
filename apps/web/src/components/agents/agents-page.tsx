import { useState } from "react";
import { Bot, Plus, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { useAgents, useScanAgents } from "@/hooks/use-agents";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { AgentCard } from "./agent-card";
import { AgentEditFormDialog } from "./agent-edit-form-dialog";
import { cn } from "@/lib/utils";

export function AgentsPage() {
  const { t } = useTranslation();
  const agentsQuery = useAgents();
  const scanMutation = useScanAgents();
  const [createOpen, setCreateOpen] = useState(false);

  function handleScan() {
    scanMutation.mutate(undefined, {
      onSuccess: (agents) => {
        toast.success(t("agents.scannedAgents", { n: agents.length }));
      },
      onError: () => {
        toast.error(t("agents.failedToScan"));
      },
    });
  }

  return (
    <div>
      <PageHeader
        title={t("agents.title")}
        description={t("agents.description")}
      >
        <div className="flex items-center gap-2">
          <button
            onClick={handleScan}
            disabled={scanMutation.isPending}
            className={cn(
              "inline-flex items-center gap-2 rounded-lg border border-border bg-card px-4 py-2 text-sm font-medium transition-colors",
              "hover:bg-muted disabled:opacity-50 disabled:cursor-not-allowed"
            )}
          >
            <RefreshCw className={cn("h-4 w-4", scanMutation.isPending && "animate-spin")} />
            {t("agents.scanDirectory")}
          </button>
          <button
            onClick={() => setCreateOpen(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90 transition-colors"
          >
            <Plus className="h-4 w-4" />
            {t("agentDetail.createAgent")}
          </button>
        </div>
      </PageHeader>

      {agentsQuery.isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="rounded-xl border border-border bg-card p-5 animate-pulse">
              <div className="h-5 bg-muted rounded mb-3 w-2/3" />
              <div className="h-4 bg-muted rounded mb-2 w-full" />
              <div className="h-4 bg-muted rounded mb-4 w-4/5" />
              <div className="flex gap-2">
                <div className="h-5 w-16 bg-muted rounded-full" />
                <div className="h-5 w-20 bg-muted rounded-full" />
              </div>
            </div>
          ))}
        </div>
      ) : agentsQuery.isError ? (
        <div className="rounded-xl border border-border bg-card p-8 text-center">
          <p className="text-sm text-muted-foreground">{t("agents.failedToLoad")}</p>
        </div>
      ) : (agentsQuery.data?.length ?? 0) === 0 ? (
        <EmptyState
          icon={Bot}
          title={t("agents.noAgentsTitle")}
          description={t("agents.noAgentsDescription")}
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {agentsQuery.data?.map((agent) => (
            <AgentCard key={agent.id} agent={agent} />
          ))}
        </div>
      )}

      <AgentEditFormDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
      />
    </div>
  );
}
