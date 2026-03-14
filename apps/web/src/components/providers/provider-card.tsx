import { Activity, Edit2, Power, PowerOff, Star, Trash2, Zap } from "lucide-react";
import type { ProviderResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface ProviderCardProps {
  provider: ProviderResponse;
  onEdit: (p: ProviderResponse) => void;
  onToggle: (p: ProviderResponse) => void;
  onSetDefault: (p: ProviderResponse) => void;
  onTest: (p: ProviderResponse) => void;
  onDelete: (p: ProviderResponse) => void;
}

const PROVIDER_TYPE_LABELS: Record<string, string> = {
  openai: "OpenAI",
  anthropic: "Anthropic",
  openrouter: "OpenRouter",
  ollama: "Ollama",
  custom: "Custom",
};

const HEALTH_STYLES: Record<string, string> = {
  healthy: "bg-emerald-500",
  unhealthy: "bg-red-500",
  unknown: "bg-zinc-400",
};

export function ProviderCard({ provider, onEdit, onToggle, onSetDefault, onTest, onDelete }: ProviderCardProps) {
  const { t } = useTranslation();

  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-card p-5 transition-colors",
        !provider.enabled && "opacity-60"
      )}
    >
      <div className="flex items-start justify-between mb-3">
        <div className="flex items-center gap-2">
          <span
            className={cn("h-2.5 w-2.5 rounded-full flex-shrink-0", HEALTH_STYLES[provider.health_status] || HEALTH_STYLES.unknown)}
          />
          <h3 className="text-sm font-semibold">{provider.name}</h3>
          {provider.is_default && (
            <span className="flex items-center gap-1 text-xs text-amber-500 font-medium">
              <Star className="h-3 w-3" />
              {t("providers.default")}
            </span>
          )}
        </div>
        <span className="text-xs text-muted-foreground bg-muted px-2 py-0.5 rounded-md font-medium">
          {PROVIDER_TYPE_LABELS[provider.type] || provider.type}
        </span>
      </div>

      {provider.base_url && (
        <p className="text-xs text-muted-foreground mb-2 font-mono truncate">{provider.base_url}</p>
      )}

      <div className="flex items-center gap-2 text-xs text-muted-foreground mb-4">
        <span>{t("providers.auth")}: {provider.auth_mode}</span>
        {provider.has_api_key && (
          <>
            <span className="text-border">·</span>
            <span>{t("providers.apiKeyStored")}</span>
          </>
        )}
        {provider.api_key_ref && (
          <>
            <span className="text-border">·</span>
            <span className="font-mono">{provider.api_key_ref}</span>
          </>
        )}
      </div>

      {provider.default_model_name && (
        <div className="mb-4 text-xs text-muted-foreground">
          <span>{t("providers.defaultModelName")}: </span>
          <span className="font-mono break-all">{provider.default_model_name}</span>
        </div>
      )}

      <div className="border-t border-border pt-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            onClick={() => onEdit(provider)}
            className="inline-flex flex-shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
          >
            <Edit2 className="h-3 w-3" />
            {t("common.edit")}
          </button>
          <button
            onClick={() => onTest(provider)}
            className="inline-flex flex-shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
          >
            <Activity className="h-3 w-3" />
            {t("providers.test")}
          </button>
          {!provider.is_default && provider.enabled && (
            <button
              onClick={() => onSetDefault(provider)}
              className="inline-flex flex-shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
            >
              <Zap className="h-3 w-3" />
              {t("providers.setDefault")}
            </button>
          )}
          <div className="ml-auto flex flex-wrap justify-end gap-1.5">
            <button
              onClick={() => onToggle(provider)}
              className={cn(
                "inline-flex flex-shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-colors",
                provider.enabled
                  ? "text-red-500 hover:bg-red-500/10"
                  : "text-emerald-500 hover:bg-emerald-500/10"
              )}
            >
              {provider.enabled ? (
                <>
                  <PowerOff className="h-3 w-3" />
                  {t("providers.disable")}
                </>
              ) : (
                <>
                  <Power className="h-3 w-3" />
                  {t("providers.enable")}
                </>
              )}
            </button>
            <button
              onClick={() => onDelete(provider)}
              className="inline-flex flex-shrink-0 items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-red-500 hover:bg-red-500/10 transition-colors"
            >
              <Trash2 className="h-3 w-3" />
              {t("providers.delete")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
