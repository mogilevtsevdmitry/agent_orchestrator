import { useState } from "react";
import { FolderOpen, Plus } from "lucide-react";
import { useTranslation } from "@/lib/i18n";
import type { WorkspaceResponse, CreateWorkspaceRequest, UpdateWorkspaceRequest } from "@/lib/api-client";
import {
  useWorkspaces,
  useCreateWorkspace,
  useUpdateWorkspace,
  useScanWorkspace,
  useSetDefaultWorkspace,
} from "@/hooks/use-workspaces";
import { WorkspaceCard } from "./workspace-card";
import { WorkspaceFormDialog } from "./workspace-form-dialog";

export function WorkspacesSection() {
  const { t } = useTranslation();
  const { data: workspaces, isLoading } = useWorkspaces();
  const createMutation = useCreateWorkspace();
  const updateMutation = useUpdateWorkspace();
  const scanMutation = useScanWorkspace();
  const setDefaultMutation = useSetDefaultWorkspace();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingWorkspace, setEditingWorkspace] = useState<WorkspaceResponse | null>(null);
  const [scanResult, setScanResult] = useState<string | null>(null);

  const handleCreate = () => {
    setEditingWorkspace(null);
    setDialogOpen(true);
  };

  const handleEdit = (ws: WorkspaceResponse) => {
    setEditingWorkspace(ws);
    setDialogOpen(true);
  };

  const handleSubmit = async (data: CreateWorkspaceRequest | UpdateWorkspaceRequest) => {
    if (editingWorkspace) {
      await updateMutation.mutateAsync({ id: editingWorkspace.id, data: data as UpdateWorkspaceRequest });
    } else {
      await createMutation.mutateAsync(data as CreateWorkspaceRequest);
    }
    setDialogOpen(false);
    setEditingWorkspace(null);
  };

  const handleScan = async (id: string) => {
    const result = await scanMutation.mutateAsync(id);
    setScanResult(t("workspaces.scannedAgents", { n: result.agents_found }));
    setTimeout(() => setScanResult(null), 3000);
  };

  const handleSetDefault = async (id: string) => {
    await setDefaultMutation.mutateAsync(id);
  };

  return (
    <div className="rounded-xl border border-border bg-card p-6">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <FolderOpen className="h-5 w-5 text-muted-foreground" />
          <h2 className="text-base font-semibold">{t("workspaces.title")}</h2>
        </div>
        <button
          onClick={handleCreate}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary text-primary-foreground px-3 py-1.5 text-xs font-medium hover:bg-primary/90 transition-colors"
        >
          <Plus className="h-3.5 w-3.5" />
          {t("workspaces.create")}
        </button>
      </div>

      <p className="text-sm text-muted-foreground mb-4">{t("workspaces.description")}</p>

      {scanResult && (
        <div className="mb-4 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-3 text-sm text-emerald-700 dark:text-emerald-300">
          {scanResult}
        </div>
      )}

      {isLoading ? (
        <p className="text-sm text-muted-foreground">{t("shared.loading")}</p>
      ) : !workspaces?.length ? (
        <div className="text-center py-8">
          <FolderOpen className="h-10 w-10 text-muted-foreground/40 mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">{t("workspaces.noWorkspaces")}</p>
          <p className="text-xs text-muted-foreground mt-1">{t("workspaces.noWorkspacesHint")}</p>
        </div>
      ) : (
        <div className="grid gap-4">
          {workspaces.map((ws) => (
            <WorkspaceCard
              key={ws.id}
              workspace={ws}
              onEdit={handleEdit}
              onSetDefault={handleSetDefault}
              onScan={handleScan}
            />
          ))}
        </div>
      )}

      <WorkspaceFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        workspace={editingWorkspace}
        onSubmit={handleSubmit}
        isSubmitting={createMutation.isPending || updateMutation.isPending}
      />
    </div>
  );
}
