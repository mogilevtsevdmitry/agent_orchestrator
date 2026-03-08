import type { AgentResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface AgentCardProps {
  agent: AgentResponse;
  onClick: () => void;
}

export function AgentCard({ agent, onClick }: AgentCardProps) {
  const { t } = useTranslation();

  return (
    <div
      onClick={onClick}
      className={cn(
        "rounded-xl border border-border bg-card p-5 cursor-pointer transition-colors",
        "hover:border-primary/50"
      )}
    >
      <div className="flex items-start justify-between gap-2 mb-3">
        <h3 className="font-semibold text-base leading-tight">{agent.name}</h3>
        <span className="flex-shrink-0 rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
          v{agent.version}
        </span>
      </div>

      <p className="text-sm text-muted-foreground line-clamp-2 mb-4">
        {agent.description}
      </p>

      {agent.capabilities.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mb-4">
          {agent.capabilities.slice(0, 5).map((cap) => (
            <span
              key={cap}
              className="rounded-full bg-primary/10 text-primary px-2 py-0.5 text-xs font-medium"
            >
              {cap}
            </span>
          ))}
          {agent.capabilities.length > 5 && (
            <span className="rounded-full bg-muted text-muted-foreground px-2 py-0.5 text-xs">
              {t("agents.moreCapabilities", { n: agent.capabilities.length - 5 })}
            </span>
          )}
        </div>
      )}

      <p className="text-xs font-mono text-muted-foreground">{agent.model_name}</p>
    </div>
  );
}
