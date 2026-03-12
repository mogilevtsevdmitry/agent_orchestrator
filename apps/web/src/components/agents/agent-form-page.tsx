import { useEffect, useMemo, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, CircleHelp } from "lucide-react";
import { toast } from "sonner";
import { useAgent, useCreateAgent, useUpdateAgent } from "@/hooks/use-agents";
import { useProviderModels, useProviders } from "@/hooks/use-providers";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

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

export function AgentFormPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { id } = useParams<{ id: string }>();
  const isEditing = Boolean(id);
  const agentQuery = useAgent(id ?? "");
  const createMutation = useCreateAgent();
  const updateMutation = useUpdateAgent();
  const providersQuery = useProviders(true);

  const [name, setName] = useState("");
  const [providerId, setProviderId] = useState("");
  const [modelName, setModelName] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [temperature, setTemperature] = useState("0.3");
  const [maxTokens, setMaxTokens] = useState("4096");

  const providers = providersQuery.data ?? [];
  const selectedProvider = providers.find((provider) => provider.id === providerId) ?? null;
  const providerModelsQuery = useProviderModels(providerId);
  const providerModels = providerModelsQuery.data ?? [];

  const providerModelOptions = useMemo(() => {
    if (!selectedProvider) return [] as string[];
    const normalized = providerModels
      .filter((model) => model.enabled)
      .map((model) => normalizeModelForProvider(selectedProvider.type, model.model_name))
      .filter((model) => model.trim().length > 0);
    return Array.from(new Set(normalized));
  }, [providerModels, selectedProvider]);

  const defaultProviderModel = useMemo(() => {
    if (!selectedProvider) return "";
    const enabledModels = providerModels.filter((model) => model.enabled);
    const defaultModel = enabledModels.find((model) => model.is_default);
    const candidate = defaultModel ?? enabledModels[0];
    if (candidate) {
      return normalizeModelForProvider(selectedProvider.type, candidate.model_name);
    }
    return fallbackModelByProviderType(selectedProvider.type);
  }, [providerModels, selectedProvider]);

  useEffect(() => {
    if (!isEditing) {
      setName("");
      setProviderId("");
      setModelName("");
      setSystemPrompt("");
      setTemperature("0.3");
      setMaxTokens("4096");
      return;
    }
    if (!agentQuery.data) return;
    setName(agentQuery.data.name);
    setProviderId(agentQuery.data.provider_id ?? "");
    setModelName(agentQuery.data.model_name ?? "");
    setSystemPrompt(agentQuery.data.system_prompt ?? "");
    setTemperature(String(agentQuery.data.temperature));
    setMaxTokens(String(agentQuery.data.max_tokens));
  }, [agentQuery.data, isEditing]);

  useEffect(() => {
    if (isEditing) return;
    if (!providerId && providers.length > 0) {
      setProviderId(providers[0].id);
    }
  }, [isEditing, providerId, providers]);

  useEffect(() => {
    if (!selectedProvider) return;
    setModelName((current) => {
      const trimmed = current.trim();
      if (!trimmed) return defaultProviderModel;
      return normalizeModelForProvider(selectedProvider.type, trimmed);
    });
  }, [defaultProviderModel, selectedProvider]);

  if (isEditing && agentQuery.isLoading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-8 w-1/3 rounded bg-muted" />
        <div className="h-6 w-2/3 rounded bg-muted" />
        <div className="h-96 rounded-2xl bg-muted" />
      </div>
    );
  }

  if (isEditing && (agentQuery.isError || !agentQuery.data)) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-sm text-muted-foreground">{t("agentDetail.notFound")}</p>
      </div>
    );
  }

  const saving = createMutation.isPending || updateMutation.isPending;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!providerId || !selectedProvider) {
      toast.error(t("agents.noConnectedProviders"));
      return;
    }

    const selectedModelName = normalizeModelForProvider(selectedProvider.type, modelName);
    if (!selectedModelName) {
      toast.error(t("agents.modelRequired"));
      return;
    }

    const payload = {
      name,
      provider_id: providerId,
      model_name: selectedModelName,
      system_prompt: systemPrompt,
      prompt_source: "manual",
      temperature: parseFloat(temperature) || 0.3,
      max_tokens: parseInt(maxTokens) || 4096,
    };

    try {
      if (isEditing && id) {
        await updateMutation.mutateAsync({ id, data: payload });
        toast.success(t("agentDetail.updated"));
        navigate(`/agents/${id}`);
        return;
      }

      const created = await createMutation.mutateAsync(payload);
      toast.success(t("agentDetail.created"));
      navigate(`/agents/${created.id}`);
    } catch {
      toast.error(isEditing ? t("agentDetail.updateFailed") : t("agentDetail.createFailed"));
    }
  }

  return (
    <div className="mx-auto max-w-7xl">
      <button
        onClick={() => navigate(isEditing && id ? `/agents/${id}` : "/agents")}
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted-foreground transition-colors hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" />
        {t("agentDetail.backToAgents")}
      </button>

      <div className="mb-6">
        <h1 className="text-2xl font-semibold tracking-tight">
          {isEditing ? t("agentDetail.editAgent") : t("agentDetail.createAgent")}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {t("agents.description")}
        </p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-6">
        <section className="rounded-2xl border border-border bg-card p-6">
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_24rem]">
            <div className="space-y-5">
              <div>
                <label className="mb-1.5 block text-sm font-medium">{t("agentDetail.nameLabel")}</label>
                <input
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  required
                  className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                  placeholder={t("agentDetail.namePlaceholder")}
                />
              </div>

              <div className="grid gap-4 md:grid-cols-2">
                <div>
                  <label className="mb-1.5 block text-sm font-medium">{t("agents.provider")}</label>
                  <select
                    value={providerId}
                    onChange={(event) => {
                      setProviderId(event.target.value);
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

                <div>
                  <label className="mb-1.5 block text-sm font-medium">{t("agents.model")}</label>
                  <input
                    value={modelName}
                    onChange={(event) => setModelName(event.target.value)}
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
                    {providerModelsQuery.isLoading ? t("agents.loadingProviderModels") : t("agents.modelManualHint")}
                  </p>
                </div>
              </div>

              <div>
                <label className="mb-1.5 block text-sm font-medium">{t("agentDetail.systemPrompt")}</label>
                <textarea
                  value={systemPrompt}
                  onChange={(event) => setSystemPrompt(event.target.value)}
                  rows={18}
                  className="w-full resize-y rounded-xl border border-border bg-transparent px-4 py-3 text-sm leading-6 focus:outline-none focus:ring-2 focus:ring-primary/20"
                  placeholder={t("agentDetail.promptPlaceholder")}
                />
              </div>
            </div>

            <div className="space-y-5">
              <div className="rounded-xl border border-border bg-muted/30 p-4">
                <h2 className="mb-3 text-sm font-medium">{t("agents.modelConfiguration")}</h2>
                <div className="space-y-4">
                  <div>
                    <label className="mb-1.5 flex items-center gap-1.5 text-sm font-medium">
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
                      onChange={(event) => setTemperature(event.target.value)}
                      className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                    />
                  </div>

                  <div>
                    <label className="mb-1.5 flex items-center gap-1.5 text-sm font-medium">
                      <span>{t("agents.maxTokens")}</span>
                      <span title={t("agents.maxTokensHint")}>
                        <CircleHelp className="h-3.5 w-3.5 text-muted-foreground" />
                      </span>
                    </label>
                    <input
                      type="number"
                      min="1"
                      value={maxTokens}
                      onChange={(event) => setMaxTokens(event.target.value)}
                      className="w-full rounded-lg border border-border bg-transparent px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary/20"
                    />
                  </div>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-muted/30 p-4">
                <h2 className="mb-2 text-sm font-medium">{t("agents.provider")}</h2>
                <p className="text-sm text-muted-foreground">
                  {selectedProvider
                    ? `${selectedProvider.name} (${selectedProvider.type})`
                    : t("agents.noConnectedProviders")}
                </p>
              </div>
            </div>
          </div>
        </section>

        <div className="flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={() => navigate(isEditing && id ? `/agents/${id}` : "/agents")}
            className="rounded-lg border border-border px-4 py-2 text-sm font-medium transition-colors hover:bg-muted"
          >
            {t("common.cancel")}
          </button>
          <button
            type="submit"
            disabled={saving || !name.trim() || !providerId || providers.length === 0}
            className={cn(
              "rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors",
              "hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
            )}
          >
            {saving ? t("common.saving") : t("common.save")}
          </button>
        </div>
      </form>
    </div>
  );
}
