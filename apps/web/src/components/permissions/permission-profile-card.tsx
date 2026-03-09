import { Edit2, Eye, EyeOff, FileText, Globe, Power, PowerOff, Terminal, Wrench } from "lucide-react";
import type { PermissionProfileResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

interface PermissionProfileCardProps {
  profile: PermissionProfileResponse;
  onEdit: (p: PermissionProfileResponse) => void;
  onToggle: (p: PermissionProfileResponse) => void;
}

const SCOPE_ICONS: Record<string, typeof Eye> = {
  none: EyeOff,
  workspace_only: Eye,
  allowed_dirs: FileText,
  artifacts_only: FileText,
};

export function PermissionProfileCard({ profile, onEdit, onToggle }: PermissionProfileCardProps) {
  const { t } = useTranslation();

  const badges = [
    {
      icon: Eye,
      label: t("permissions.fileRead"),
      value: profile.file_read_scope,
      active: profile.file_read_scope !== "none",
    },
    {
      icon: FileText,
      label: t("permissions.fileWrite"),
      value: profile.file_write_scope,
      active: profile.file_write_scope !== "none",
    },
    {
      icon: Globe,
      label: t("permissions.network"),
      value: profile.network_access_mode,
      active: profile.network_access_mode !== "denied",
    },
    {
      icon: Terminal,
      label: t("permissions.shell"),
      value: profile.shell_access ? t("permissions.allowed") : t("permissions.denied"),
      active: profile.shell_access,
    },
    {
      icon: Wrench,
      label: t("permissions.tools"),
      value: profile.tool_access_mode,
      active: profile.tool_access_mode !== "none",
    },
  ];

  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-card p-5 transition-colors",
        !profile.enabled && "opacity-60"
      )}
    >
      <div className="flex items-start justify-between mb-3">
        <div>
          <h3 className="text-sm font-semibold">{profile.name}</h3>
          {profile.description && (
            <p className="text-xs text-muted-foreground mt-0.5">{profile.description}</p>
          )}
        </div>
        <span
          className={cn(
            "text-xs px-2 py-0.5 rounded-md font-medium",
            profile.enabled
              ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400"
              : "bg-zinc-100 text-zinc-500 dark:bg-zinc-800 dark:text-zinc-400"
          )}
        >
          {profile.enabled ? t("permissions.active") : t("permissions.inactive")}
        </span>
      </div>

      <div className="flex flex-wrap gap-1.5 mb-4">
        {badges.map((badge) => {
          const Icon = badge.icon;
          return (
            <span
              key={badge.label}
              className={cn(
                "inline-flex items-center gap-1 text-xs px-2 py-1 rounded-md",
                badge.active
                  ? "bg-blue-50 text-blue-700 dark:bg-blue-950/30 dark:text-blue-400"
                  : "bg-muted text-muted-foreground"
              )}
            >
              <Icon className="h-3 w-3" />
              {badge.value}
            </span>
          );
        })}
      </div>

      {(profile.requires_approval_for_write || profile.requires_approval_for_network) && (
        <div className="flex gap-2 text-xs text-amber-600 dark:text-amber-400 mb-4">
          {profile.requires_approval_for_write && (
            <span className="bg-amber-50 dark:bg-amber-950/30 px-2 py-0.5 rounded-md">
              {t("permissions.approvalWrite")}
            </span>
          )}
          {profile.requires_approval_for_network && (
            <span className="bg-amber-50 dark:bg-amber-950/30 px-2 py-0.5 rounded-md">
              {t("permissions.approvalNetwork")}
            </span>
          )}
        </div>
      )}

      <div className="flex items-center gap-1.5 border-t border-border pt-3">
        <button
          onClick={() => onEdit(profile)}
          className="flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium text-muted-foreground hover:bg-muted transition-colors"
        >
          <Edit2 className="h-3 w-3" />
          {t("common.edit")}
        </button>
        <button
          onClick={() => onToggle(profile)}
          className={cn(
            "flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium ml-auto transition-colors",
            profile.enabled
              ? "text-red-500 hover:bg-red-500/10"
              : "text-emerald-500 hover:bg-emerald-500/10"
          )}
        >
          {profile.enabled ? (
            <>
              <PowerOff className="h-3 w-3" />
              {t("permissions.disable")}
            </>
          ) : (
            <>
              <Power className="h-3 w-3" />
              {t("permissions.enable")}
            </>
          )}
        </button>
      </div>
    </div>
  );
}
