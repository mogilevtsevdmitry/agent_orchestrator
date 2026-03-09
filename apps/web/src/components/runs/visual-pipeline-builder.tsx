import { useMemo, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, GitBranch, Plus, Save, Send, Trash2 } from "lucide-react";
import { toast } from "sonner";
import type { AgentDetailResponse, PipelineEdgeInput, PipelineNodeInput } from "@/lib/api-client";
import {
  useCreatePipeline,
  useRunPipeline,
  useUpdatePipeline,
  useValidatePipeline,
} from "@/hooks/use-pipelines";
import { cn } from "@/lib/utils";

type PipelineModeNodeType = "start" | "agent" | "condition" | "approval" | "end";

const TRANSITIONS = [
  "on_success",
  "on_failure",
  "on_condition_true",
  "on_condition_false",
  "on_approved",
  "on_rejected",
  "on_timeout",
  "fallback",
];

interface VisualPipelineBuilderProps {
  agents: AgentDetailResponse[];
  userTask: string;
  onUserTaskChange: (value: string) => void;
  onRunCreated: (runId: string) => void;
  disabled?: boolean;
  t: (key: string, params?: Record<string, string | number>) => string;
}

export function VisualPipelineBuilder({
  agents,
  userTask,
  onUserTaskChange,
  onRunCreated,
  disabled,
  t,
}: VisualPipelineBuilderProps) {
  const createPipelineMutation = useCreatePipeline();
  const updatePipelineMutation = useUpdatePipeline();
  const validatePipelineMutation = useValidatePipeline();
  const runPipelineMutation = useRunPipeline();

  const [pipelineId, setPipelineId] = useState<string | null>(null);
  const [pipelineName, setPipelineName] = useState("Visual Pipeline");
  const [pipelineDescription, setPipelineDescription] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>("start-1");
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [validationWarnings, setValidationWarnings] = useState<string[]>([]);
  const nextNodeId = useRef(2);
  const nextEdgeId = useRef(3);

  const [nodes, setNodes] = useState<PipelineNodeInput[]>([
    {
      id: "start-1",
      type: "start",
      name: "Start",
      position_x: 50,
      position_y: 140,
      config_json: {},
    },
    {
      id: "agent-1",
      type: "agent",
      name: "Agent Step",
      position_x: 300,
      position_y: 140,
      config_json: {
        agent_name: agents[0]?.name ?? "",
      },
    },
    {
      id: "end-1",
      type: "end",
      name: "End",
      position_x: 560,
      position_y: 140,
      config_json: {},
    },
  ]);

  const [edges, setEdges] = useState<PipelineEdgeInput[]>([
    {
      id: "edge-start-agent",
      source_node_id: "start-1",
      target_node_id: "agent-1",
      transition_type: "on_success",
      label: "start",
      priority: 0,
    },
    {
      id: "edge-agent-end",
      source_node_id: "agent-1",
      target_node_id: "end-1",
      transition_type: "on_success",
      label: "done",
      priority: 0,
    },
  ]);

  const selectedNode = useMemo(
    () => nodes.find((node) => node.id === selectedNodeId) ?? null,
    [nodes, selectedNodeId]
  );

  const isBusy =
    disabled ||
    createPipelineMutation.isPending ||
    updatePipelineMutation.isPending ||
    validatePipelineMutation.isPending ||
    runPipelineMutation.isPending;

  function addNode(type: PipelineModeNodeType) {
    const idx = nodes.filter((node) => node.type === type).length + 1;
    const id = `${type}-${idx}-${nextNodeId.current++}`;
    const baseConfig: Record<string, unknown> = {};

    if (type === "agent") {
      baseConfig.agent_name = agents[0]?.name ?? "";
    }
    if (type === "condition") {
      baseConfig.field = "run.retry_count";
      baseConfig.operator = ">=";
      baseConfig.value = 1;
    }

    setNodes((prev) => [
      ...prev,
      {
        id,
        type,
        name: `${type} ${idx}`,
        position_x: 120 + (idx % 3) * 220,
        position_y: 80 + (idx % 2) * 120,
        config_json: baseConfig,
      },
    ]);
    setSelectedNodeId(id);
  }

  function removeNode(nodeId: string) {
    if (nodeId === "start-1") return;
    setNodes((prev) => prev.filter((node) => node.id !== nodeId));
    setEdges((prev) => prev.filter((edge) => edge.source_node_id !== nodeId && edge.target_node_id !== nodeId));
    if (selectedNodeId === nodeId) {
      setSelectedNodeId(null);
    }
  }

  function addEdge() {
    if (nodes.length < 2) return;
    const source = nodes[0]?.id;
    const target = nodes[1]?.id;
    if (!source || !target) return;

    setEdges((prev) => [
      ...prev,
      {
        id: `edge-${nextEdgeId.current++}`,
        source_node_id: source,
        target_node_id: target,
        transition_type: "on_success",
        label: "",
        priority: 0,
      },
    ]);
  }

  function updateNode(nodeId: string, patch: Partial<PipelineNodeInput>) {
    setNodes((prev) => prev.map((node) => (node.id === nodeId ? { ...node, ...patch } : node)));
  }

  function updateEdge(edgeId: string, patch: Partial<PipelineEdgeInput>) {
    setEdges((prev) => prev.map((edge) => (edge.id === edgeId ? { ...edge, ...patch } : edge)));
  }

  async function saveDraft(showToast = true): Promise<string | null> {
    if (!pipelineName.trim()) {
      toast.error(t("createRun.pipelineNameRequired"));
      return null;
    }

    if (!pipelineId) {
      const created = await createPipelineMutation.mutateAsync({
        name: pipelineName.trim(),
        description: pipelineDescription.trim(),
        nodes,
        edges,
      });
      setPipelineId(created.id);
      if (showToast) toast.success(t("createRun.pipelineSaved"));
      return created.id;
    }

    await updatePipelineMutation.mutateAsync({
      id: pipelineId,
      data: {
        name: pipelineName.trim(),
        description: pipelineDescription.trim(),
        nodes,
        edges,
      },
    });
    if (showToast) toast.success(t("createRun.pipelineUpdated"));
    return pipelineId;
  }

  async function handleValidate() {
    try {
      const id = await saveDraft(false);
      if (!id) return;
      const res = await validatePipelineMutation.mutateAsync(id);
      setValidationErrors(res.errors ?? []);
      setValidationWarnings(res.warnings ?? []);
      if (res.valid) {
        toast.success(t("createRun.pipelineValid"));
      } else {
        toast.error(t("createRun.pipelineInvalid"));
      }
    } catch {
      toast.error(t("createRun.pipelineValidateFailed"));
    }
  }

  async function handleRun() {
    if (!userTask.trim()) {
      toast.error(t("createRun.taskRequired"));
      return;
    }

    try {
      const id = await saveDraft(false);
      if (!id) return;

      const validation = await validatePipelineMutation.mutateAsync(id);
      setValidationErrors(validation.errors ?? []);
      setValidationWarnings(validation.warnings ?? []);
      if (!validation.valid) {
        toast.error(t("createRun.pipelineInvalid"));
        return;
      }

      const run = await runPipelineMutation.mutateAsync({
        id,
        data: {
          user_task: userTask.trim(),
        },
      });
      onRunCreated(run.id);
    } catch {
      toast.error(t("createRun.pipelineRunFailed"));
    }
  }

  return (
    <div className="grid grid-cols-1 xl:grid-cols-[220px_minmax(0,1fr)_280px] gap-4">
      <div className="rounded-lg border border-border p-3 space-y-3">
        <p className="text-xs uppercase tracking-wide text-muted-foreground">{t("createRun.palette")}</p>
        {(["start", "agent", "condition", "approval", "end"] as PipelineModeNodeType[]).map((type) => (
          <button
            key={type}
            type="button"
            onClick={() => addNode(type)}
            className="w-full rounded-md border border-border px-2 py-1.5 text-left text-sm hover:bg-muted transition-colors"
            disabled={isBusy}
          >
            + {type}
          </button>
        ))}
        <div className="pt-2 border-t border-border space-y-2">
          <label className="block text-xs text-muted-foreground">{t("createRun.pipelineName")}</label>
          <input
            value={pipelineName}
            onChange={(e) => setPipelineName(e.target.value)}
            className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
          />
          <label className="block text-xs text-muted-foreground">{t("createRun.pipelineDescription")}</label>
          <textarea
            value={pipelineDescription}
            onChange={(e) => setPipelineDescription(e.target.value)}
            rows={3}
            className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
          />
        </div>
      </div>

      <div className="space-y-3">
        <div className="rounded-lg border border-border p-3">
          <label className="block text-sm font-medium mb-1.5">
            {t("createRun.taskLabel")} <span className="text-destructive">*</span>
          </label>
          <textarea
            value={userTask}
            onChange={(e) => onUserTaskChange(e.target.value)}
            placeholder={t("createRun.taskPlaceholder")}
            rows={3}
            className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm resize-none"
          />
        </div>

        <div className="rounded-lg border border-border p-3">
          <div className="flex items-center justify-between mb-2">
            <p className="text-sm font-medium">{t("createRun.canvas")}</p>
            <button
              type="button"
              onClick={addEdge}
              className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs hover:bg-muted"
              disabled={isBusy}
            >
              <GitBranch className="h-3.5 w-3.5" />
              {t("createRun.addEdge")}
            </button>
          </div>

          <div className="relative rounded-md border border-dashed border-border bg-muted/30 h-80 overflow-auto">
            <svg className="absolute inset-0 w-full h-full pointer-events-none">
              {edges.map((edge) => {
                const source = nodes.find((node) => node.id === edge.source_node_id);
                const target = nodes.find((node) => node.id === edge.target_node_id);
                if (!source || !target) return null;
                const x1 = (source.position_x ?? 0) + 80;
                const y1 = (source.position_y ?? 0) + 24;
                const x2 = (target.position_x ?? 0) + 80;
                const y2 = (target.position_y ?? 0) + 24;
                const mx = (x1 + x2) / 2;
                const my = (y1 + y2) / 2;

                return (
                  <g key={edge.id}>
                    <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="currentColor" opacity="0.35" />
                    <text x={mx} y={my - 4} textAnchor="middle" fontSize="10" fill="currentColor" opacity="0.7">
                      {edge.transition_type}
                    </text>
                  </g>
                );
              })}
            </svg>

            {nodes.map((node) => (
              <button
                key={node.id}
                type="button"
                onClick={() => setSelectedNodeId(node.id)}
                className={cn(
                  "absolute w-40 rounded-md border p-2 text-left shadow-sm bg-background",
                  selectedNodeId === node.id ? "border-primary" : "border-border"
                )}
                style={{ left: node.position_x ?? 0, top: node.position_y ?? 0 }}
                disabled={isBusy}
              >
                <p className="text-xs text-muted-foreground uppercase">{node.type}</p>
                <p className="text-sm font-medium truncate">{node.name || node.id}</p>
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-lg border border-border p-3 space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium">{t("createRun.edges")}</p>
            <button
              type="button"
              onClick={addEdge}
              className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs hover:bg-muted"
              disabled={isBusy}
            >
              <Plus className="h-3.5 w-3.5" />
              {t("createRun.add")}
            </button>
          </div>

          <div className="space-y-2 max-h-44 overflow-auto pr-1">
            {edges.map((edge) => (
              <div key={edge.id} className="grid grid-cols-[1fr_1fr_1fr_auto] gap-2 items-center">
                <select
                  value={edge.source_node_id}
                  onChange={(e) => updateEdge(edge.id, { source_node_id: e.target.value })}
                  className="rounded-md border border-border bg-background px-2 py-1 text-xs"
                  disabled={isBusy}
                >
                  {nodes.map((node) => (
                    <option key={node.id} value={node.id}>
                      {node.name || node.id}
                    </option>
                  ))}
                </select>
                <select
                  value={edge.target_node_id}
                  onChange={(e) => updateEdge(edge.id, { target_node_id: e.target.value })}
                  className="rounded-md border border-border bg-background px-2 py-1 text-xs"
                  disabled={isBusy}
                >
                  {nodes.map((node) => (
                    <option key={node.id} value={node.id}>
                      {node.name || node.id}
                    </option>
                  ))}
                </select>
                <select
                  value={edge.transition_type}
                  onChange={(e) => updateEdge(edge.id, { transition_type: e.target.value })}
                  className="rounded-md border border-border bg-background px-2 py-1 text-xs"
                  disabled={isBusy}
                >
                  {TRANSITIONS.map((transition) => (
                    <option key={transition} value={transition}>
                      {transition}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => setEdges((prev) => prev.filter((item) => item.id !== edge.id))}
                  className="rounded-md border border-border p-1.5 hover:bg-muted"
                  disabled={isBusy}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>

        {(validationErrors.length > 0 || validationWarnings.length > 0) && (
          <div className="rounded-lg border border-border p-3 space-y-2">
            {validationErrors.length > 0 && (
              <div>
                <div className="inline-flex items-center gap-1 text-xs text-destructive mb-1">
                  <AlertCircle className="h-3.5 w-3.5" />
                  {t("createRun.validationErrors")}
                </div>
                <ul className="text-xs text-destructive space-y-1 list-disc pl-4">
                  {validationErrors.map((err) => (
                    <li key={err}>{err}</li>
                  ))}
                </ul>
              </div>
            )}
            {validationWarnings.length > 0 && (
              <div>
                <div className="inline-flex items-center gap-1 text-xs text-muted-foreground mb-1">
                  <AlertCircle className="h-3.5 w-3.5" />
                  {t("createRun.validationWarnings")}
                </div>
                <ul className="text-xs text-muted-foreground space-y-1 list-disc pl-4">
                  {validationWarnings.map((warn) => (
                    <li key={warn}>{warn}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}

        <div className="flex justify-end gap-2">
          <button
            type="button"
            onClick={handleValidate}
            disabled={isBusy}
            className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm hover:bg-muted disabled:opacity-50"
          >
            <CheckCircle2 className="h-4 w-4" />
            {t("createRun.validate")}
          </button>
          <button
            type="button"
            onClick={() => void saveDraft()}
            disabled={isBusy}
            className="inline-flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm hover:bg-muted disabled:opacity-50"
          >
            <Save className="h-4 w-4" />
            {t("createRun.saveDraft")}
          </button>
          <button
            type="button"
            onClick={handleRun}
            disabled={isBusy}
            className="inline-flex items-center gap-2 rounded-md bg-primary text-primary-foreground px-3 py-2 text-sm hover:bg-primary/90 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {t("createRun.runPipeline")}
          </button>
        </div>
      </div>

      <div className="rounded-lg border border-border p-3">
        <p className="text-xs uppercase tracking-wide text-muted-foreground mb-2">{t("createRun.inspector")}</p>
        {!selectedNode ? (
          <p className="text-sm text-muted-foreground">{t("createRun.selectNode")}</p>
        ) : (
          <div className="space-y-2">
            <label className="block text-xs text-muted-foreground">ID</label>
            <input
              value={selectedNode.id}
              disabled
              className="w-full rounded-md border border-border bg-muted px-2 py-1 text-xs"
            />

            <label className="block text-xs text-muted-foreground">{t("createRun.nodeName")}</label>
            <input
              value={selectedNode.name ?? ""}
              onChange={(e) => updateNode(selectedNode.id, { name: e.target.value })}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
            />

            <label className="block text-xs text-muted-foreground">X</label>
            <input
              type="number"
              value={selectedNode.position_x ?? 0}
              onChange={(e) => updateNode(selectedNode.id, { position_x: Number(e.target.value) })}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
            />
            <label className="block text-xs text-muted-foreground">Y</label>
            <input
              type="number"
              value={selectedNode.position_y ?? 0}
              onChange={(e) => updateNode(selectedNode.id, { position_y: Number(e.target.value) })}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
            />

            {selectedNode.type === "agent" && (
              <>
                <label className="block text-xs text-muted-foreground">{t("createRun.agentLabel")}</label>
                <select
                  value={String(selectedNode.config_json?.agent_name ?? "")}
                  onChange={(e) =>
                    updateNode(selectedNode.id, {
                      config_json: {
                        ...(selectedNode.config_json ?? {}),
                        agent_name: e.target.value,
                      },
                    })
                  }
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                >
                  <option value="">{t("createRun.autoSelect")}</option>
                  {agents.map((agent) => (
                    <option key={agent.id} value={agent.name}>
                      {agent.name}
                    </option>
                  ))}
                </select>
              </>
            )}

            {selectedNode.type === "condition" && (
              <>
                <label className="block text-xs text-muted-foreground">Field</label>
                <input
                  value={String(selectedNode.config_json?.field ?? "")}
                  onChange={(e) =>
                    updateNode(selectedNode.id, {
                      config_json: {
                        ...(selectedNode.config_json ?? {}),
                        field: e.target.value,
                      },
                    })
                  }
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                />
                <label className="block text-xs text-muted-foreground">Operator</label>
                <select
                  value={String(selectedNode.config_json?.operator ?? "==")}
                  onChange={(e) =>
                    updateNode(selectedNode.id, {
                      config_json: {
                        ...(selectedNode.config_json ?? {}),
                        operator: e.target.value,
                      },
                    })
                  }
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                >
                  <option value="==">==</option>
                  <option value="!=">!=</option>
                  <option value=">">&gt;</option>
                  <option value=">=">&gt;=</option>
                  <option value="<">&lt;</option>
                  <option value="<=">&lt;=</option>
                  <option value="contains">contains</option>
                  <option value="exists">exists</option>
                </select>
                <label className="block text-xs text-muted-foreground">Value</label>
                <input
                  value={String(selectedNode.config_json?.value ?? "")}
                  onChange={(e) =>
                    updateNode(selectedNode.id, {
                      config_json: {
                        ...(selectedNode.config_json ?? {}),
                        value: e.target.value,
                      },
                    })
                  }
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                />
              </>
            )}

            <button
              type="button"
              onClick={() => removeNode(selectedNode.id)}
              disabled={isBusy || selectedNode.type === "start"}
              className="w-full mt-2 inline-flex items-center justify-center gap-2 rounded-md border border-border px-3 py-2 text-sm hover:bg-muted disabled:opacity-50"
            >
              <Trash2 className="h-4 w-4" />
              {t("createRun.deleteNode")}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
