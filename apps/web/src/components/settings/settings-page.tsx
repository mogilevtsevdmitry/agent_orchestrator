import * as Select from "@radix-ui/react-select";
import { Check, ChevronDown, Globe } from "lucide-react";
import { useHealth } from "@/hooks/use-health";
import { useTranslation } from "@/lib/i18n";
import type { Language } from "@/lib/i18n/translations";
import { PageHeader } from "@/components/shared/page-header";
import { cn } from "@/lib/utils";
import { WorkspacesSection } from "@/components/workspaces/workspaces-section";
import { PermissionsSection } from "@/components/permissions/permissions-section";
import { GitHubConnectionsSection } from "@/components/settings/github-connections-section";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

const LANGUAGES: { value: Language; label: string }[] = [
  { value: "en", label: "English" },
  { value: "ru", label: "Русский" },
];

export function SettingsPage() {
  const { t, language, setLanguage } = useTranslation();
  const healthQuery = useHealth();
  const health = healthQuery.data;
  const isHealthy = health?.status === "ok" || health?.status === "healthy";

  return (
    <div>
      <PageHeader
        title={t("settings.title")}
        description={t("settings.description")}
      />

      <div className="space-y-6 max-w-2xl">
        {/* Language Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <div className="flex items-center gap-2 mb-4">
            <Globe className="h-5 w-5 text-muted-foreground" />
            <h2 className="text-base font-semibold">{t("settings.language")}</h2>
          </div>
          <p className="text-sm text-muted-foreground mb-4">{t("settings.languageDescription")}</p>
          <Select.Root value={language} onValueChange={(val) => setLanguage(val as Language)}>
            <Select.Trigger
              className={cn(
                "inline-flex items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2 text-sm w-48",
                "hover:bg-muted transition-colors focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              )}
            >
              <Select.Value />
              <Select.Icon>
                <ChevronDown className="h-4 w-4 text-muted-foreground" />
              </Select.Icon>
            </Select.Trigger>
            <Select.Portal>
              <Select.Content
                className="z-50 min-w-[180px] rounded-lg border border-border bg-card p-1 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95"
                position="popper"
                sideOffset={4}
              >
                <Select.Viewport>
                  {LANGUAGES.map((lang) => (
                    <Select.Item
                      key={lang.value}
                      value={lang.value}
                      className="flex items-center justify-between gap-2 rounded-md px-3 py-2 text-sm cursor-pointer hover:bg-muted outline-none data-[highlighted]:bg-muted"
                    >
                      <Select.ItemText>{lang.label}</Select.ItemText>
                      <Select.ItemIndicator>
                        <Check className="h-3.5 w-3.5 text-primary" />
                      </Select.ItemIndicator>
                    </Select.Item>
                  ))}
                </Select.Viewport>
              </Select.Content>
            </Select.Portal>
          </Select.Root>
        </div>

        {/* Workspaces Section */}
        <WorkspacesSection />

        {/* Permission Profiles Section */}
        <PermissionsSection />

        {/* GitHub Connections Section */}
        <GitHubConnectionsSection />

        {/* System Status Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-base font-semibold mb-4">{t("settings.systemStatus")}</h2>
          <div className="flex items-center gap-3 mb-3">
            <span
              className={cn(
                "h-3 w-3 rounded-full flex-shrink-0",
                healthQuery.isLoading
                  ? "bg-zinc-400 animate-pulse"
                  : isHealthy
                  ? "bg-emerald-500"
                  : "bg-red-500"
              )}
            />
            <span className="text-sm font-medium">
              {healthQuery.isLoading
                ? t("settings.checkingStatus")
                : isHealthy
                ? t("settings.systemIsHealthy")
                : t("settings.systemIsUnhealthy")}
            </span>
          </div>
          {health && (
            <dl className="grid grid-cols-2 gap-3 mt-4">
              <div className="rounded-lg bg-muted p-3">
                <dt className="text-xs text-muted-foreground mb-1">{t("settings.apiStatus")}</dt>
                <dd className="text-sm font-medium capitalize">{health.status}</dd>
              </div>
              <div className="rounded-lg bg-muted p-3">
                <dt className="text-xs text-muted-foreground mb-1">{t("settings.apiVersion")}</dt>
                <dd className="text-sm font-medium font-mono">{health.version}</dd>
              </div>
            </dl>
          )}
        </div>

        {/* Configuration Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-base font-semibold mb-4">{t("settings.configuration")}</h2>
          <dl className="space-y-3">
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">{t("settings.apiUrl")}</dt>
              <dd className="text-sm font-mono font-medium">{API_URL}</dd>
            </div>
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">{t("settings.activeRunsPoll")}</dt>
              <dd className="text-sm font-medium">{t("settings.seconds", { n: 5 })}</dd>
            </div>
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">{t("settings.approvalsPoll")}</dt>
              <dd className="text-sm font-medium">{t("settings.seconds", { n: 10 })}</dd>
            </div>
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">{t("settings.runDetailPoll")}</dt>
              <dd className="text-sm font-medium">{t("settings.secondsActiveOnly", { n: 3 })}</dd>
            </div>
            <div className="flex items-start justify-between py-2">
              <dt className="text-sm text-muted-foreground">{t("settings.healthCheckInterval")}</dt>
              <dd className="text-sm font-medium">{t("settings.seconds", { n: 30 })}</dd>
            </div>
          </dl>
        </div>

        {/* About Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-base font-semibold mb-4">{t("settings.about")}</h2>
          <dl className="space-y-3">
            <div className="flex items-center justify-between py-2 border-b border-border">
              <dt className="text-sm text-muted-foreground">{t("settings.application")}</dt>
              <dd className="text-sm font-medium">Agent Orchestrator</dd>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-border">
              <dt className="text-sm text-muted-foreground">{t("settings.version")}</dt>
              <dd className="text-sm font-mono font-medium">v0.1.0</dd>
            </div>
            <div className="flex items-center justify-between py-2">
              <dt className="text-sm text-muted-foreground">{t("settings.interface")}</dt>
              <dd className="text-sm font-medium">{t("settings.interfaceValue")}</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
