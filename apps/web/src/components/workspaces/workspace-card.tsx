import { FolderOpen, Star, CheckCircle, Archive, ScanSearch } from "lucide-react";
import type { WorkspaceResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface WorkspaceCardProps {
  workspace: WorkspaceResponse;
  onEdit: (ws: WorkspaceResponse) => void;
  onSetDefault: (id: string) => void;
  onScan: (id: string) => void;
}

export function WorkspaceCard({ workspace, onEdit, onSetDefault, onScan }: WorkspaceCardProps) {
  const { t } = useTranslation();
  const isActive = workspace.status === "active";

  return (
    <div
      className={cn(
        "rounded-xl border bg-card p-5 transition-colors",
        workspace.is_default ? "border-primary/40 ring-1 ring-primary/20" : "border-border",
        !isActive && "opacity-60"
      )}
    >
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          <FolderOpen className="h-5 w-5 text-primary" />
          <h3 className="font-semibold text-sm">{workspace.name}</h3>
          {workspace.is_default && (
            <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 text-primary px-2 py-0.5 text-xs font-medium">
              <Star className="h-3 w-3" />
              {t("workspaces.default")}
            </span>
          )}
          {!isActive && (
            <span className="inline-flex items-center gap-1 rounded-full bg-muted text-muted-foreground px-2 py-0.5 text-xs">
              <Archive className="h-3 w-3" />
              {t("workspaces.archived")}
            </span>
          )}
        </div>
      </div>

      {workspace.description && (
        <p className="text-xs text-muted-foreground mb-3">{workspace.description}</p>
      )}

      <div className="space-y-1.5 text-xs text-muted-foreground mb-4">
        <div className="flex items-center gap-1.5 font-mono">
          <span className="text-foreground/60">{t("workspaces.root")}:</span>
          <span className="truncate">{workspace.root_directory}</span>
        </div>
        <div className="flex items-center gap-1.5 font-mono">
          <span className="text-foreground/60">{t("workspaces.agentsDir")}:</span>
          <span className="truncate">{workspace.agents_directory}</span>
        </div>
      </div>

      <div className="flex gap-2">
        <button
          onClick={() => onEdit(workspace)}
          className="rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-muted transition-colors"
        >
          {t("workspaces.edit")}
        </button>
        {isActive && !workspace.is_default && (
          <button
            onClick={() => onSetDefault(workspace.id)}
            className="rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-muted transition-colors"
          >
            {t("workspaces.setDefault")}
          </button>
        )}
        <button
          onClick={() => onScan(workspace.id)}
          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-background px-3 py-1.5 text-xs font-medium hover:bg-muted transition-colors"
        >
          <ScanSearch className="h-3.5 w-3.5" />
          {t("workspaces.scan")}
        </button>
      </div>
    </div>
  );
}
