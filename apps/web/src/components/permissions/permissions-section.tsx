import { useState } from "react";
import { Plus, Shield } from "lucide-react";
import { useTranslation } from "@/lib/i18n";
import type { PermissionProfileResponse } from "@/lib/api-client";
import {
  usePermissionProfiles,
  useEnablePermissionProfile,
  useDisablePermissionProfile,
} from "@/hooks/use-permission-profiles";
import { PermissionProfileCard } from "./permission-profile-card";
import { PermissionFormDialog } from "./permission-form-dialog";

export function PermissionsSection() {
  const { t } = useTranslation();
  const { data: profiles, isLoading } = usePermissionProfiles();
  const enableMutation = useEnablePermissionProfile();
  const disableMutation = useDisablePermissionProfile();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingProfile, setEditingProfile] = useState<PermissionProfileResponse | null>(null);

  const handleCreate = () => {
    setEditingProfile(null);
    setDialogOpen(true);
  };

  const handleEdit = (p: PermissionProfileResponse) => {
    setEditingProfile(p);
    setDialogOpen(true);
  };

  const handleToggle = async (p: PermissionProfileResponse) => {
    if (p.enabled) {
      await disableMutation.mutateAsync(p.id);
    } else {
      await enableMutation.mutateAsync(p.id);
    }
  };

  return (
    <div className="rounded-xl border border-border bg-card p-6">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <Shield className="h-5 w-5 text-muted-foreground" />
          <h2 className="text-base font-semibold">{t("permissions.title")}</h2>
        </div>
        <button
          onClick={handleCreate}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary text-primary-foreground px-3 py-1.5 text-xs font-medium hover:bg-primary/90 transition-colors"
        >
          <Plus className="h-3.5 w-3.5" />
          {t("permissions.create")}
        </button>
      </div>

      <p className="text-sm text-muted-foreground mb-4">{t("permissions.description")}</p>

      {isLoading ? (
        <p className="text-sm text-muted-foreground">{t("shared.loading")}</p>
      ) : !profiles?.length ? (
        <div className="text-center py-8">
          <Shield className="h-10 w-10 text-muted-foreground/40 mx-auto mb-3" />
          <p className="text-sm text-muted-foreground">{t("permissions.noProfiles")}</p>
          <p className="text-xs text-muted-foreground mt-1">{t("permissions.noProfilesHint")}</p>
        </div>
      ) : (
        <div className="grid gap-4">
          {profiles.map((p) => (
            <PermissionProfileCard
              key={p.id}
              profile={p}
              onEdit={handleEdit}
              onToggle={handleToggle}
            />
          ))}
        </div>
      )}

      <PermissionFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        profile={editingProfile}
      />
    </div>
  );
}
