import { useState } from "react";
import { Plus } from "lucide-react";
import type { ProviderResponse } from "@/lib/api-client";
import {
  useProviders,
  useDeleteProvider,
  useEnableProvider,
  useDisableProvider,
  useSetDefaultProvider,
  useTestProvider,
} from "@/hooks/use-providers";
import { useTranslation } from "@/lib/i18n";
import { PageHeader } from "@/components/shared/page-header";
import { ConfirmDialog } from "@/components/shared/confirm-dialog";
import { ProviderCard } from "./provider-card";
import { ProviderFormDialog } from "./provider-form-dialog";

export function ProvidersPage() {
  const { t } = useTranslation();
  const providersQuery = useProviders();
  const deleteMutation = useDeleteProvider();
  const enableMutation = useEnableProvider();
  const disableMutation = useDisableProvider();
  const setDefaultMutation = useSetDefaultProvider();
  const testMutation = useTestProvider();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingProvider, setEditingProvider] = useState<ProviderResponse | null>(null);
  const [testResult, setTestResult] = useState<{ id: string; ok: boolean; error?: string; latency_ms: number } | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ProviderResponse | null>(null);

  const providers = providersQuery.data ?? [];

  const handleEdit = (p: ProviderResponse) => {
    setEditingProvider(p);
    setDialogOpen(true);
  };

  const handleCreate = () => {
    setEditingProvider(null);
    setDialogOpen(true);
  };

  const handleToggle = async (p: ProviderResponse) => {
    if (p.enabled) {
      await disableMutation.mutateAsync(p.id);
    } else {
      await enableMutation.mutateAsync(p.id);
    }
  };

  const handleSetDefault = async (p: ProviderResponse) => {
    await setDefaultMutation.mutateAsync(p.id);
  };

  const handleTest = async (p: ProviderResponse) => {
    setTestResult(null);
    const result = await testMutation.mutateAsync(p.id);
    setTestResult({ id: p.id, ...result });
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    await deleteMutation.mutateAsync(deleteTarget.id);
    setDeleteTarget(null);
  };

  return (
    <div>
      <PageHeader
        title={t("providers.title")}
        description={t("providers.description")}
      >
        <button
          onClick={handleCreate}
          className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:bg-primary/90 transition-colors"
        >
          <Plus className="h-4 w-4" />
          {t("providers.addProvider")}
        </button>
      </PageHeader>

      {/* Test result banner */}
      {testResult && (
        <div
          className={`mb-4 rounded-lg border p-3 text-sm ${
            testResult.ok
              ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400"
              : "border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-400"
          }`}
        >
          {testResult.ok
            ? t("providers.testSuccess", { ms: testResult.latency_ms })
            : t("providers.testFailed", { error: testResult.error ?? "Unknown error" })}
          <button
            onClick={() => setTestResult(null)}
            className="ml-2 underline text-xs"
          >
            {t("common.dismiss")}
          </button>
        </div>
      )}

      {providersQuery.isLoading ? (
        <div className="text-sm text-muted-foreground">{t("common.loading")}</div>
      ) : providers.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border p-8 text-center">
          <p className="text-sm text-muted-foreground">{t("providers.empty")}</p>
          <button
            onClick={handleCreate}
            className="mt-3 text-sm text-primary hover:underline font-medium"
          >
            {t("providers.addFirst")}
          </button>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {providers.map((p) => (
            <ProviderCard
              key={p.id}
              provider={p}
              onEdit={handleEdit}
              onToggle={handleToggle}
              onSetDefault={handleSetDefault}
              onTest={handleTest}
              onDelete={setDeleteTarget}
            />
          ))}
        </div>
      )}

      <ProviderFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        provider={editingProvider}
      />
      <ConfirmDialog
        open={!!deleteTarget}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title={t("providers.deleteProviderTitle")}
        description={t("providers.deleteProviderDescription", { name: deleteTarget?.name ?? "" })}
        onConfirm={handleDelete}
        variant="destructive"
      />
    </div>
  );
}
