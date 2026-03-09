import { useNavigate } from "react-router-dom";
import type { AgentDetailResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface AgentCardProps {
  agent: AgentDetailResponse;
}

export function AgentCard({ agent }: AgentCardProps) {
  const { t } = useTranslation();
  const navigate = useNavigate();

  return (
    <div
      onClick={() => navigate(`/agents/${agent.id}`)}
      className={cn(
        "rounded-xl border border-border bg-card p-5 cursor-pointer transition-colors",
        "hover:border-primary/50",
        !agent.enabled && "opacity-60"
      )}
    >
      <div className="flex items-start justify-between gap-2 mb-3">
        <h3 className="font-semibold text-base leading-tight">{agent.name}</h3>
        <div className="flex items-center gap-1.5 flex-shrink-0">
          <span
            className={cn(
              "rounded-full px-2 py-0.5 text-xs font-medium",
              agent.enabled
                ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                : "bg-red-500/10 text-red-600 dark:text-red-400"
            )}
          >
            {agent.enabled ? t("agentDetail.active") : t("agentDetail.inactive")}
          </span>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
            v{agent.version}
          </span>
        </div>
      </div>

      {agent.role && (
        <p className="text-xs text-primary font-medium mb-1">{agent.role}</p>
      )}

      <p className="text-sm text-muted-foreground line-clamp-2 mb-4">
        {agent.description}
      </p>

      {agent.capabilities.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mb-4">
          {agent.capabilities.slice(0, 4).map((cap) => (
            <span
              key={cap}
              className="rounded-full bg-primary/10 text-primary px-2 py-0.5 text-xs font-medium"
            >
              {cap}
            </span>
          ))}
          {agent.capabilities.length > 4 && (
            <span className="rounded-full bg-muted text-muted-foreground px-2 py-0.5 text-xs">
              {t("agents.moreCapabilities", { n: agent.capabilities.length - 4 })}
            </span>
          )}
        </div>
      )}

      <div className="flex items-center justify-between">
        <p className="text-xs font-mono text-muted-foreground">{agent.model_name || "—"}</p>
        {agent.total_runs > 0 && (
          <p className="text-xs text-muted-foreground">
            {agent.total_runs} {t("agentDetail.runs")}
          </p>
        )}
      </div>
    </div>
  );
}
