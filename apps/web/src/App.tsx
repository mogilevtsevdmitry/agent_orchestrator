import { Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/app-layout";
import { DashboardPage } from "@/components/dashboard/dashboard-page";
import { AgentsPage } from "@/components/agents/agents-page";
import { AgentDetailPage } from "@/components/agents/agent-detail-page";
import { AgentFormPage } from "@/components/agents/agent-form-page";
import { RunsPage } from "@/components/runs/runs-page";
import { NewRunPage } from "@/components/runs/new-run-page";
import { RunDetailPage } from "@/components/run-detail/run-detail-page";
import { ApprovalsPage } from "@/components/approvals/approvals-page";
import { SettingsPage } from "@/components/settings/settings-page";
import { ProvidersPage } from "@/components/providers/providers-page";
import { KnowledgeSourcesPage } from "@/components/knowledge/knowledge-sources-page";
import { KnowledgeSourceDetailPage } from "@/components/knowledge/knowledge-source-detail-page";
import { KnowledgeJobsPage } from "@/components/knowledge/knowledge-jobs-page";
import { KnowledgeRetrievalPage } from "@/components/knowledge/knowledge-retrieval-page";

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<DashboardPage />} />
        <Route path="/agents" element={<AgentsPage />} />
        <Route path="/agents/new" element={<AgentFormPage />} />
        <Route path="/agents/:id/edit" element={<AgentFormPage />} />
        <Route path="/agents/:id" element={<AgentDetailPage />} />
        <Route path="/runs" element={<RunsPage />} />
        <Route path="/runs/new" element={<NewRunPage />} />
        <Route path="/runs/:id" element={<RunDetailPage />} />
        <Route path="/providers" element={<ProvidersPage />} />
        <Route path="/knowledge" element={<KnowledgeSourcesPage />} />
        <Route path="/knowledge/sources/:id" element={<KnowledgeSourceDetailPage />} />
        <Route path="/knowledge/jobs" element={<KnowledgeJobsPage />} />
        <Route path="/knowledge/retrieval" element={<KnowledgeRetrievalPage />} />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
