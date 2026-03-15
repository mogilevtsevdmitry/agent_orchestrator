import { useState, useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X, ChevronLeft } from "lucide-react";
import type { ProviderResponse } from "@/lib/api-client";
import { useCreateProvider, useUpdateProvider } from "@/hooks/use-providers";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface ProviderFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  provider?: ProviderResponse | null;
}

const PROVIDER_TYPES = ["openai", "anthropic", "openrouter", "ollama", "claude_cli", "custom"];
const AUTH_MODES = ["api_key", "none", "oauth"];

interface ProviderPreset {
  name: string;
  type: string;
  base_url: string;
  auth_mode: string;
  api_key_ref: string;
  default_model_name: string;
  description: string;
}

const PROVIDER_PRESETS: Record<string, ProviderPreset> = {
  openai: {
    name: "OpenAI",
    type: "openai",
    base_url: "https://api.openai.com/v1",
    auth_mode: "api_key",
    api_key_ref: "OPENAI_API_KEY",
    default_model_name: "gpt-4o-mini",
    description: "GPT-4o, GPT-4o-mini, o1, o3",
  },
  anthropic: {
    name: "Anthropic",
    type: "anthropic",
    base_url: "https://api.anthropic.com",
    auth_mode: "api_key",
    api_key_ref: "ANTHROPIC_API_KEY",
    default_model_name: "claude-3-5-haiku-latest",
    description: "Claude Opus, Sonnet, Haiku",
  },
  openrouter: {
    name: "OpenRouter",
    type: "openrouter",
    base_url: "https://openrouter.ai/api/v1",
    auth_mode: "api_key",
    api_key_ref: "OPENROUTER_API_KEY",
    default_model_name: "",
    description: "Multi-provider gateway",
  },
  ollama: {
    name: "Ollama",
    type: "ollama",
    base_url: "http://localhost:11434",
    auth_mode: "none",
    api_key_ref: "",
    default_model_name: "llama3.1",
    description: "Local models (Llama, Mistral, etc.)",
  },
  claude_cli: {
    name: "Claude CLI",
    type: "claude_cli",
    base_url: "",
    auth_mode: "none",
    api_key_ref: "",
    default_model_name: "sonnet",
    description: "Claude via CLI (claude setup-token)",
  },
  custom: {
    name: "",
    type: "custom",
    base_url: "",
    auth_mode: "api_key",
    api_key_ref: "",
    default_model_name: "",
    description: "Any OpenAI-compatible API",
  },
};

