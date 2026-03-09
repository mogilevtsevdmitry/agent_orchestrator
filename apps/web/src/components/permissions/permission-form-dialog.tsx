import { useState, useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { PermissionProfileResponse } from "@/lib/api-client";
import { useCreatePermissionProfile, useUpdatePermissionProfile } from "@/hooks/use-permission-profiles";
import { useTranslation } from "@/lib/i18n";

interface PermissionFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  profile?: PermissionProfileResponse | null;
}

const FILE_READ_SCOPES = ["none", "workspace_only", "allowed_dirs"];
const FILE_WRITE_SCOPES = ["none", "artifacts_only", "allowed_dirs"];
const NETWORK_MODES = ["denied", "whitelist_only"];
const TOOL_MODES = ["none", "whitelist_only"];

export function PermissionFormDialog({ open, onOpenChange, profile }: PermissionFormDialogProps) {
  const { t } = useTranslation();
  const createMutation = useCreatePermissionProfile();
  const updateMutation = useUpdatePermissionProfile();
  const isEdit = !!profile;

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [fileReadScope, setFileReadScope] = useState("workspace_only");
  const [fileWriteScope, setFileWriteScope] = useState("none");
  const [allowedDirs, setAllowedDirs] = useState("");
  const [networkAccessMode, setNetworkAccessMode] = useState("denied");
  const [allowedDomains, setAllowedDomains] = useState("");
  const [shellAccess, setShellAccess] = useState(false);
  const [toolAccessMode, setToolAccessMode] = useState("none");
  const [allowedTools, setAllowedTools] = useState("");
  const [approvalWrite, setApprovalWrite] = useState(false);
  const [approvalNetwork, setApprovalNetwork] = useState(false);

  useEffect(() => {
    if (profile) {
      setName(profile.name);
      setDescription(profile.description);
      setFileReadScope(profile.file_read_scope);
      setFileWriteScope(profile.file_write_scope);
      setAllowedDirs(profile.allowed_directories_json.join("\n"));
      setNetworkAccessMode(profile.network_access_mode);
      setAllowedDomains(profile.allowed_domains_json.join("\n"));
      setShellAccess(profile.shell_access);
      setToolAccessMode(profile.tool_access_mode);
      setAllowedTools(profile.allowed_tools_json.join("\n"));
      setApprovalWrite(profile.requires_approval_for_write);
      setApprovalNetwork(profile.requires_approval_for_network);
    } else {
      setName("");
      setDescription("");
      setFileReadScope("workspace_only");
      setFileWriteScope("none");
      setAllowedDirs("");
      setNetworkAccessMode("denied");
      setAllowedDomains("");
      setShellAccess(false);
      setToolAccessMode("none");
      setAllowedTools("");
      setApprovalWrite(false);
      setApprovalNetwork(false);
    }
  }, [profile, open]);

  const parseList = (val: string) =>
    val.split("\n").map((s) => s.trim()).filter(Boolean);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      name,
      description,
      file_read_scope: fileReadScope,
      file_write_scope: fileWriteScope,
      allowed_directories_json: parseList(allowedDirs),
      network_access_mode: networkAccessMode,
      allowed_domains_json: parseList(allowedDomains),
      shell_access: shellAccess,
      tool_access_mode: toolAccessMode,
      allowed_tools_json: parseList(allowedTools),
      requires_approval_for_write: approvalWrite,
      requires_approval_for_network: approvalNetwork,
    };

    if (isEdit && profile) {
      await updateMutation.mutateAsync({ id: profile.id, data: payload });
    } else {
      await createMutation.mutateAsync(payload);
    }
    onOpenChange(false);
  };

  const isPending = createMutation.isPending || updateMutation.isPending;

  const inputClass =
    "w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary";
  const labelClass = "text-sm font-medium mb-1 block";
  const sectionClass = "space-y-3 rounded-lg border border-border p-4";

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-50 w-full max-w-lg max-h-[85vh] overflow-y-auto rounded-xl border border-border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
          <Dialog.Title className="text-lg font-semibold mb-4">
            {isEdit ? t("permissions.editProfile") : t("permissions.createProfile")}
          </Dialog.Title>
          <Dialog.Close className="absolute right-4 top-4 rounded-sm opacity-70 hover:opacity-100 transition-opacity">
            <X className="h-4 w-4" />
          </Dialog.Close>

          <form onSubmit={handleSubmit} className="space-y-5">
            {/* General */}
            <div className="space-y-3">
              <div>
                <label className={labelClass}>{t("permissions.nameLabel")}</label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  required
                  className={inputClass}
                  placeholder={t("permissions.namePlaceholder")}
                />
              </div>
              <div>
                <label className={labelClass}>{t("permissions.descriptionLabel")}</label>
                <input
                  type="text"
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className={inputClass}
                  placeholder={t("permissions.descriptionPlaceholder")}
                />
              </div>
            </div>

            {/* File Access */}
            <div className={sectionClass}>
              <h3 className="text-sm font-semibold">{t("permissions.fileAccessSection")}</h3>
              <div>
                <label className={labelClass}>{t("permissions.fileRead")}</label>
                <select value={fileReadScope} onChange={(e) => setFileReadScope(e.target.value)} className={inputClass}>
                  {FILE_READ_SCOPES.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelClass}>{t("permissions.fileWrite")}</label>
                <select value={fileWriteScope} onChange={(e) => setFileWriteScope(e.target.value)} className={inputClass}>
                  {FILE_WRITE_SCOPES.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>
              {(fileReadScope === "allowed_dirs" || fileWriteScope === "allowed_dirs") && (
                <div>
                  <label className={labelClass}>{t("permissions.allowedDirs")}</label>
                  <textarea
                    value={allowedDirs}
                    onChange={(e) => setAllowedDirs(e.target.value)}
                    className={`${inputClass} font-mono`}
                    rows={3}
                    placeholder={t("permissions.allowedDirsPlaceholder")}
                  />
                </div>
              )}
            </div>

            {/* Network */}
            <div className={sectionClass}>
              <h3 className="text-sm font-semibold">{t("permissions.networkSection")}</h3>
              <div>
                <label className={labelClass}>{t("permissions.networkMode")}</label>
                <select value={networkAccessMode} onChange={(e) => setNetworkAccessMode(e.target.value)} className={inputClass}>
                  {NETWORK_MODES.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
              {networkAccessMode === "whitelist_only" && (
                <div>
                  <label className={labelClass}>{t("permissions.allowedDomains")}</label>
                  <textarea
                    value={allowedDomains}
                    onChange={(e) => setAllowedDomains(e.target.value)}
                    className={`${inputClass} font-mono`}
                    rows={3}
                    placeholder={t("permissions.allowedDomainsPlaceholder")}
                  />
                </div>
              )}
            </div>

            {/* Shell & Tools */}
            <div className={sectionClass}>
              <h3 className="text-sm font-semibold">{t("permissions.shellToolsSection")}</h3>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={shellAccess}
                  onChange={(e) => setShellAccess(e.target.checked)}
                  className="rounded border-border"
                />
                <span className="text-sm">{t("permissions.shellAccessLabel")}</span>
              </label>
              <div>
                <label className={labelClass}>{t("permissions.toolMode")}</label>
                <select value={toolAccessMode} onChange={(e) => setToolAccessMode(e.target.value)} className={inputClass}>
                  {TOOL_MODES.map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </div>
              {toolAccessMode === "whitelist_only" && (
                <div>
                  <label className={labelClass}>{t("permissions.allowedTools")}</label>
                  <textarea
                    value={allowedTools}
                    onChange={(e) => setAllowedTools(e.target.value)}
                    className={`${inputClass} font-mono`}
                    rows={3}
                    placeholder={t("permissions.allowedToolsPlaceholder")}
                  />
                </div>
              )}
            </div>

            {/* Approvals */}
            <div className={sectionClass}>
              <h3 className="text-sm font-semibold">{t("permissions.approvalsSection")}</h3>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={approvalWrite}
                  onChange={(e) => setApprovalWrite(e.target.checked)}
                  className="rounded border-border"
                />
                <span className="text-sm">{t("permissions.requireWriteApproval")}</span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={approvalNetwork}
                  onChange={(e) => setApprovalNetwork(e.target.checked)}
                  className="rounded border-border"
                />
                <span className="text-sm">{t("permissions.requireNetworkApproval")}</span>
              </label>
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
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
