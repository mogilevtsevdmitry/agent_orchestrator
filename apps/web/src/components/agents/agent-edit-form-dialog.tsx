import { useState, useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { toast } from "sonner";
import type { AgentDetailResponse } from "@/lib/api-client";
import { useCreateAgent, useUpdateAgent } from "@/hooks/use-agents";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { DirectoryPickerInput } from "@/components/shared/directory-picker-dialog";

interface AgentEditFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  agent?: AgentDetailResponse | null;
}

function parseList(text: string): string[] {
  return text
    .split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
}

export function AgentEditFormDialog({ open, onOpenChange, agent }: AgentEditFormDialogProps) {
  const { t } = useTranslation();
  const createMutation = useCreateAgent();
  const updateMutation = useUpdateAgent();
  const isEditing = !!agent;

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [version, setVersion] = useState("0.0.1");
  const [role, setRole] = useState("");
  const [modelName, setModelName] = useState("");
  const [temperature, setTemperature] = useState("0.3");
  const [maxTokens, setMaxTokens] = useState("4096");
  const [workingDirectory, setWorkingDirectory] = useState("");
  const [tagsText, setTagsText] = useState("");
  const [capabilitiesText, setCapabilitiesText] = useState("");

  useEffect(() => {
    if (agent) {
      setName(agent.name);
      setDescription(agent.description);
      setVersion(agent.version);
      setRole(agent.role);
      setModelName(agent.model_name);
      setTemperature(String(agent.temperature));
      setMaxTokens(String(agent.max_tokens));
      setWorkingDirectory(agent.working_directory);
      setTagsText(agent.tags_json.join("\n"));
      setCapabilitiesText(agent.capabilities.join("\n"));
    } else {
      setName("");
      setDescription("");
      setVersion("0.0.1");
      setRole("");
      setModelName("");
      setTemperature("0.3");
      setMaxTokens("4096");
      setWorkingDirectory("");
      setTagsText("");
      setCapabilitiesText("");
    }
  }, [agent, open]);

  const saving = createMutation.isPending || updateMutation.isPending;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const data = {
      name,
      description,
      version,
      role,
      model_name: modelName,
      temperature: parseFloat(temperature) || 0.3,
      max_tokens: parseInt(maxTokens) || 4096,
      working_directory: workingDirectory,
      tags_json: parseList(tagsText),
      capabilities: parseList(capabilitiesText),
    };

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({ id: agent.id, data });
        toast.success(t("agentDetail.updated"));
      } else {
        await createMutation.mutateAsync(data);
        toast.success(t("agentDetail.created"));
      }
      onOpenChange(false);
    } catch {
      toast.error(isEditing ? t("agentDetail.updateFailed") : t("agentDetail.createFailed"));
    }
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-full max-w-lg rounded-xl border bg-card shadow-lg max-h-[90vh] overflow-y-auto data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
          <div className="flex items-center justify-between p-6 border-b border-border">
            <Dialog.Title className="text-lg font-semibold">
              {isEditing ? t("agentDetail.editAgent") : t("agentDetail.createAgent")}
            </Dialog.Title>
            <Dialog.Close asChild>
              <button className="rounded-lg p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <form onSubmit={handleSubmit} className="p-6 space-y-4">
            {/* Name */}
            <div>
              <label className="text-sm font-medium block mb-1.5">{t("agentDetail.nameLabel")}</label>
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                placeholder={t("agentDetail.namePlaceholder")}
              />
            </div>

            {/* Description */}
            <div>
              <label className="text-sm font-medium block mb-1.5">{t("agents.descriptionLabel")}</label>
              <textarea
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                rows={2}
                className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 resize-y"
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              {/* Version */}
              <div>
                <label className="text-sm font-medium block mb-1.5">{t("agentDetail.versionLabel")}</label>
                <input
                  value={version}
                  onChange={(e) => setVersion(e.target.value)}
                  className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                />
              </div>
              {/* Role */}
              <div>
                <label className="text-sm font-medium block mb-1.5">{t("agentDetail.roleLabel")}</label>
                <input
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                  className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                  placeholder={t("agentDetail.rolePlaceholder")}
                />
              </div>
            </div>

            {/* Model Settings */}
            <div className="border-t border-border pt-4 mt-4">
              <h4 className="text-sm font-medium mb-3">{t("agents.modelConfiguration")}</h4>
              <div className="space-y-3">
                <div>
                  <label className="text-sm font-medium block mb-1.5">{t("agents.model")}</label>
                  <input
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary/20"
                    placeholder="gpt-4o-mini"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-sm font-medium block mb-1.5">{t("agents.temperature")}</label>
                    <input
                      type="number"
                      step="0.1"
                      min="0"
                      max="2"
                      value={temperature}
                      onChange={(e) => setTemperature(e.target.value)}
                      className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                    />
                  </div>
                  <div>
                    <label className="text-sm font-medium block mb-1.5">{t("agents.maxTokens")}</label>
                    <input
                      type="number"
                      min="1"
                      value={maxTokens}
                      onChange={(e) => setMaxTokens(e.target.value)}
                      className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                    />
                  </div>
                </div>
              </div>
            </div>

            {/* Working Directory */}
            <div>
              <label className="text-sm font-medium block mb-1.5">{t("agentDetail.workingDir")}</label>
              <DirectoryPickerInput
                value={workingDirectory}
                onChange={setWorkingDirectory}
                placeholder="/path/to/working/directory"
              />
            </div>

            {/* Capabilities */}
            <div>
              <label className="text-sm font-medium block mb-1.5">{t("agents.capabilities")}</label>
              <textarea
                value={capabilitiesText}
                onChange={(e) => setCapabilitiesText(e.target.value)}
                rows={3}
                className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 resize-y"
                placeholder={t("agentDetail.capabilitiesPlaceholder")}
              />
            </div>

            {/* Tags */}
            <div>
              <label className="text-sm font-medium block mb-1.5">{t("agentDetail.tags")}</label>
              <textarea
                value={tagsText}
                onChange={(e) => setTagsText(e.target.value)}
                rows={2}
                className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 resize-y"
                placeholder={t("agentDetail.tagsPlaceholder")}
              />
            </div>

            {/* Actions */}
            <div className="flex justify-end gap-2 pt-2">
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
                >
                  {t("common.cancel")}
                </button>
              </Dialog.Close>
              <button
                type="submit"
                disabled={saving || !name.trim()}
                className={cn(
                  "rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium transition-colors",
                  "hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed"
                )}
              >
                {saving ? t("common.saving") : t("common.save")}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
