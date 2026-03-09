import { useQuery } from "@tanstack/react-query";
import { FileText, Package } from "lucide-react";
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

  const artifactsQuery = useQuery({
    queryKey: ["run-artifacts", runId],
    queryFn: () => api.getRunArtifacts(runId),
  });

  const artifacts = artifactsQuery.data ?? [];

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

  return (
    <div className="rounded-xl border border-border bg-card overflow-hidden">
      <table className="w-full">
        <thead>
          <tr className="border-b border-border bg-muted/50">
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactPath")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactType")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactSize")}</th>
            <th className="text-left text-sm font-medium text-muted-foreground px-4 py-3">{t("runDetail.artifactCreated")}</th>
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
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
