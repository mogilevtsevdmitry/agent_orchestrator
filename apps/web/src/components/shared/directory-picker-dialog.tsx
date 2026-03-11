import { useState, useEffect } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { Folder, FolderOpen, FolderUp, X, ArrowRight, Loader2 } from "lucide-react";
import { useBrowseDirectory } from "@/hooks/use-filesystem";
import { useTranslation } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/* ── DirectoryPickerDialog ────────────────────────── */

interface DirectoryPickerDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  value: string;
  onSelect: (path: string) => void;
  title?: string;
  allowManualInput?: boolean;
}

export function DirectoryPickerDialog({
  open,
  onOpenChange,
  value,
  onSelect,
  title,
  allowManualInput = true,
}: DirectoryPickerDialogProps) {
  const { t } = useTranslation();
  const [browsePath, setBrowsePath] = useState(value || "");
  const [manualInput, setManualInput] = useState("");
  const browseQuery = useBrowseDirectory(browsePath);

  useEffect(() => {
    if (open) {
      setBrowsePath(value || "");
      setManualInput("");
    }
  }, [open, value]);

  const currentPath = browseQuery.data?.current ?? browsePath;
  const parentPath = browseQuery.data?.parent ?? null;
  const entries = browseQuery.data?.entries ?? [];

  const breadcrumbs = currentPath ? currentPath.split("/").filter(Boolean) : [];

  const handleNavigateBreadcrumb = (index: number) => {
    const path = "/" + breadcrumbs.slice(0, index + 1).join("/");
    setBrowsePath(path);
  };

  const handleManualGo = (e: React.FormEvent) => {
    e.preventDefault();
    if (manualInput.trim()) {
      setBrowsePath(manualInput.trim());
      setManualInput("");
    }
  };

  const handleSelect = () => {
    onSelect(currentPath);
    onOpenChange(false);
  };

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-[60] data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 z-[60] w-full max-w-lg rounded-xl border border-border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 max-h-[85vh] flex flex-col">
          <Dialog.Title className="text-lg font-semibold mb-4">
            {title || t("directoryPicker.title")}
          </Dialog.Title>
          <Dialog.Close className="absolute right-4 top-4 rounded-sm opacity-70 hover:opacity-100 transition-opacity">
            <X className="h-4 w-4" />
          </Dialog.Close>

          {allowManualInput && (
            <form onSubmit={handleManualGo} className="flex gap-2 mb-3">
              <input
                type="text"
                value={manualInput || currentPath}
                onChange={(e) => setManualInput(e.target.value)}
                onFocus={() => { if (!manualInput) setManualInput(currentPath); }}
                className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
                placeholder={t("directoryPicker.manualPlaceholder")}
              />
              <button
                type="submit"
                className="rounded-lg border border-border px-3 py-2 text-sm font-medium hover:bg-muted transition-colors"
              >
                {t("directoryPicker.go")}
              </button>
            </form>
          )}

          {/* Breadcrumbs */}
          <div className="flex items-center gap-0.5 text-xs text-muted-foreground mb-2 min-h-[20px] flex-wrap">
            <button
              onClick={() => setBrowsePath("/")}
              className="hover:text-foreground transition-colors px-1"
            >
              /
            </button>
            {breadcrumbs.map((seg, i) => (
              <span key={i} className="flex items-center gap-0.5">
                <span className="text-muted-foreground/50">/</span>
                <button
                  onClick={() => handleNavigateBreadcrumb(i)}
                  className={cn(
                    "hover:text-foreground transition-colors px-0.5 rounded",
                    i === breadcrumbs.length - 1 && "text-foreground font-medium"
                  )}
                >
                  {seg}
                </button>
              </span>
            ))}
          </div>

          {/* Directory list */}
          <div className="flex-1 overflow-y-auto border border-border rounded-lg min-h-[200px] max-h-[350px]">
            {browseQuery.isLoading && !browseQuery.data ? (
              <div className="flex items-center justify-center h-full text-sm text-muted-foreground gap-2">
                <Loader2 className="h-4 w-4 animate-spin" />
                {t("directoryPicker.loading")}
              </div>
            ) : browseQuery.isError ? (
              <div className="flex items-center justify-center h-full text-sm text-red-500 px-4 text-center">
                {(browseQuery.error as Error)?.message || t("directoryPicker.notFound")}
              </div>
            ) : (
              <div className="divide-y divide-border/50">
                {/* Parent directory entry */}
                {parentPath && (
                  <button
                    onClick={() => setBrowsePath(parentPath)}
                    className="flex items-center gap-2.5 px-3 py-2 w-full text-left hover:bg-muted/50 transition-colors text-sm"
                  >
                    <FolderUp className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                    <span className="text-muted-foreground">{t("directoryPicker.parentDirectory")}</span>
                  </button>
                )}

                {/* Directory entries */}
                {entries.length === 0 && (
                  <div className="px-3 py-6 text-center text-sm text-muted-foreground">
                    {t("directoryPicker.empty")}
                  </div>
                )}
                {entries.map((entry) => (
                  <button
                    key={entry.path}
                    onClick={() => setBrowsePath(entry.path)}
                    className="flex items-center gap-2.5 px-3 py-2 w-full text-left hover:bg-muted/50 transition-colors text-sm group"
                  >
                    <Folder className="h-4 w-4 text-primary/70 flex-shrink-0 group-hover:text-primary" />
                    <span className="truncate">{entry.name}</span>
                    <ArrowRight className="h-3 w-3 text-muted-foreground/0 group-hover:text-muted-foreground ml-auto flex-shrink-0 transition-colors" />
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Actions */}
          <div className="flex items-center justify-between pt-4 mt-auto">
            <p className="text-xs text-muted-foreground font-mono truncate max-w-[60%]">{currentPath}</p>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => onOpenChange(false)}
                className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
              >
                {t("common.cancel")}
              </button>
              <button
                type="button"
                onClick={handleSelect}
                disabled={!currentPath}
                className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors disabled:opacity-50"
              >
                {t("directoryPicker.select")}
              </button>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

/* ── DirectoryPickerInput ─────────────────────────── */

interface DirectoryPickerInputProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  required?: boolean;
  allowManualInput?: boolean;
  readOnly?: boolean;
  dialogTitle?: string;
}

export function DirectoryPickerInput({
  value,
  onChange,
  placeholder,
  required,
  allowManualInput = true,
  readOnly = false,
  dialogTitle,
}: DirectoryPickerInputProps) {
  const { t } = useTranslation();
  const [pickerOpen, setPickerOpen] = useState(false);

  return (
    <>
      <div className="flex gap-2">
        <input
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required={required}
          readOnly={readOnly}
          className="flex-1 rounded-lg border border-border bg-background px-3 py-2 text-sm font-mono focus:outline-none focus:ring-2 focus:ring-primary"
          placeholder={placeholder}
        />
        <button
          type="button"
          onClick={() => setPickerOpen(true)}
          className="rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted transition-colors flex items-center gap-1.5"
          title={t("directoryPicker.browse")}
        >
          <FolderOpen className="h-4 w-4" />
        </button>
      </div>
      <DirectoryPickerDialog
        open={pickerOpen}
        onOpenChange={setPickerOpen}
        value={value}
        onSelect={onChange}
        title={dialogTitle}
        allowManualInput={allowManualInput}
      />
    </>
  );
}
