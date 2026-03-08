import { useHealth } from "@/hooks/use-health";
import { PageHeader } from "@/components/shared/page-header";
import { cn } from "@/lib/utils";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export function SettingsPage() {
  const healthQuery = useHealth();
  const health = healthQuery.data;
  const isHealthy = health?.status === "ok" || health?.status === "healthy";

  return (
    <div>
      <PageHeader
        title="Settings"
        description="System configuration and information"
      />

      <div className="space-y-6 max-w-2xl">
        {/* System Status Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-base font-semibold mb-4">System Status</h2>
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
                ? "Checking status..."
                : isHealthy
                ? "System is healthy"
                : "System is unhealthy"}
            </span>
          </div>
          {health && (
            <dl className="grid grid-cols-2 gap-3 mt-4">
              <div className="rounded-lg bg-muted p-3">
                <dt className="text-xs text-muted-foreground mb-1">API Status</dt>
                <dd className="text-sm font-medium capitalize">{health.status}</dd>
              </div>
              <div className="rounded-lg bg-muted p-3">
                <dt className="text-xs text-muted-foreground mb-1">API Version</dt>
                <dd className="text-sm font-medium font-mono">{health.version}</dd>
              </div>
            </dl>
          )}
        </div>

        {/* Configuration Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-base font-semibold mb-4">Configuration</h2>
          <dl className="space-y-3">
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">API URL</dt>
              <dd className="text-sm font-mono font-medium">{API_URL}</dd>
            </div>
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">Active Runs Poll Interval</dt>
              <dd className="text-sm font-medium">5 seconds</dd>
            </div>
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">Approvals Poll Interval</dt>
              <dd className="text-sm font-medium">10 seconds</dd>
            </div>
            <div className="flex items-start justify-between py-2 border-b border-border last:border-0">
              <dt className="text-sm text-muted-foreground">Run Detail Poll Interval</dt>
              <dd className="text-sm font-medium">3 seconds (active runs only)</dd>
            </div>
            <div className="flex items-start justify-between py-2">
              <dt className="text-sm text-muted-foreground">Health Check Interval</dt>
              <dd className="text-sm font-medium">30 seconds</dd>
            </div>
          </dl>
        </div>

        {/* About Card */}
        <div className="rounded-xl border border-border bg-card p-6">
          <h2 className="text-base font-semibold mb-4">About</h2>
          <dl className="space-y-3">
            <div className="flex items-center justify-between py-2 border-b border-border">
              <dt className="text-sm text-muted-foreground">Application</dt>
              <dd className="text-sm font-medium">Agent Orchestrator</dd>
            </div>
            <div className="flex items-center justify-between py-2 border-b border-border">
              <dt className="text-sm text-muted-foreground">Version</dt>
              <dd className="text-sm font-mono font-medium">v0.1.0</dd>
            </div>
            <div className="flex items-center justify-between py-2">
              <dt className="text-sm text-muted-foreground">Interface</dt>
              <dd className="text-sm font-medium">Web UI (React + Vite)</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
