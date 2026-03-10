import { useEffect, useMemo, useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { CircleHelp, X } from "lucide-react";
import { toast } from "sonner";
import type { AgentDetailResponse } from "@/lib/api-client";
import { useCreateAgent, useUpdateAgent } from "@/hooks/use-agents";
import { useProviderModels, useProviders } from "@/hooks/use-providers";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface AgentEditFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  agent?: AgentDetailResponse | null;
}

function fallbackModelByProviderType(type: string): string {
  if (type === "openrouter") return "openrouter/openai/gpt-4o-mini";
  if (type === "ollama") return "ollama/llama3.1";
  if (type === "anthropic") return "claude-3-5-haiku-latest";
  return "gpt-4o-mini";
}

function normalizeModelForProvider(type: string, modelName: string): string {
  const name = modelName.trim();
  if (!name) return "";
  if (type === "openrouter" && !name.startsWith("openrouter/")) {
    return `openrouter/${name}`;
  }
  if (type === "ollama" && !name.startsWith("ollama/")) {
    return `ollama/${name}`;
  }
  return name;
}

export function AgentEditFormDialog({ open, onOpenChange, agent }: AgentEditFormDialogProps) {
  const { t } = useTranslation();
  const createMutation = useCreateAgent();
  const updateMutation = useUpdateAgent();
  const providersQuery = useProviders(true);
  const isEditing = !!agent;

  const [name, setName] = useState("");
  const [providerId, setProviderId] = useState("");
  const [modelName, setModelName] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [temperature, setTemperature] = useState("0.3");
  const [maxTokens, setMaxTokens] = useState("4096");
  const providerModelsQuery = useProviderModels(providerId);
  const providers = providersQuery.data ?? [];
  const selectedProvider = providers.find((p) => p.id === providerId) ?? null;
  const providerModels = providerModelsQuery.data ?? [];

  const providerModelOptions = useMemo(() => {
    if (!selectedProvider) return [] as string[];
    const normalized = providerModels
      .filter((m) => m.enabled)
      .map((m) => normalizeModelForProvider(selectedProvider.type, m.model_name))
      .filter((m) => m.trim().length > 0);
    return Array.from(new Set(normalized));
  }, [providerModels, selectedProvider]);

  const defaultProviderModel = useMemo(() => {
    if (!selectedProvider) return "";
    const enabledModels = providerModels.filter((m) => m.enabled);
    const defaultModel = enabledModels.find((m) => m.is_default);
    const candidate = defaultModel ?? enabledModels[0];
    if (candidate) {
      return normalizeModelForProvider(selectedProvider.type, candidate.model_name);
    }
    return fallbackModelByProviderType(selectedProvider.type);
  }, [providerModels, selectedProvider]);

  useEffect(() => {
    if (agent) {
      setName(agent.name);
      setProviderId(agent.provider_id ?? "");
      setModelName(agent.model_name ?? "");
      setSystemPrompt(agent.system_prompt ?? "");
      setTemperature(String(agent.temperature));
      setMaxTokens(String(agent.max_tokens));
    } else {
      setName("");
      setProviderId("");
      setModelName("");
      setSystemPrompt("");
      setTemperature("0.3");
      setMaxTokens("4096");
    }
  }, [agent, open]);

  useEffect(() => {
    if (!open || isEditing) return;
    if (!providerId && providers.length > 0) {
      setProviderId(providers[0].id);
    }
  }, [open, isEditing, providerId, providers]);

  useEffect(() => {
    if (!open || !selectedProvider) return;
    setModelName((prev) => {
      const trimmed = prev.trim();
      if (!trimmed) return defaultProviderModel;
      return normalizeModelForProvider(selectedProvider.type, trimmed);
    });
  }, [defaultProviderModel, open, selectedProvider]);

  const saving = createMutation.isPending || updateMutation.isPending;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!providerId || !selectedProvider) {
      toast.error(t("agents.noConnectedProviders"));
      return;
    }
    const selectedModelName = normalizeModelForProvider(selectedProvider.type, modelName);
    if (!selectedModelName) {
      toast.error(t("agents.modelRequired"));
      return;
    }
    const data = {
      name,
      provider_id: providerId,
      model_name: selectedModelName,
      system_prompt: systemPrompt,
      prompt_source: "manual",
      temperature: parseFloat(temperature) || 0.3,
      max_tokens: parseInt(maxTokens) || 4096,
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

            <div>
              <label className="text-sm font-medium block mb-1.5">{t("agents.provider")}</label>
              <select
                value={providerId}
                onChange={(e) => {
                  setProviderId(e.target.value);
                  setModelName("");
                }}
                className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                disabled={providersQuery.isLoading || providers.length === 0}
              >
                {providers.length === 0 ? (
                  <option value="">{t("agents.noConnectedProviders")}</option>
                ) : (
                  providers.map((provider) => (
                    <option key={provider.id} value={provider.id}>
                      {provider.name} ({provider.type})
                    </option>
                  ))
                )}
              </select>
              {providers.length === 0 && (
                <p className="mt-1 text-xs text-red-500">{t("agents.noConnectedProvidersHint")}</p>
              )}
            </div>

            <div className="border-t border-border pt-4 mt-4">
              <h4 className="text-sm font-medium mb-2">{t("agentDetail.systemPrompt")}</h4>
              <textarea
                value={systemPrompt}
                onChange={(e) => setSystemPrompt(e.target.value)}
                rows={6}
                className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 resize-y"
                placeholder={t("agentDetail.promptPlaceholder")}
              />
            </div>

            <div className="border-t border-border pt-4 mt-4">
              <h4 className="text-sm font-medium mb-3">{t("agents.modelConfiguration")}</h4>
              <div className="space-y-3">
                <div>
                  <label className="text-sm font-medium block mb-1.5">{t("agents.model")}</label>
                  <input
                    value={modelName}
                    onChange={(e) => setModelName(e.target.value)}
                    list="provider-model-options"
                    className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary/20"
                    placeholder={t("agents.modelPlaceholder")}
                  />
                  <datalist id="provider-model-options">
                    {providerModelOptions.map((model) => (
                      <option key={model} value={model} />
                    ))}
                  </datalist>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {providerModelsQuery.isLoading
                      ? t("agents.loadingProviderModels")
                      : t("agents.modelManualHint")}
                  </p>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="text-sm font-medium mb-1.5 flex items-center gap-1.5">
                      <span>{t("agents.temperature")}</span>
                      <span title={t("agents.temperatureHint")}>
                        <CircleHelp className="h-3.5 w-3.5 text-muted-foreground" />
                      </span>
                    </label>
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
                    <label className="text-sm font-medium mb-1.5 flex items-center gap-1.5">
                      <span>{t("agents.maxTokens")}</span>
                      <span title={t("agents.maxTokensHint")}>
                        <CircleHelp className="h-3.5 w-3.5 text-muted-foreground" />
                      </span>
                    </label>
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
                disabled={saving || !name.trim() || !providerId || providers.length === 0}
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
