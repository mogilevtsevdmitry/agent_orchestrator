import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { WorkspaceResponse, CreateWorkspaceRequest, UpdateWorkspaceRequest } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { DirectoryPickerInput } from "@/components/shared/directory-picker-dialog";

interface WorkspaceFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  workspace?: WorkspaceResponse | null;
  onSubmit: (data: CreateWorkspaceRequest | UpdateWorkspaceRequest) => void;
  isSubmitting: boolean;
}

export function WorkspaceFormDialog({
  open,
  onOpenChange,
  workspace,
  onSubmit,
  isSubmitting,
}: WorkspaceFormDialogProps) {
  const { t } = useTranslation();
  const isEdit = !!workspace;

  const [name, setName] = useState(workspace?.name ?? "");
  const [description, setDescription] = useState(workspace?.description ?? "");
  const [rootDirectory, setRootDirectory] = useState(workspace?.root_directory ?? "");
  const [agentsDirectory, setAgentsDirectory] = useState(workspace?.agents_directory ?? "");
  const [documentsDirectory, setDocumentsDirectory] = useState(workspace?.documents_directory ?? "");
  const [artifactsDirectory, setArtifactsDirectory] = useState(workspace?.artifacts_directory ?? "");
  const [logsDirectory, setLogsDirectory] = useState(workspace?.logs_directory ?? "");
  const [isDefault, setIsDefault] = useState(workspace?.is_default ?? false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (isEdit) {
      const data: UpdateWorkspaceRequest = {};
      if (name !== workspace.name) data.name = name;
      if (description !== workspace.description) data.description = description;
      if (rootDirectory !== workspace.root_directory) data.root_directory = rootDirectory;
      if (agentsDirectory !== workspace.agents_directory) data.agents_directory = agentsDirectory;
      if (documentsDirectory !== workspace.documents_directory) data.documents_directory = documentsDirectory;
      if (artifactsDirectory !== workspace.artifacts_directory) data.artifacts_directory = artifactsDirectory;
      if (logsDirectory !== workspace.logs_directory) data.logs_directory = logsDirectory;
      onSubmit(data);
    } else {
      onSubmit({
        name,
        description,
        root_directory: rootDirectory,
        agents_directory: agentsDirectory,
        documents_directory: documentsDirectory || undefined,
        artifacts_directory: artifactsDirectory || undefined,
        logs_directory: logsDirectory || undefined,
        is_default: isDefault,
      } as CreateWorkspaceRequest);
    }
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-xl data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 max-h-[90vh] overflow-y-auto">
          <div className="flex items-center justify-between mb-4">
            <Dialog.Title className="text-lg font-semibold">
              {isEdit ? t("workspaces.editTitle") : t("workspaces.createTitle")}
            </Dialog.Title>
            <Dialog.Close className="rounded-md p-1 hover:bg-muted transition-colors">
              <X className="h-4 w-4" />
            </Dialog.Close>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="text-sm font-medium mb-1 block">{t("workspaces.nameLabel")}</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                placeholder={t("workspaces.namePlaceholder")}
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("workspaces.descriptionLabel")}</label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={2}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary resize-none"
                placeholder={t("workspaces.descriptionPlaceholder")}
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("workspaces.rootDirLabel")} *</label>
              <DirectoryPickerInput
                value={rootDirectory}
                onChange={setRootDirectory}
                required={!isEdit}
                placeholder="/path/to/workspace"
              />
            </div>

            <div>
              <label className="text-sm font-medium mb-1 block">{t("workspaces.agentsDirLabel")} *</label>
              <DirectoryPickerInput
                value={agentsDirectory}
                onChange={setAgentsDirectory}
                required={!isEdit}
                placeholder="/path/to/workspace/agents"
              />
            </div>

            <div className="grid grid-cols-1 gap-3">
              <div>
                <label className="text-sm font-medium mb-1 block text-muted-foreground">{t("workspaces.docsDirLabel")}</label>
                <DirectoryPickerInput
                  value={documentsDirectory}
                  onChange={setDocumentsDirectory}
                  placeholder={t("workspaces.optionalPath")}
                />
              </div>
              <div>
                <label className="text-sm font-medium mb-1 block text-muted-foreground">{t("workspaces.artifactsDirLabel")}</label>
                <DirectoryPickerInput
                  value={artifactsDirectory}
                  onChange={setArtifactsDirectory}
                  placeholder={t("workspaces.optionalPath")}
                />
              </div>
              <div>
                <label className="text-sm font-medium mb-1 block text-muted-foreground">{t("workspaces.logsDirLabel")}</label>
                <DirectoryPickerInput
                  value={logsDirectory}
                  onChange={setLogsDirectory}
                  placeholder={t("workspaces.optionalPath")}
                />
              </div>
            </div>

            {!isEdit && (
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={isDefault}
                  onChange={(e) => setIsDefault(e.target.checked)}
                  className="rounded border-border"
                />
                <span className="text-sm">{t("workspaces.setAsDefault")}</span>
              </label>
            )}

            <div className="flex justify-end gap-3 pt-2">
              <Dialog.Close className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors">
                {t("shared.cancel")}
              </Dialog.Close>
              <button
                type="submit"
                disabled={isSubmitting}
                className="rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90 transition-colors disabled:opacity-50"
              >
                {isSubmitting
                  ? t("shared.loading")
                  : isEdit
                  ? t("workspaces.save")
                  : t("workspaces.create")}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
