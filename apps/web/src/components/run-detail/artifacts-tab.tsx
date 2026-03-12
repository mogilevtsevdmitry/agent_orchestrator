import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { useQuery } from "@tanstack/react-query";
import { Download, Eye, FileText, Package, X } from "lucide-react";
import { toast } from "sonner";
import { api } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";
import { RelativeTime } from "@/components/shared/relative-time";

interface ArtifactsTabProps {
  runId: string;
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function ArtifactsTab({ runId }: ArtifactsTabProps) {
  const { t } = useTranslation();
  const [selectedArtifactId, setSelectedArtifactId] = useState<string | null>(null);
  const [previewOpen, setPreviewOpen] = useState(false);

  const artifactsQuery = useQuery({
    queryKey: ["run-artifacts", runId],
    queryFn: () => api.getRunArtifacts(runId),
  });
  const artifactContentQuery = useQuery({
    queryKey: ["run-artifact-content", runId, selectedArtifactId],
    queryFn: () => api.getRunArtifactContent(runId, selectedArtifactId as string),
    enabled: Boolean(selectedArtifactId) && previewOpen,
  });

  const artifacts = artifactsQuery.data ?? [];
  const selectedArtifact = artifacts.find((a) => a.id === selectedArtifactId) ?? null;
  const previewErrorMessage = artifactContentQuery.error instanceof Error
    ? artifactContentQuery.error.message
    : t("runDetail.previewFailed");

  if (artifactsQuery.isLoading) {
    return <div className="text-sm text-muted-foreground animate-pulse py-4">{t("common.loading")}</div>;
  }

  if (artifacts.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-border p-8 text-center">
        <Package className="h-8 w-8 text-muted-foreground mx-auto mb-2" />
        <p className="text-sm text-muted-foreground">{t("runDetail.noArtifacts")}</p>
      </div>
    );
  }

  function openPreview(artifactId: string) {
    setSelectedArtifactId(artifactId);
    setPreviewOpen(true);
  }

  async function downloadArtifact(artifactId: string, path: string) {
    try {
      const blob = await api.downloadRunArtifact(runId, artifactId);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = path.split("/").pop() || `${artifactId}.txt`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      const message = error instanceof Error ? error.message : t("runDetail.downloadFailed");
      toast.error(message);
    }
  }

  return (
    <>
      <div className="rounded-xl border border-border bg-card overflow-hidden">
        <div className="overflow-x-auto scrollbar-hidden">
        <table className="w-full">
          <thead>
            <tr className="border-b border-border bg-muted/50">
              <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactPath")}</th>
              <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactType")}</th>
              <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactSize")}</th>
              <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactCreated")}</th>
              <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactActions")}</th>
            </tr>
          </thead>
          <tbody>
            {artifacts.map((a) => (
              <tr key={a.id} className="border-b border-border last:border-0">
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 text-muted-foreground flex-shrink-0" />
                    <span className="text-sm font-mono truncate max-w-xs">{a.path}</span>
                  </div>
                </td>
                <td className="px-4 py-3">
                  <span className="text-xs rounded-full bg-muted px-2 py-0.5">{a.mime_type}</span>
                </td>
                <td className="px-4 py-3 text-sm text-muted-foreground">{formatSize(a.size_bytes)}</td>
                <td className="px-4 py-3">
                  {a.created_at && <RelativeTime date={a.created_at} />}
                </td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openPreview(a.id)}
                      className="rounded-md border border-border px-2 py-1 text-xs text-muted-foreground hover:text-foreground hover:bg-muted transition-colors inline-flex items-center gap-1"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      {t("runDetail.openArtifact")}
                    </button>
                    <button
                      type="button"
                      onClick={() => void downloadArtifact(a.id, a.path)}
                      className="rounded-md border border-border px-2 py-1 text-xs text-muted-foreground hover:text-foreground hover:bg-muted transition-colors inline-flex items-center gap-1"
                    >
                      <Download className="h-3.5 w-3.5" />
                      {t("runDetail.downloadArtifact")}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>

      <Dialog.Root
        open={previewOpen}
        onOpenChange={(open) => {
          setPreviewOpen(open);
          if (!open) setSelectedArtifactId(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-[95vw] max-w-4xl rounded-xl border bg-card shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 max-h-[85vh] flex flex-col">
            <div className="p-4 border-b border-border flex items-center justify-between gap-4">
              <div className="min-w-0">
                <Dialog.Title className="text-sm font-semibold">{t("runDetail.previewTitle")}</Dialog.Title>
                {selectedArtifact && (
                  <div className="text-xs text-muted-foreground font-mono truncate mt-1">{selectedArtifact.path}</div>
                )}
              </div>
              <Dialog.Close asChild>
                <button className="rounded-md p-1.5 hover:bg-muted transition-colors">
                  <X className="h-4 w-4" />
                </button>
              </Dialog.Close>
            </div>

            <div className="p-4 overflow-auto scrollbar-hidden flex-1">
              {artifactContentQuery.isLoading && (
                <div className="text-sm text-muted-foreground animate-pulse">{t("runDetail.previewLoading")}</div>
              )}
              {artifactContentQuery.isError && (
                <div className="text-sm text-destructive">
                  {t("runDetail.previewFailed")}
                  <div className="text-xs mt-1 opacity-80">{previewErrorMessage}</div>
                </div>
              )}
              {artifactContentQuery.data && (
                <div className="space-y-2">
                  <pre className="text-xs leading-5 font-mono whitespace-pre-wrap break-words rounded-lg border border-border bg-muted/30 p-4">
                    {artifactContentQuery.data.content}
                  </pre>
                  {artifactContentQuery.data.truncated && (
                    <p className="text-xs text-muted-foreground">{t("runDetail.previewTruncated")}</p>
                  )}
                </div>
              )}
            </div>

            <div className="p-4 border-t border-border flex items-center justify-end gap-2">
              {selectedArtifact && (
                <button
                  type="button"
                  onClick={() => void downloadArtifact(selectedArtifact.id, selectedArtifact.path)}
                  className="rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted transition-colors inline-flex items-center gap-2"
                >
                  <Download className="h-4 w-4" />
                  {t("runDetail.downloadArtifact")}
                </button>
              )}
              <Dialog.Close asChild>
                <button className="rounded-lg border border-border px-3 py-2 text-sm hover:bg-muted transition-colors">
                  {t("common.dismiss")}
                </button>
              </Dialog.Close>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </>
  );
}
