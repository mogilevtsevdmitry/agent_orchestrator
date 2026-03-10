import { useEffect, useMemo, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type { AgentDetailResponse, UpdateAgentRequest } from "@/lib/api-client";

type PermissionGroupId = "system" | "github" | "platform";

type PermissionDefinition = {
  id: string;
  labelKey: string;
  descriptionKey: string;
  group: PermissionGroupId;
};

const PERMISSION_DEFINITIONS: PermissionDefinition[] = [
  {
    id: "system.read",
    labelKey: "agentDetail.permissionsSystemReadLabel",
    descriptionKey: "agentDetail.permissionsSystemReadDescription",
    group: "system",
  },
  {
    id: "system.edit",
    labelKey: "agentDetail.permissionsSystemEditLabel",
    descriptionKey: "agentDetail.permissionsSystemEditDescription",
    group: "system",
  },
  {
    id: "system.file_read",
    labelKey: "agentDetail.permissionsSystemFileReadLabel",
    descriptionKey: "agentDetail.permissionsSystemFileReadDescription",
    group: "system",
  },
  {
    id: "system.file_write",
    labelKey: "agentDetail.permissionsSystemFileWriteLabel",
    descriptionKey: "agentDetail.permissionsSystemFileWriteDescription",
    group: "system",
  },
  {
    id: "system.network",
    labelKey: "agentDetail.permissionsSystemNetworkLabel",
    descriptionKey: "agentDetail.permissionsSystemNetworkDescription",
    group: "system",
  },
  {
    id: "system.shell",
    labelKey: "agentDetail.permissionsSystemShellLabel",
    descriptionKey: "agentDetail.permissionsSystemShellDescription",
    group: "system",
  },
  {
    id: "system.tools",
    labelKey: "agentDetail.permissionsSystemToolsLabel",
    descriptionKey: "agentDetail.permissionsSystemToolsDescription",
    group: "system",
  },
  {
    id: "system.approval_write",
    labelKey: "agentDetail.permissionsSystemApprovalWriteLabel",
    descriptionKey: "agentDetail.permissionsSystemApprovalWriteDescription",
    group: "system",
  },
  {
    id: "system.approval_network",
    labelKey: "agentDetail.permissionsSystemApprovalNetworkLabel",
    descriptionKey: "agentDetail.permissionsSystemApprovalNetworkDescription",
    group: "system",
  },
  {
    id: "github.repo.read",
    labelKey: "agentDetail.permissionsGithubRepoReadLabel",
    descriptionKey: "agentDetail.permissionsGithubRepoReadDescription",
    group: "github",
  },
  {
    id: "github.pr.create",
    labelKey: "agentDetail.permissionsGithubPrCreateLabel",
    descriptionKey: "agentDetail.permissionsGithubPrCreateDescription",
    group: "github",
  },
  {
    id: "github.pr.comment",
    labelKey: "agentDetail.permissionsGithubPrCommentLabel",
    descriptionKey: "agentDetail.permissionsGithubPrCommentDescription",
    group: "github",
  },
  {
    id: "github.repo.create",
    labelKey: "agentDetail.permissionsGithubRepoCreateLabel",
    descriptionKey: "agentDetail.permissionsGithubRepoCreateDescription",
    group: "github",
  },
  {
    id: "github.workflow.run",
    labelKey: "agentDetail.permissionsGithubWorkflowRunLabel",
    descriptionKey: "agentDetail.permissionsGithubWorkflowRunDescription",
    group: "github",
  },
  {
    id: "platform.runs.view",
    labelKey: "agentDetail.permissionsPlatformRunsViewLabel",
    descriptionKey: "agentDetail.permissionsPlatformRunsViewDescription",
    group: "platform",
  },
  {
    id: "platform.logs.view",
    labelKey: "agentDetail.permissionsPlatformLogsViewLabel",
    descriptionKey: "agentDetail.permissionsPlatformLogsViewDescription",
    group: "platform",
  },
  {
    id: "platform.artifacts.view",
    labelKey: "agentDetail.permissionsPlatformArtifactsViewLabel",
    descriptionKey: "agentDetail.permissionsPlatformArtifactsViewDescription",
    group: "platform",
  },
  {
    id: "platform.approvals.handle",
    labelKey: "agentDetail.permissionsPlatformApprovalsHandleLabel",
    descriptionKey: "agentDetail.permissionsPlatformApprovalsHandleDescription",
    group: "platform",
  },
];

const GROUP_ORDER: PermissionGroupId[] = ["system", "github", "platform"];

type AgentPermissionsPanelProps = {
  agent: AgentDetailResponse;
  saving: boolean;
  onUpdate: (data: UpdateAgentRequest) => Promise<unknown>;
};

export function AgentPermissionsPanel({ agent, saving, onUpdate }: AgentPermissionsPanelProps) {
  const { t } = useTranslation();
  const [grants, setGrants] = useState<string[]>(agent.tool_grants ?? []);

  useEffect(() => {
    setGrants(agent.tool_grants ?? []);
  }, [agent.id, agent.tool_grants]);

  const grantsSet = useMemo(() => new Set(grants), [grants]);
  const knownGrantIds = useMemo(() => new Set(PERMISSION_DEFINITIONS.map((item) => item.id)), []);
  const customGrantIds = useMemo(
    () => [...new Set(grants.filter((grant) => !knownGrantIds.has(grant)))].sort(),
    [grants, knownGrantIds]
  );

  const groupedDefinitions = useMemo(() => {
    const byGroup: Record<PermissionGroupId, PermissionDefinition[]> = {
      system: [],
      github: [],
      platform: [],
    };
    for (const item of PERMISSION_DEFINITIONS) {
      byGroup[item.group].push(item);
    }
    return byGroup;
  }, []);

  const persistGrants = async (next: string[], previous: string[]) => {
    setGrants(next);
    try {
      await onUpdate({ tool_grants: next });
    } catch {
      setGrants(previous);
      toast.error(t("agentDetail.permissionsSaveFailed"));
    }
  };

  const toggleGrant = async (permissionId: string) => {
    if (saving) return;
    const previous = grants;
    const next = grantsSet.has(permissionId)
      ? grants.filter((grant) => grant !== permissionId)
      : [...grants, permissionId];
    await persistGrants(next, previous);
  };

  return (
    <div className="rounded-xl border border-border bg-card p-5">
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <h3 className="text-sm font-medium">{t("agentDetail.permissionsTitle")}</h3>
          <p className="text-xs text-muted-foreground mt-1">
            {t("agentDetail.permissionsDescription")}
          </p>
        </div>
        <div className="rounded-full border border-border px-2 py-0.5 text-xs text-muted-foreground">
          {saving ? t("common.saving") : t("agentDetail.permissionsAutoSaved")}
        </div>
      </div>

      {agent.permission_profile_id && (
        <div className="mb-4 rounded-lg border border-border bg-muted/30 p-3">
          <div className="flex items-center gap-2 text-xs font-medium text-foreground">
            <ShieldCheck className="h-3.5 w-3.5" />
            {t("agentDetail.permissionsAssignedProfile")}
          </div>
          <p className="mt-1 text-xs font-mono">{agent.permission_profile_id}</p>
          <p className="mt-2 text-xs text-muted-foreground">
            {t("agentDetail.permissionsProfileAssignedHint")}
          </p>
        </div>
      )}

      <div className="space-y-4">
        {GROUP_ORDER.map((groupId) => (
          <section key={groupId} className="rounded-lg border border-border p-3">
            <h4 className="text-sm font-semibold mb-2">
              {t(
                groupId === "system"
                  ? "agentDetail.permissionsGroupSystem"
                  : groupId === "github"
                    ? "agentDetail.permissionsGroupGithub"
                    : "agentDetail.permissionsGroupPlatform"
              )}
            </h4>
            <div className="space-y-2">
              {groupedDefinitions[groupId].map((item) => {
                const enabled = grantsSet.has(item.id);
                return (
                  <PermissionToggleRow
                    key={item.id}
                    label={t(item.labelKey)}
                    description={t(item.descriptionKey)}
                    enabled={enabled}
                    disabled={saving}
                    onToggle={() => void toggleGrant(item.id)}
                  />
                );
              })}
            </div>
          </section>
        ))}

        {customGrantIds.length > 0 && (
          <section className="rounded-lg border border-border p-3">
            <h4 className="text-sm font-semibold mb-2">{t("agentDetail.permissionsGroupCustom")}</h4>
            <p className="text-xs text-muted-foreground mb-2">
              {t("agentDetail.permissionsCustomHint")}
            </p>
            <div className="space-y-2">
              {customGrantIds.map((grantId) => (
                <PermissionToggleRow
                  key={grantId}
                  label={grantId}
                  description={t("agentDetail.permissionsCustomDescription")}
                  enabled
                  disabled={saving}
                  onToggle={() => void toggleGrant(grantId)}
                />
              ))}
            </div>
          </section>
        )}
      </div>
    </div>
  );
}

function PermissionToggleRow({
  label,
  description,
  enabled,
  disabled,
  onToggle,
}: {
  label: string;
  description: string;
  enabled: boolean;
  disabled: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      disabled={disabled}
      className={cn(
        "w-full rounded-lg border px-3 py-2 text-left transition-colors",
        enabled
          ? "border-primary/40 bg-primary/5"
          : "border-border bg-background hover:bg-muted/40",
        disabled && "opacity-60 cursor-not-allowed"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium">{label}</p>
          <p className="text-xs text-muted-foreground mt-0.5">{description}</p>
        </div>
        <span
          className={cn(
            "relative mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full transition-colors",
            enabled ? "bg-primary" : "bg-muted-foreground/40"
          )}
        >
          <span
            className={cn(
              "inline-block h-4 w-4 transform rounded-full bg-white transition-transform",
              enabled ? "translate-x-4" : "translate-x-0.5"
            )}
          />
        </span>
      </div>
    </button>
  );
}