export function ProviderFormDialog({ open, onOpenChange, provider }: ProviderFormDialogProps) {
  const { t } = useTranslation();
  const createMutation = useCreateProvider();
  const updateMutation = useUpdateProvider();
  const isEdit = !!provider;

  const [selectedPreset, setSelectedPreset] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [type, setType] = useState("openai");
  const [baseUrl, setBaseUrl] = useState("");
  const [authMode, setAuthMode] = useState("api_key");
  const [apiKey, setApiKey] = useState("");
  const [apiKeyRef, setApiKeyRef] = useState("");
  const [defaultModelName, setDefaultModelName] = useState("");

  useEffect(() => {
    if (provider) {
      setName(provider.name);
      setType(provider.type);
      setBaseUrl(provider.base_url);
      setAuthMode(provider.auth_mode);
      setApiKey("");
      setApiKeyRef(provider.api_key_ref);
      setDefaultModelName(provider.default_model_name);
      setSelectedPreset(null);
    } else {
      setName("");
      setType("openai");
      setBaseUrl("");
      setAuthMode("api_key");
      setApiKey("");
      setApiKeyRef("");
      setDefaultModelName("");
      setSelectedPreset(null);
    }
  }, [provider, open]);

  const applyPreset = (key: string) => {
    const preset = PROVIDER_PRESETS[key];
    setSelectedPreset(key);
    setName(preset.name);
    setType(preset.type);
    setBaseUrl(preset.base_url);
    setAuthMode(preset.auth_mode);
    setApiKey("");
    setApiKeyRef(preset.api_key_ref);
    setDefaultModelName(preset.default_model_name);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isEdit && provider) {
      const data: {
        name: string;
        type: string;
        base_url: string;
        auth_mode: string;
        api_key_ref: string;
        default_model_name: string;
        api_key?: string;
      } = { name, type, base_url: baseUrl, auth_mode: authMode, api_key_ref: apiKeyRef, default_model_name: defaultModelName.trim() };
      if (apiKey.trim()) {
        data.api_key = apiKey;
      }
      await updateMutation.mutateAsync({
        id: provider.id,
        data,
      });
    } else {
      await createMutation.mutateAsync({
        name,
        type,
        base_url: baseUrl,
        auth_mode: authMode,
        api_key: apiKey,
        api_key_ref: apiKeyRef,
        default_model_name: defaultModelName.trim(),
      });
    }
    onOpenChange(false);
  };

  const isPending = createMutation.isPending || updateMutation.isPending;
  const showPresetSelection = !isEdit && selectedPreset === null;
  const isKnownPreset = selectedPreset !== null && selectedPreset !== "custom";

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-md rounded-xl border border-border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
          <Dialog.Title className="text-lg font-semibold mb-1">
            {isEdit ? t("providers.editProvider") : showPresetSelection ? t("providers.selectProvider") : t("providers.createProvider")}
          </Dialog.Title>
          {showPresetSelection && (
            <p className="text-sm text-muted-foreground mb-4">{t("providers.selectProviderDescription")}</p>
          )}
          <Dialog.Close className="absolute right-4 top-4 rounded-sm opacity-70 hover:opacity-100 transition-opacity">
            <X className="h-4 w-4" />
          </Dialog.Close>

          {/* Step 1: Preset selection (create mode only) */}
          {showPresetSelection && (
            <div className="grid grid-cols-2 gap-3 mt-4">
              {Object.entries(PROVIDER_PRESETS).map(([key, preset]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => applyPreset(key)}
                  className={cn(
                    "rounded-xl border border-border p-4 text-left transition-colors",
                    "hover:border-primary/50 hover:bg-muted/50",
                    key === "custom" && "col-span-2"
                  )}
                >
                  <div className="font-medium text-sm">{preset.name || t("providers.presetCustom")}</div>
                  <div className="text-xs text-muted-foreground mt-1">
                    {key === "custom" ? t("providers.descCustom") : preset.description}
                  </div>
                </button>
              ))}
            </div>
          )}

          {/* Step 2: Known provider — simplified form */}
          {!showPresetSelection && isKnownPreset && (
            <form onSubmit={handleSubmit} className="space-y-4 mt-3">
              <button
                type="button"
                onClick={() => setSelectedPreset(null)}
                className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
                {t("providers.changeProvider")}
              </button>

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.name")}</label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder={t("providers.namePlaceholder")}
                />
              </div>

              <div className="rounded-lg bg-muted/50 border border-border/50 p-3 space-y-2">
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">{t("providers.type")}</span>
                  <span className="font-medium">{type}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">{t("providers.baseUrl")}</span>
                  <span className="font-mono truncate ml-4 max-w-[200px]">{baseUrl}</span>
                </div>
                <div className="flex justify-between text-xs">
                  <span className="text-muted-foreground">{t("providers.authMode")}</span>
                  <span>{authMode === "api_key" ? "API Key" : authMode === "none" ? "None" : "OAuth"}</span>
                </div>
              </div>

              {authMode === "api_key" && (
                <>
                  <div>
                    <label className="text-sm font-medium mb-1 block">{t("providers.apiKey")}</label>
                    <input
                      type="password"
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                      placeholder={isEdit ? "••••••••" : "sk-..."}
                    />
                    <p className="text-xs text-muted-foreground mt-1">
                      {isEdit && provider?.has_api_key
                        ? t("providers.apiKeySavedHint")
                        : t("providers.apiKeyHint")}
                    </p>
                  </div>
                  <div>
                    <label className="text-sm font-medium mb-1 block">{t("providers.apiKeyRef")}</label>
                    <input
                      type="text"
                      value={apiKeyRef}
                      onChange={(e) => setApiKeyRef(e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                      placeholder="OPENAI_API_KEY"
                    />
                    <p className="text-xs text-muted-foreground mt-1">{t("providers.apiKeyRefHint")}</p>
                  </div>
                </>
              )}

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.defaultModelName")}</label>
                <input
                  type="text"
                  value={defaultModelName}
                  onChange={(e) => setDefaultModelName(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder={t("providers.defaultModelPlaceholder")}
                />
                <p className="text-xs text-muted-foreground mt-1">{t("providers.defaultModelHint")}</p>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => onOpenChange(false)}
                  className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
                >
                  {t("common.cancel")}
                </button>
                <button
                  type="submit"
                  disabled={isPending || !name.trim()}
                  className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
                >
                  {isPending ? t("common.saving") : t("common.create")}
                </button>
              </div>
            </form>
          )}

          {/* Full form: edit mode OR custom preset OR custom step 2 */}
          {(isEdit || selectedPreset === "custom") && (
            <form onSubmit={handleSubmit} className="space-y-4 mt-3">
              {selectedPreset === "custom" && (
                <button
                  type="button"
                  onClick={() => setSelectedPreset(null)}
                  className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground transition-colors"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  {t("providers.changeProvider")}
                </button>
              )}

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.name")}</label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder={t("providers.namePlaceholder")}
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.type")}</label>
                <select
                  value={type}
                  onChange={(e) => setType(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  {PROVIDER_TYPES.map((pt) => (
                    <option key={pt} value={pt}>
                      {pt.charAt(0).toUpperCase() + pt.slice(1)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.baseUrl")}</label>
                <input
                  type="text"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder="https://api.openai.com/v1"
                />
              </div>

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.authMode")}</label>
                <select
                  value={authMode}
                  onChange={(e) => setAuthMode(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
                >
                  {AUTH_MODES.map((am) => (
                    <option key={am} value={am}>
                      {am === "api_key" ? "API Key" : am === "none" ? "None" : "OAuth"}
                    </option>
                  ))}
                </select>
              </div>

              {authMode === "api_key" && (
                <>
                  <div>
                    <label className="text-sm font-medium mb-1 block">{t("providers.apiKey")}</label>
                    <input
                      type="password"
                      value={apiKey}
                      onChange={(e) => setApiKey(e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                      placeholder={isEdit ? "••••••••" : "sk-..."}
                    />
                    <p className="text-xs text-muted-foreground mt-1">
                      {isEdit && provider?.has_api_key
                        ? t("providers.apiKeySavedHint")
                        : t("providers.apiKeyHint")}
                    </p>
                  </div>

                  <div>
                    <label className="text-sm font-medium mb-1 block">{t("providers.apiKeyRef")}</label>
                    <input
                      type="text"
                      value={apiKeyRef}
                      onChange={(e) => setApiKeyRef(e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                      placeholder="OPENAI_API_KEY"
                    />
                    <p className="text-xs text-muted-foreground mt-1">{t("providers.apiKeyRefHint")}</p>
                  </div>
                </>
              )}

              <div>
                <label className="text-sm font-medium mb-1 block">{t("providers.defaultModelName")}</label>
                <input
                  type="text"
                  value={defaultModelName}
                  onChange={(e) => setDefaultModelName(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                  placeholder={t("providers.defaultModelPlaceholder")}
                />
                <p className="text-xs text-muted-foreground mt-1">{t("providers.defaultModelHint")}</p>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => onOpenChange(false)}
                  className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
                >
                  {t("common.cancel")}
                </button>
                <button
                  type="submit"
                  disabled={isPending || !name.trim()}
                  className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
                >
                  {isPending ? t("common.saving") : isEdit ? t("common.save") : t("common.create")}
                </button>
              </div>
            </form>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
