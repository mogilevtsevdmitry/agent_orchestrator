import {
  Brain,
  GitBranch,
  Lightbulb,
  RotateCcw,
  Shield,
  Target,
  Wrench,
  CheckCircle,
} from "lucide-react";
import { useRunDecisions, useRunSummary } from "@/hooks/use-run-decisions";
import { useTranslation } from "@/lib/i18n";
import { RelativeTime } from "@/components/shared/relative-time";
import { JsonViewer } from "@/components/shared/json-viewer";
import { EmptyState } from "@/components/shared/empty-state";
import type { DecisionTraceResponse } from "@/lib/api-client";

interface WhyTabProps {
  runId: string;
}

const DECISION_ICONS: Record<string, typeof Brain> = {
  task_interpretation: Brain,
  agent_selection: Target,
  pipeline_generation: GitBranch,
  tool_selection: Wrench,
  approval_required: Shield,
  retry_decision: RotateCcw,
  replan_decision: RotateCcw,
  completion_assessment: CheckCircle,
};

const RISK_COLORS: Record<string, string> = {
  low: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300",
  medium: "bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300",
  high: "bg-orange-100 text-orange-700 dark:bg-orange-900 dark:text-orange-300",
  critical: "bg-red-100 text-red-700 dark:bg-red-900 dark:text-red-300",
};

const DECISION_COLORS: Record<string, string> = {
  task_interpretation: "bg-blue-100 text-blue-700 dark:bg-blue-900 dark:text-blue-300",
  agent_selection: "bg-violet-100 text-violet-700 dark:bg-violet-900 dark:text-violet-300",
  pipeline_generation: "bg-cyan-100 text-cyan-700 dark:bg-cyan-900 dark:text-cyan-300",
  tool_selection: "bg-sky-100 text-sky-700 dark:bg-sky-900 dark:text-sky-300",
  approval_required: "bg-purple-100 text-purple-700 dark:bg-purple-900 dark:text-purple-300",
  retry_decision: "bg-amber-100 text-amber-700 dark:bg-amber-900 dark:text-amber-300",
  replan_decision: "bg-orange-100 text-orange-700 dark:bg-orange-900 dark:text-orange-300",
  completion_assessment: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900 dark:text-emerald-300",
};

function ConfidenceBar({ confidence }: { confidence: number }) {
  const pct = Math.round(confidence * 100);
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 rounded-full bg-muted overflow-hidden">
        <div
          className="h-full rounded-full bg-primary transition-all"
          style={{ width: `${pct}%` }}
        />
      </div>
      <span className="text-xs text-muted-foreground">{pct}%</span>
    </div>
  );
}

function DecisionCard({ decision, t }: { decision: DecisionTraceResponse; t: (key: string) => string }) {
  const Icon = DECISION_ICONS[decision.decision_type] ?? Lightbulb;
  const typeColor = DECISION_COLORS[decision.decision_type] ?? "bg-zinc-100 text-zinc-600 dark:bg-zinc-800 dark:text-zinc-400";
  const riskColor = decision.risk_level ? RISK_COLORS[decision.risk_level] : null;

  return (
    <div className="border border-border rounded-lg p-4 bg-card">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded-md bg-muted p-1.5">
          <Icon className="h-4 w-4 text-muted-foreground" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap mb-1">
            <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${typeColor}`}>
              {t(`whyTab.types.${decision.decision_type}`) || decision.decision_type.replace(/_/g, " ")}
            </span>
            {riskColor && (
              <span className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${riskColor}`}>
                {t(`whyTab.risk.${decision.risk_level}`) || decision.risk_level}
              </span>
            )}
            {decision.confidence != null && <ConfidenceBar confidence={decision.confidence} />}
            <span className="ml-auto text-xs text-muted-foreground">
              {decision.created_at && <RelativeTime date={decision.created_at} />}
            </span>
          </div>
          <p className="text-sm font-medium mb-1">{decision.summary}</p>
          <p className="text-sm text-muted-foreground">{decision.reasoning}</p>
          {decision.alternatives.length > 0 && (
            <details className="mt-2">
              <summary className="text-xs text-muted-foreground cursor-pointer hover:text-foreground">
                {t("whyTab.alternatives")} ({decision.alternatives.length})
              </summary>
              <div className="mt-1">
                <JsonViewer data={decision.alternatives} />
              </div>
            </details>
          )}
          {Object.keys(decision.context).length > 0 && (
            <details className="mt-2">
              <summary className="text-xs text-muted-foreground cursor-pointer hover:text-foreground">
                {t("whyTab.contextDetails")}
              </summary>
              <div className="mt-1">
                <JsonViewer data={decision.context} />
              </div>
            </details>
          )}
        </div>
      </div>
    </div>
  );
}

export function WhyTab({ runId }: WhyTabProps) {
  const { t } = useTranslation();
  const decisionsQuery = useRunDecisions(runId);
  const summaryQuery = useRunSummary(runId);
  const decisions = decisionsQuery.data ?? [];
  const summary = summaryQuery.data;

  if (decisionsQuery.isLoading) {
    return (
      <p className="text-sm text-muted-foreground py-8 text-center animate-pulse">
        {t("whyTab.loading")}
      </p>
    );
  }

  if (decisions.length === 0 && !summary) {
    return (
      <EmptyState
        icon={Lightbulb}
        title={t("whyTab.noDecisionsTitle")}
        description={t("whyTab.noDecisionsDescription")}
      />
    );
  }

  return (
    <div className="space-y-4">
      {summary && (summary.plan_summary || summary.risks.length > 0) && (
        <div className="rounded-xl border border-border bg-card p-4">
          <h3 className="text-sm font-semibold mb-3">{t("whyTab.executionSummary")}</h3>
          <div className="space-y-2">
            <div>
              <span className="text-xs font-medium text-muted-foreground">{t("whyTab.goal")}</span>
              <p className="text-sm">{summary.goal}</p>
            </div>
            {summary.plan_summary && (
              <div>
                <span className="text-xs font-medium text-muted-foreground">{t("whyTab.plan")}</span>
                <p className="text-sm">{summary.plan_summary}</p>
              </div>
            )}
            {summary.risks.length > 0 && (
              <div>
                <span className="text-xs font-medium text-muted-foreground">{t("whyTab.risks")}</span>
                <ul className="list-disc list-inside text-sm text-orange-600 dark:text-orange-400">
                  {summary.risks.map((risk, i) => (
                    <li key={i}>{risk}</li>
                  ))}
                </ul>
              </div>
            )}
            <div>
              <span className="text-xs font-medium text-muted-foreground">{t("whyTab.result")}</span>
              <p className="text-sm">{summary.result_summary}</p>
            </div>
          </div>
        </div>
      )}

      <div className="space-y-3">
        <h3 className="text-sm font-semibold">{t("whyTab.decisionsTimeline")}</h3>
        {decisions.map((d) => (
          <DecisionCard key={d.id} decision={d} t={t} />
        ))}
      </div>
    </div>
  );
}
