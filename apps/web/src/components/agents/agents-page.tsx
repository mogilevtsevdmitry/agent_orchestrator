import { useState } from "react";
import { Bot, RefreshCw } from "lucide-react";
import { toast } from "sonner";
import { useAgents, useScanAgents } from "@/hooks/use-agents";
import type { AgentResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { EmptyState } from "@/components/shared/empty-state";
import { AgentCard } from "./agent-card";
import { AgentDetailDialog } from "./agent-detail-dialog";
import { cn } from "@/lib/utils";

export function AgentsPage() {
  const { t } = useTranslation();
  const [selectedAgent, setSelectedAgent] = useState<AgentResponse | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const agentsQuery = useAgents();
  const scanMutation = useScanAgents();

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

  function handleAgentClick(agent: AgentResponse) {
    setSelectedAgent(agent);
    setDialogOpen(true);
  }

  return (
    <div>
      <PageHeader
        title={t("agents.title")}
        description={t("agents.description")}
      >
        <button
          onClick={handleScan}
          disabled={scanMutation.isPending}
          className={cn(
            "inline-flex items-center gap-2 rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium transition-colors",
            "hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed"
          )}
        >
          <RefreshCw className={cn("h-4 w-4", scanMutation.isPending && "animate-spin")} />
          {t("agents.scanDirectory")}
        </button>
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
            <AgentCard
              key={agent.name}
              agent={agent}
              onClick={() => handleAgentClick(agent)}
            />
          ))}
        </div>
      )}

      <AgentDetailDialog
        agent={selectedAgent}
        open={dialogOpen}
        onOpenChange={setDialogOpen}
      />
    </div>
  );
}
