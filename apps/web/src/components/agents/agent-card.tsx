import type { AgentResponse } from "@/lib/api-client";
import { cn } from "@/lib/utils";

interface AgentCardProps {
  agent: AgentResponse;
  onClick: () => void;
}

export function AgentCard({ agent, onClick }: AgentCardProps) {
  return (
    <div
      onClick={onClick}
      className={cn(
        "rounded-xl border border-border bg-card p-5 cursor-pointer transition-colors",
        "hover:border-primary/50"
      )}
    >
      {/* Header */}
      <div className="flex items-start justify-between gap-2 mb-3">
        <h3 className="font-semibold text-base leading-tight">{agent.name}</h3>
        <span className="flex-shrink-0 rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
          v{agent.version}
        </span>
      </div>

      {/* Description */}
      <p className="text-sm text-muted-foreground line-clamp-2 mb-4">
        {agent.description}
      </p>

      {/* Capabilities */}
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
              +{agent.capabilities.length - 5} more
            </span>
          )}
        </div>
      )}

      {/* Model */}
      <p className="text-xs font-mono text-muted-foreground">{agent.model_name}</p>
    </div>
  );
}
