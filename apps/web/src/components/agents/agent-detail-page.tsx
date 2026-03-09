import { useParams, useNavigate } from "react-router-dom";
import * as Tabs from "@radix-ui/react-tabs";
import { ArrowLeft, Bot, Pencil, Power, PowerOff } from "lucide-react";
import { toast } from "sonner";
import { useState } from "react";
import { useAgent, useEnableAgent, useDisableAgent, useUpdateAgent } from "@/hooks/use-agents";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import { AgentEditFormDialog } from "./agent-edit-form-dialog";

const TAB_KEYS = ["overview", "prompt", "model", "permissions"] as const;

export function AgentDetailPage() {
  const { t } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const agentQuery = useAgent(id ?? "");
  const enableMutation = useEnableAgent();
  const disableMutation = useDisableAgent();
  const updateMutation = useUpdateAgent();
  const [editOpen, setEditOpen] = useState(false);

  if (agentQuery.isLoading) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-8 bg-muted rounded w-1/3" />
        <div className="h-6 bg-muted rounded w-2/3" />
        <div className="h-4 bg-muted rounded w-1/4" />
      </div>
    );
  }

  if (agentQuery.isError || !agentQuery.data) {
    return (
      <div className="rounded-xl border border-border bg-card p-8 text-center">
        <p className="text-sm text-muted-foreground">{t("agentDetail.notFound")}</p>
      </div>
    );
  }

  const agent = agentQuery.data;

  const handleToggle = async () => {
    try {
      if (agent.enabled) {
        await disableMutation.mutateAsync(agent.id);
        toast.success(t("agentDetail.disabled"));
      } else {
        await enableMutation.mutateAsync(agent.id);
        toast.success(t("agentDetail.enabled"));
      }
    } catch {
      toast.error(t("agentDetail.toggleFailed"));
    }
  };

  const handlePromptSave = async (prompt: string) => {
    try {
      await updateMutation.mutateAsync({ id: agent.id, data: { system_prompt: prompt } });
      toast.success(t("agentDetail.promptSaved"));
    } catch {
      toast.error(t("agentDetail.promptSaveFailed"));
    }
  };

  return (
    <div>
      {/* Header */}
      <div className="mb-6">
        <button
          onClick={() => navigate("/agents")}
          className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground mb-4 transition-colors"
        >
          <ArrowLeft className="h-4 w-4" />
          {t("agentDetail.backToAgents")}
        </button>

        <div className="flex items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary/10">
              <Bot className="h-5 w-5 text-primary" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl font-bold">{agent.name}</h1>
                <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                  v{agent.version}
                </span>
                <span
                  className={cn(
                    "rounded-full px-2 py-0.5 text-xs font-medium",
                    agent.enabled
                      ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                      : "bg-red-500/10 text-red-600 dark:text-red-400"
                  )}
                >
                  {agent.enabled ? t("agentDetail.active") : t("agentDetail.inactive")}
                </span>
              </div>
              {agent.role && (
                <p className="text-sm text-muted-foreground mt-0.5">{agent.role}</p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={handleToggle}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
                agent.enabled
                  ? "bg-red-500/10 text-red-600 hover:bg-red-500/20 dark:text-red-400"
                  : "bg-emerald-500/10 text-emerald-600 hover:bg-emerald-500/20 dark:text-emerald-400"
              )}
            >
              {agent.enabled ? <PowerOff className="h-3.5 w-3.5" /> : <Power className="h-3.5 w-3.5" />}
              {agent.enabled ? t("agentDetail.disable") : t("agentDetail.enable")}
            </button>
            <button
              onClick={() => setEditOpen(true)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary text-primary-foreground px-3 py-1.5 text-sm font-medium hover:bg-primary/90 transition-colors"
            >
              <Pencil className="h-3.5 w-3.5" />
              {t("common.edit")}
            </button>
          </div>
        </div>

        {agent.description && (
          <p className="text-sm text-muted-foreground mt-3 max-w-2xl">{agent.description}</p>
        )}
      </div>

      {/* Tabs */}
      <Tabs.Root defaultValue="overview">
        <Tabs.List className="flex border-b border-border mb-6">
          {TAB_KEYS.map((tab) => (
            <Tabs.Trigger
              key={tab}
              value={tab}
              className={cn(
                "px-4 py-2 text-sm font-medium transition-colors border-b-2 -mb-px",
                "text-muted-foreground border-transparent",
                "hover:text-foreground",
                "data-[state=active]:text-foreground data-[state=active]:border-primary"
              )}
            >
              {t(`agentDetail.tab_${tab}`)}
            </Tabs.Trigger>
          ))}
        </Tabs.List>

        {/* Overview Tab */}
        <Tabs.Content value="overview">
          <div className="grid gap-4 md:grid-cols-2">
            {/* Stats */}
            <div className="rounded-xl border border-border bg-card p-5">
              <h3 className="text-sm font-medium mb-3">{t("agentDetail.stats")}</h3>
              <dl className="grid grid-cols-2 gap-3">
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agentDetail.totalRuns")}</dt>
                  <dd className="text-lg font-semibold">{agent.total_runs}</dd>
                </div>
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agentDetail.qualityScore")}</dt>
                  <dd className="text-lg font-semibold">{agent.quality_score.toFixed(1)}</dd>
                </div>
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agentDetail.avgCost")}</dt>
                  <dd className="text-lg font-semibold">${agent.avg_cost.toFixed(4)}</dd>
                </div>
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agentDetail.avgLatency")}</dt>
                  <dd className="text-lg font-semibold">{agent.avg_latency.toFixed(0)}ms</dd>
                </div>
              </dl>
            </div>

            {/* Info */}
            <div className="rounded-xl border border-border bg-card p-5">
              <h3 className="text-sm font-medium mb-3">{t("agentDetail.info")}</h3>
              <dl className="space-y-3">
                <div>
                  <dt className="text-xs text-muted-foreground">{t("agentDetail.promptSource")}</dt>
                  <dd className="text-sm font-medium mt-0.5">{agent.prompt_source}</dd>
                </div>
                {agent.working_directory && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("agentDetail.workingDir")}</dt>
                    <dd className="text-sm font-mono mt-0.5 truncate">{agent.working_directory}</dd>
                  </div>
                )}
                {agent.workspace_id && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("agentDetail.workspace")}</dt>
                    <dd className="text-sm font-mono mt-0.5 truncate">{agent.workspace_id}</dd>
                  </div>
                )}
                {agent.provider_id && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("agentDetail.provider")}</dt>
                    <dd className="text-sm font-mono mt-0.5 truncate">{agent.provider_id}</dd>
                  </div>
                )}
                {agent.permission_profile_id && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("agentDetail.permissionProfile")}</dt>
                    <dd className="text-sm font-mono mt-0.5 truncate">{agent.permission_profile_id}</dd>
                  </div>
                )}
              </dl>
            </div>

            {/* Tags */}
            {agent.tags_json.length > 0 && (
              <div className="rounded-xl border border-border bg-card p-5">
                <h3 className="text-sm font-medium mb-3">{t("agentDetail.tags")}</h3>
                <div className="flex flex-wrap gap-1.5">
                  {agent.tags_json.map((tag) => (
                    <span key={tag} className="rounded-full bg-primary/10 text-primary px-2.5 py-0.5 text-xs font-medium">
                      {tag}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {/* Capabilities */}
            {agent.capabilities.length > 0 && (
              <div className="rounded-xl border border-border bg-card p-5">
                <h3 className="text-sm font-medium mb-3">{t("agents.capabilities")}</h3>
                <div className="flex flex-wrap gap-1.5">
                  {agent.capabilities.map((cap) => (
                    <span key={cap} className="rounded-full bg-muted text-muted-foreground px-2.5 py-0.5 text-xs font-medium">
                      {cap}
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </Tabs.Content>

        {/* Prompt Tab */}
        <Tabs.Content value="prompt">
          <PromptEditor
            value={agent.system_prompt}
            source={agent.prompt_source}
            onSave={handlePromptSave}
            saving={updateMutation.isPending}
          />
        </Tabs.Content>

        {/* Model Tab */}
        <Tabs.Content value="model">
          <div className="rounded-xl border border-border bg-card p-5 max-w-xl">
            <h3 className="text-sm font-medium mb-4">{t("agents.modelConfiguration")}</h3>
            <dl className="space-y-4">
              <div className="rounded-lg bg-muted p-3">
                <dt className="text-xs text-muted-foreground mb-1">{t("agents.model")}</dt>
                <dd className="text-sm font-mono font-medium">{agent.model_name || "—"}</dd>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agents.temperature")}</dt>
                  <dd className="text-sm font-mono font-medium">{agent.temperature}</dd>
                </div>
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agents.maxTokens")}</dt>
                  <dd className="text-sm font-mono font-medium">{agent.max_tokens.toLocaleString()}</dd>
                </div>
              </div>
              {agent.provider_id && (
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agentDetail.provider")}</dt>
                  <dd className="text-sm font-mono font-medium truncate">{agent.provider_id}</dd>
                </div>
              )}
            </dl>
          </div>
        </Tabs.Content>

        {/* Permissions Tab */}
        <Tabs.Content value="permissions">
          <div className="rounded-xl border border-border bg-card p-5 max-w-xl">
            <h3 className="text-sm font-medium mb-4">{t("agentDetail.tab_permissions")}</h3>
            {agent.permission_profile_id ? (
              <div className="rounded-lg bg-muted p-4">
                <dt className="text-xs text-muted-foreground mb-1">{t("agentDetail.assignedProfile")}</dt>
                <dd className="text-sm font-mono font-medium">{agent.permission_profile_id}</dd>
                <p className="text-xs text-muted-foreground mt-2">
                  {t("agentDetail.profileHint")}
                </p>
              </div>
            ) : (
              <div className="rounded-lg border border-dashed border-border p-4 text-center">
                <p className="text-sm text-muted-foreground">{t("agentDetail.noProfile")}</p>
                <p className="text-xs text-muted-foreground mt-1">{t("agentDetail.noProfileHint")}</p>
              </div>
            )}
          </div>
        </Tabs.Content>
      </Tabs.Root>

      <AgentEditFormDialog
        open={editOpen}
        onOpenChange={setEditOpen}
        agent={agent}
      />
    </div>
  );
}

/* ── Prompt Editor ─────────────────────────────── */

function PromptEditor({
  value,
  source,
  onSave,
  saving,
}: {
  value: string;
  source: string;
  onSave: (prompt: string) => void;
  saving: boolean;
}) {
  const { t } = useTranslation();
  const [draft, setDraft] = useState(value);
  const dirty = draft !== value;

  return (
    <div className="max-w-2xl">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-medium">{t("agentDetail.systemPrompt")}</h3>
          <span className="rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
            {source}
          </span>
        </div>
        {dirty && (
          <div className="flex items-center gap-2">
            <button
              onClick={() => setDraft(value)}
              className="text-xs text-muted-foreground hover:text-foreground transition-colors"
            >
              {t("agentDetail.resetPrompt")}
            </button>
            <button
              onClick={() => onSave(draft)}
              disabled={saving}
              className="rounded-lg bg-primary text-primary-foreground px-3 py-1 text-xs font-medium hover:bg-primary/90 disabled:opacity-50 transition-colors"
            >
              {saving ? t("common.saving") : t("common.save")}
            </button>
          </div>
        )}
      </div>
      <textarea
        value={draft}
        onChange={(e) => setDraft(e.target.value)}
        rows={16}
        className="w-full rounded-lg border border-border bg-muted/50 p-4 text-sm font-mono resize-y focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary"
        placeholder={t("agentDetail.promptPlaceholder")}
      />
    </div>
  );
}
