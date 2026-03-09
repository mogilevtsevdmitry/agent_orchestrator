import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  CircleDot,
  GitBranch,
  Hand,
  LocateFixed,
  MousePointer2,
  Save,
  Send,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { toast } from "sonner";
import type {
  AgentDetailResponse,
  PipelineEdgeInput,
  PipelineNodeInput,
} from "@/lib/api-client";
import {
  useCreatePipeline,
  useRunPipeline,
  useUpdatePipeline,
  useValidatePipeline,
} from "@/hooks/use-pipelines";
import { cn } from "@/lib/utils";

type PipelineModeNodeType = "start" | "agent" | "condition" | "approval" | "end";
type CanvasMode = "select" | "connect" | "pan";
type SaveState = "idle" | "saving" | "saved" | "error";

const TRANSITIONS = [
  "on_success",
  "on_failure",
  "on_condition_true",
  "on_condition_false",
  "on_approved",
  "on_rejected",
  "on_timeout",
  "fallback",
] as const;

interface LocalValidation {
  errors: string[];
  warnings: string[];
  nodeErrors: Record<string, string[]>;
}

interface VisualPipelineBuilderProps {
  agents: AgentDetailResponse[];
  userTask: string;
  onUserTaskChange: (value: string) => void;
  onRunCreated: (runId: string) => void;
  disabled?: boolean;
  t: (key: string, params?: Record<string, string | number>) => string;
}

interface DragState {
  nodeId: string;
  startClientX: number;
  startClientY: number;
  originX: number;
  originY: number;
}

interface PanState {
  startClientX: number;
  startClientY: number;
  originX: number;
  originY: number;
}

interface Viewport {
  x: number;
  y: number;
  zoom: number;
}

function addNodeError(map: Record<string, string[]>, nodeId: string, message: string) {
  if (!map[nodeId]) {
    map[nodeId] = [];
  }
  map[nodeId].push(message);
}

function validateLocalGraph(nodes: PipelineNodeInput[], edges: PipelineEdgeInput[]): LocalValidation {
  const errors: string[] = [];
  const warnings: string[] = [];
  const nodeErrors: Record<string, string[]> = {};

  const starts = nodes.filter((node) => node.type === "start");
  const ends = nodes.filter((node) => node.type === "end");

  if (starts.length !== 1) {
    errors.push("Должен быть ровно один Start узел.");
  }
  if (ends.length < 1) {
    errors.push("Нужен хотя бы один End узел.");
  }

  const nodeIds = new Set(nodes.map((node) => node.id));
  for (const edge of edges) {
    if (!nodeIds.has(edge.source_node_id)) {
      errors.push(`Связь ${edge.id}: источник '${edge.source_node_id}' не найден.`);
    }
    if (!nodeIds.has(edge.target_node_id)) {
      errors.push(`Связь ${edge.id}: цель '${edge.target_node_id}' не найдена.`);
    }
  }

  for (const node of nodes) {
    const outgoing = edges.filter((edge) => edge.source_node_id === node.id);
    const outgoingTransitions = new Set(outgoing.map((edge) => edge.transition_type));

    if (node.type === "agent") {
      const agentName = String(node.config_json?.agent_name ?? "").trim();
      if (!agentName) {
        const message = "Agent node: не выбран агент.";
        errors.push(`${node.name || node.id}: ${message}`);
        addNodeError(nodeErrors, node.id, message);
      }
    }

    if (node.type === "condition") {
      if (!outgoingTransitions.has("on_condition_true")) {
        const message = "Condition node: отсутствует true-ветка.";
        errors.push(`${node.name || node.id}: ${message}`);
        addNodeError(nodeErrors, node.id, message);
      }
      if (!outgoingTransitions.has("on_condition_false")) {
        const message = "Condition node: отсутствует false-ветка.";
        errors.push(`${node.name || node.id}: ${message}`);
        addNodeError(nodeErrors, node.id, message);
      }
    }

    if (node.type === "approval") {
      if (!outgoingTransitions.has("on_approved")) {
        const message = "Approval node: отсутствует approved-ветка.";
        errors.push(`${node.name || node.id}: ${message}`);
        addNodeError(nodeErrors, node.id, message);
      }
      if (!outgoingTransitions.has("on_rejected")) {
        const message = "Approval node: отсутствует rejected-ветка.";
        errors.push(`${node.name || node.id}: ${message}`);
        addNodeError(nodeErrors, node.id, message);
      }
    }

    if (node.type !== "end" && outgoing.length === 0) {
      const message = "У узла нет исходящих переходов.";
      errors.push(`${node.name || node.id}: ${message}`);
      addNodeError(nodeErrors, node.id, message);
    }
  }

  if (starts.length === 1) {
    const reachable = new Set<string>();
    const queue: string[] = [starts[0].id];

    while (queue.length > 0) {
      const current = queue.shift();
      if (!current || reachable.has(current)) continue;
      reachable.add(current);
      for (const edge of edges) {
        if (edge.source_node_id === current && !reachable.has(edge.target_node_id)) {
          queue.push(edge.target_node_id);
        }
      }
    }

    const unreachable = nodes.filter((node) => !reachable.has(node.id));
    for (const node of unreachable) {
      warnings.push(`Недостижимый узел: ${node.name || node.id}.`);
      addNodeError(nodeErrors, node.id, "Недостижимый узел.");
    }
  }

  return { errors, warnings, nodeErrors };
}

function defaultTransitionForSource(
  sourceType: string,
  existing: PipelineEdgeInput[]
): (typeof TRANSITIONS)[number] {
  if (sourceType === "condition") {
    const hasTrue = existing.some((edge) => edge.transition_type === "on_condition_true");
    return hasTrue ? "on_condition_false" : "on_condition_true";
  }
  if (sourceType === "approval") {
    const hasApproved = existing.some((edge) => edge.transition_type === "on_approved");
    return hasApproved ? "on_rejected" : "on_approved";
  }
  if (sourceType === "start") return "on_success";
  return "on_success";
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
  const [viewport, setViewport] = useState<Viewport>({ x: 140, y: 120, zoom: 1 });
  const [canvasMode, setCanvasMode] = useState<CanvasMode>("select");
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState("");

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>("start-1");
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [connectSourceNodeId, setConnectSourceNodeId] = useState<string | null>(null);
  const [isSpacePressed, setIsSpacePressed] = useState(false);
  const [draggingNodeId, setDraggingNodeId] = useState<string | null>(null);

  const [serverValidationErrors, setServerValidationErrors] = useState<string[]>([]);
  const [serverValidationWarnings, setServerValidationWarnings] = useState<string[]>([]);

  const [nodes, setNodes] = useState<PipelineNodeInput[]>([
    {
      id: "start-1",
      type: "start",
      name: "Start",
      position_x: 80,
      position_y: 100,
      config_json: {},
    },
    {
      id: "agent-1",
      type: "agent",
      name: "Developer",
      position_x: 360,
      position_y: 100,
      config_json: { agent_name: "" },
    },
    {
      id: "end-1",
      type: "end",
      name: "End",
      position_x: 640,
      position_y: 100,
      config_json: {},
    },
  ]);
  const [edges, setEdges] = useState<PipelineEdgeInput[]>([
    {
      id: "edge-1",
      source_node_id: "start-1",
      target_node_id: "agent-1",
      transition_type: "on_success",
      label: "",
      priority: 0,
    },
    {
      id: "edge-2",
      source_node_id: "agent-1",
      target_node_id: "end-1",
      transition_type: "on_success",
      label: "",
      priority: 0,
    },
  ]);

  const nodeCounter = useRef(2);
  const edgeCounter = useRef(3);
  const canvasRef = useRef<HTMLDivElement | null>(null);
  const viewportRef = useRef(viewport);
  const dragRef = useRef<DragState | null>(null);
  const panRef = useRef<PanState | null>(null);

  const [lastSavedSignature, setLastSavedSignature] = useState("");

  useEffect(() => {
    viewportRef.current = viewport;
  }, [viewport]);

  const selectedNode = useMemo(
    () => nodes.find((node) => node.id === selectedNodeId) ?? null,
    [nodes, selectedNodeId]
  );
  const selectedEdge = useMemo(
    () => edges.find((edge) => edge.id === selectedEdgeId) ?? null,
    [edges, selectedEdgeId]
  );

  const localValidation = useMemo(() => validateLocalGraph(nodes, edges), [nodes, edges]);

  const graphSignature = useMemo(
    () => JSON.stringify({ pipelineName, pipelineDescription, nodes, edges }),
    [pipelineName, pipelineDescription, nodes, edges]
  );
  const hasUnsavedChanges = Boolean(pipelineId) && graphSignature !== lastSavedSignature;

  const isBusy =
    disabled ||
    createPipelineMutation.isPending ||
    updatePipelineMutation.isPending ||
    validatePipelineMutation.isPending ||
    runPipelineMutation.isPending;

  const zoomIn = useCallback(() => {
    setViewport((prev) => ({ ...prev, zoom: Math.min(prev.zoom * 1.1, 2.5) }));
  }, []);

  const zoomOut = useCallback(() => {
    setViewport((prev) => ({ ...prev, zoom: Math.max(prev.zoom / 1.1, 0.3) }));
  }, []);

  const fitToView = useCallback(() => {
    if (!canvasRef.current || nodes.length === 0) return;

    const width = 170;
    const height = 84;
    let minX = Number.POSITIVE_INFINITY;
    let minY = Number.POSITIVE_INFINITY;
    let maxX = Number.NEGATIVE_INFINITY;
    let maxY = Number.NEGATIVE_INFINITY;

    for (const node of nodes) {
      const x = node.position_x ?? 0;
      const y = node.position_y ?? 0;
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x + width);
      maxY = Math.max(maxY, y + height);
    }

    const rect = canvasRef.current.getBoundingClientRect();
    const availableW = Math.max(rect.width - 160, 1);
    const availableH = Math.max(rect.height - 120, 1);
    const nextZoom = Math.min(Math.max(Math.min(availableW / (maxX - minX), availableH / (maxY - minY)), 0.3), 2.5);

    const centerX = (minX + maxX) / 2;
    const centerY = (minY + maxY) / 2;

    setViewport({
      zoom: nextZoom,
      x: rect.width / 2 - centerX * nextZoom,
      y: rect.height / 2 - centerY * nextZoom,
    });
  }, [nodes]);

  const clearSelection = useCallback(() => {
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
  }, []);

  const removeEdge = useCallback((edgeId: string) => {
    setEdges((prev) => prev.filter((edge) => edge.id !== edgeId));
    setSelectedEdgeId((prev) => (prev === edgeId ? null : prev));
  }, []);

  const removeNode = useCallback((nodeId: string) => {
    setNodes((prev) => prev.filter((node) => node.id !== nodeId));
    setEdges((prev) => prev.filter((edge) => edge.source_node_id !== nodeId && edge.target_node_id !== nodeId));
    setSelectedNodeId((prev) => (prev === nodeId ? null : prev));
    setSelectedEdgeId((prev) => {
      const removed = edges.find((edge) => edge.id === prev);
      if (!removed) return prev;
      if (removed.source_node_id === nodeId || removed.target_node_id === nodeId) return null;
      return prev;
    });
    setConnectSourceNodeId((prev) => (prev === nodeId ? null : prev));
  }, [edges]);

  const addNode = useCallback((type: PipelineModeNodeType) => {
    const index = nodeCounter.current;
    nodeCounter.current += 1;
    const id = `${type}-${index}`;

    const config: Record<string, unknown> = {};
    if (type === "agent") {
      config.agent_name = agents[0]?.name ?? "";
      config.instruction_template = "";
    }
    if (type === "condition") {
      config.field = "run.retry_count";
      config.operator = ">=";
      config.value = 1;
    }
    if (type === "approval") {
      config.approval_type = "manual_review";
      config.message = "Review node output";
      config.timeout_seconds = 3600;
    }
    if (type === "end") {
      config.result_type = "success";
    }

    const nextNode: PipelineNodeInput = {
      id,
      type,
      name: `${type} ${index}`,
      position_x: 120 + ((index - 1) % 4) * 210,
      position_y: 120 + ((index - 1) % 2) * 140,
      config_json: config,
    };

    setNodes((prev) => [...prev, nextNode]);
    setSelectedNodeId(id);
    setSelectedEdgeId(null);
  }, [agents]);

  const connectNodes = useCallback((sourceId: string, targetId: string) => {
    if (sourceId === targetId) return;
    const sourceNode = nodes.find((node) => node.id === sourceId);
    if (!sourceNode) return;

    const bySource = edges.filter((edge) => edge.source_node_id === sourceId);
    const transition = defaultTransitionForSource(sourceNode.type, bySource);

    const edgeId = `edge-${edgeCounter.current}`;
    edgeCounter.current += 1;

    const nextEdge: PipelineEdgeInput = {
      id: edgeId,
      source_node_id: sourceId,
      target_node_id: targetId,
      transition_type: transition,
      label: "",
      priority: bySource.length,
    };

    setEdges((prev) => [...prev, nextEdge]);
    setSelectedEdgeId(edgeId);
    setSelectedNodeId(null);
  }, [edges, nodes]);

  const updateNode = useCallback((nodeId: string, patch: Partial<PipelineNodeInput>) => {
    setNodes((prev) => prev.map((node) => (node.id === nodeId ? { ...node, ...patch } : node)));
  }, []);

  const updateNodeConfig = useCallback((nodeId: string, patch: Record<string, unknown>) => {
    setNodes((prev) =>
      prev.map((node) => {
        if (node.id !== nodeId) return node;
        return {
          ...node,
          config_json: {
            ...(node.config_json ?? {}),
            ...patch,
          },
        };
      })
    );
  }, []);

  const updateEdge = useCallback((edgeId: string, patch: Partial<PipelineEdgeInput>) => {
    setEdges((prev) => prev.map((edge) => (edge.id === edgeId ? { ...edge, ...patch } : edge)));
  }, []);

  const saveDraft = useCallback(async (showToast = true): Promise<string | null> => {
    if (!pipelineName.trim()) {
      toast.error(t("createRun.pipelineNameRequired"));
      return null;
    }

    setSaveState("saving");
    setSaveError("");

    try {
      if (!pipelineId) {
        const created = await createPipelineMutation.mutateAsync({
          name: pipelineName.trim(),
          description: pipelineDescription.trim(),
          nodes,
          edges,
        });
        setPipelineId(created.id);
        setLastSavedSignature(graphSignature);
        setSaveState("saved");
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
      setLastSavedSignature(graphSignature);
      setSaveState("saved");
      if (showToast) toast.success(t("createRun.pipelineUpdated"));
      return pipelineId;
    } catch {
      setSaveState("error");
      setSaveError(t("createRun.pipelineSaveFailed"));
      if (showToast) toast.error(t("createRun.pipelineSaveFailed"));
      return null;
    }
  }, [
    createPipelineMutation,
    edges,
    graphSignature,
    nodes,
    pipelineDescription,
    pipelineId,
    pipelineName,
    t,
    updatePipelineMutation,
  ]);

  const handleValidate = useCallback(async () => {
    if (localValidation.errors.length > 0) {
      toast.error(t("createRun.pipelineInvalid"));
      return;
    }

    const id = await saveDraft(false);
    if (!id) return;

    try {
      const res = await validatePipelineMutation.mutateAsync(id);
      setServerValidationErrors(res.errors ?? []);
      setServerValidationWarnings(res.warnings ?? []);
      if (res.valid) {
        toast.success(t("createRun.pipelineValid"));
      } else {
        toast.error(t("createRun.pipelineInvalid"));
      }
    } catch {
      toast.error(t("createRun.pipelineValidateFailed"));
    }
  }, [localValidation.errors.length, saveDraft, t, validatePipelineMutation]);

  const handleRun = useCallback(async () => {
    if (!userTask.trim()) {
      toast.error(t("createRun.taskRequired"));
      return;
    }
    if (localValidation.errors.length > 0) {
      toast.error(t("createRun.pipelineInvalid"));
      return;
    }

    const id = await saveDraft(false);
    if (!id) return;

    try {
      const validation = await validatePipelineMutation.mutateAsync(id);
      setServerValidationErrors(validation.errors ?? []);
      setServerValidationWarnings(validation.warnings ?? []);
      if (!validation.valid) {
        toast.error(t("createRun.pipelineInvalid"));
        return;
      }

      const run = await runPipelineMutation.mutateAsync({
        id,
        data: { user_task: userTask.trim() },
      });
      onRunCreated(run.id);
    } catch {
      toast.error(t("createRun.pipelineRunFailed"));
    }
  }, [
    localValidation.errors.length,
    onRunCreated,
    runPipelineMutation,
    saveDraft,
    t,
    userTask,
    validatePipelineMutation,
  ]);

  const handleDeleteSelection = useCallback(() => {
    if (selectedEdgeId) {
      removeEdge(selectedEdgeId);
      return;
    }
    if (selectedNodeId) {
      removeNode(selectedNodeId);
    }
  }, [removeEdge, removeNode, selectedEdgeId, selectedNodeId]);

  useEffect(() => {
    if (!pipelineId) return;
    if (graphSignature === lastSavedSignature) return;

    const timer = setTimeout(() => {
      setSaveState("saving");
      setSaveError("");
      updatePipelineMutation.mutate(
        {
          id: pipelineId,
          data: {
            name: pipelineName.trim(),
            description: pipelineDescription.trim(),
            nodes,
            edges,
          },
        },
        {
          onSuccess: () => {
            setLastSavedSignature(graphSignature);
            setSaveState("saved");
          },
          onError: () => {
            setSaveState("error");
            setSaveError(t("createRun.pipelineAutoSaveFailed"));
          },
        }
      );
    }, 1200);

    return () => clearTimeout(timer);
  }, [
    edges,
    graphSignature,
    lastSavedSignature,
    nodes,
    pipelineDescription,
    pipelineId,
    pipelineName,
    t,
    updatePipelineMutation,
  ]);

  useEffect(() => {
    const onMouseMove = (event: MouseEvent) => {
      const drag = dragRef.current;
      if (drag) {
        const zoom = viewportRef.current.zoom;
        const dx = (event.clientX - drag.startClientX) / zoom;
        const dy = (event.clientY - drag.startClientY) / zoom;
        setNodes((prev) =>
          prev.map((node) =>
            node.id === drag.nodeId
              ? {
                  ...node,
                  position_x: drag.originX + dx,
                  position_y: drag.originY + dy,
                }
              : node
          )
        );
        return;
      }

      const pan = panRef.current;
      if (pan) {
        const dx = event.clientX - pan.startClientX;
        const dy = event.clientY - pan.startClientY;
        setViewport((prev) => ({
          ...prev,
          x: pan.originX + dx,
          y: pan.originY + dy,
        }));
      }
    };

    const onMouseUp = () => {
      dragRef.current = null;
      panRef.current = null;
      setDraggingNodeId(null);
    };

    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const isInput =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target?.isContentEditable;
      if (isInput) return;

      if (event.code === "Space") {
        setIsSpacePressed(true);
        return;
      }

      if (event.key === "Delete" || event.key === "Backspace") {
        if (selectedNodeId || selectedEdgeId) {
          event.preventDefault();
          handleDeleteSelection();
        }
      }

      if (event.key.toLowerCase() === "v") {
        setCanvasMode("select");
      }
      if (event.key.toLowerCase() === "c") {
        setCanvasMode("connect");
      }
      if (event.key.toLowerCase() === "h") {
        setCanvasMode("pan");
      }
    };

    const onKeyUp = (event: KeyboardEvent) => {
      if (event.code === "Space") {
        setIsSpacePressed(false);
      }
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, [handleDeleteSelection, selectedEdgeId, selectedNodeId]);

  function handleCanvasWheel(event: React.WheelEvent<HTMLDivElement>) {
    event.preventDefault();
    if (!canvasRef.current) return;

    const rect = canvasRef.current.getBoundingClientRect();
    const cursorX = event.clientX - rect.left;
    const cursorY = event.clientY - rect.top;

    const scaleFactor = event.deltaY < 0 ? 1.1 : 0.9;
    const nextZoom = Math.min(Math.max(viewportRef.current.zoom * scaleFactor, 0.3), 2.5);

    const worldX = (cursorX - viewportRef.current.x) / viewportRef.current.zoom;
    const worldY = (cursorY - viewportRef.current.y) / viewportRef.current.zoom;

    setViewport({
      zoom: nextZoom,
      x: cursorX - worldX * nextZoom,
      y: cursorY - worldY * nextZoom,
    });
  }

  function handleCanvasMouseDown(event: React.MouseEvent<HTMLDivElement>) {
    if (event.button === 1 || canvasMode === "pan" || isSpacePressed) {
      event.preventDefault();
      panRef.current = {
        startClientX: event.clientX,
        startClientY: event.clientY,
        originX: viewportRef.current.x,
        originY: viewportRef.current.y,
      };
      return;
    }

    clearSelection();
    setConnectSourceNodeId(null);
  }

  function handleNodeMouseDown(event: React.MouseEvent<HTMLButtonElement>, node: PipelineNodeInput) {
    event.stopPropagation();

    if (canvasMode === "connect") {
      if (!connectSourceNodeId) {
        setConnectSourceNodeId(node.id);
        setSelectedNodeId(node.id);
        setSelectedEdgeId(null);
        return;
      }

      connectNodes(connectSourceNodeId, node.id);
      setConnectSourceNodeId(node.id);
      return;
    }

    if (event.button !== 0 || canvasMode === "pan" || isSpacePressed) {
      return;
    }

    dragRef.current = {
      nodeId: node.id,
      startClientX: event.clientX,
      startClientY: event.clientY,
      originX: node.position_x ?? 0,
      originY: node.position_y ?? 0,
    };
    setDraggingNodeId(node.id);
    setSelectedNodeId(node.id);
    setSelectedEdgeId(null);
  }

  const hasAnyErrors = localValidation.errors.length > 0 || serverValidationErrors.length > 0;

  return (
    <div className="h-full min-h-0 grid grid-cols-[240px_minmax(0,1fr)_320px] bg-background">
      <div className="border-r border-border flex flex-col min-h-0">
        <div className="px-4 py-3 border-b border-border">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">{t("createRun.palette")}</p>
        </div>

        <div className="p-3 space-y-2 overflow-auto">
          {(["start", "agent", "condition", "approval", "end"] as PipelineModeNodeType[]).map((type) => (
            <button
              key={type}
              type="button"
              onClick={() => addNode(type)}
              disabled={isBusy}
              className="w-full rounded-md border border-border px-3 py-2 text-left text-sm hover:bg-muted disabled:opacity-50"
            >
              + {type}
            </button>
          ))}

          <div className="pt-3 mt-3 border-t border-border space-y-2">
            <label className="block text-xs text-muted-foreground">{t("createRun.pipelineName")}</label>
            <input
              value={pipelineName}
              onChange={(event) => setPipelineName(event.target.value)}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
            />

            <label className="block text-xs text-muted-foreground">{t("createRun.pipelineDescription")}</label>
            <textarea
              value={pipelineDescription}
              onChange={(event) => setPipelineDescription(event.target.value)}
              rows={3}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
            />

            <label className="block text-xs text-muted-foreground">{t("createRun.taskLabel")}</label>
            <textarea
              value={userTask}
              onChange={(event) => onUserTaskChange(event.target.value)}
              rows={4}
              placeholder={t("createRun.taskPlaceholder")}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
            />
          </div>
        </div>

        <div className="mt-auto p-3 border-t border-border space-y-2 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">{t("createRun.saveStatus")}</span>
            <span
              className={cn(
                "font-medium",
                saveState === "saved" && "text-emerald-600",
                saveState === "saving" && "text-muted-foreground",
                saveState === "error" && "text-destructive"
              )}
            >
              {saveState === "saving"
                ? t("createRun.saving")
                : saveState === "saved"
                  ? t("createRun.saved")
                  : saveState === "error"
                    ? t("createRun.saveFailed")
                    : hasUnsavedChanges
                      ? t("createRun.unsaved")
                      : t("createRun.idle")}
            </span>
          </div>
          {saveError && <p className="text-destructive">{saveError}</p>}
          {pipelineId && <p className="text-muted-foreground">ID: {pipelineId}</p>}
        </div>
      </div>

      <div className="min-h-0 flex flex-col">
        <div className="h-12 border-b border-border px-3 flex items-center justify-between bg-background">
          <div className="inline-flex items-center rounded-md border border-border p-1 gap-1">
            <button
              type="button"
              onClick={() => {
                setCanvasMode("select");
                setConnectSourceNodeId(null);
              }}
              className={cn(
                "inline-flex items-center gap-1 rounded px-2 py-1 text-xs",
                canvasMode === "select" ? "bg-primary text-primary-foreground" : "hover:bg-muted"
              )}
            >
              <MousePointer2 className="h-3.5 w-3.5" />
              {t("createRun.modeSelect")}
            </button>
            <button
              type="button"
              onClick={() => setCanvasMode("connect")}
              className={cn(
                "inline-flex items-center gap-1 rounded px-2 py-1 text-xs",
                canvasMode === "connect" ? "bg-primary text-primary-foreground" : "hover:bg-muted"
              )}
            >
              <CircleDot className="h-3.5 w-3.5" />
              {t("createRun.modeConnect")}
            </button>
            <button
              type="button"
              onClick={() => {
                setCanvasMode("pan");
                setConnectSourceNodeId(null);
              }}
              className={cn(
                "inline-flex items-center gap-1 rounded px-2 py-1 text-xs",
                canvasMode === "pan" ? "bg-primary text-primary-foreground" : "hover:bg-muted"
              )}
            >
              <Hand className="h-3.5 w-3.5" />
              {t("createRun.modePan")}
            </button>
          </div>

          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={zoomOut}
              className="rounded-md border border-border p-1.5 hover:bg-muted"
              title={t("createRun.zoomOut")}
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={zoomIn}
              className="rounded-md border border-border p-1.5 hover:bg-muted"
              title={t("createRun.zoomIn")}
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={fitToView}
              className="rounded-md border border-border p-1.5 hover:bg-muted"
              title={t("createRun.fitView")}
            >
              <LocateFixed className="h-3.5 w-3.5" />
            </button>
            <span className="text-xs text-muted-foreground min-w-12 text-right">
              {Math.round(viewport.zoom * 100)}%
            </span>
          </div>
        </div>

        <div
          ref={canvasRef}
          className={cn(
            "relative flex-1 min-h-0 overflow-hidden bg-[radial-gradient(circle_at_1px_1px,hsl(var(--border))_1px,transparent_0)] bg-[size:20px_20px]",
            "select-none",
            canvasMode === "pan" || isSpacePressed ? "cursor-grab" : "cursor-default"
          )}
          onWheel={handleCanvasWheel}
          onMouseDown={handleCanvasMouseDown}
        >
          <svg className="absolute inset-0 h-full w-full">
            <g transform={`translate(${viewport.x} ${viewport.y}) scale(${viewport.zoom})`}>
              {edges.map((edge) => {
                const source = nodes.find((node) => node.id === edge.source_node_id);
                const target = nodes.find((node) => node.id === edge.target_node_id);
                if (!source || !target) return null;

                const x1 = (source.position_x ?? 0) + 170;
                const y1 = (source.position_y ?? 0) + 42;
                const x2 = target.position_x ?? 0;
                const y2 = (target.position_y ?? 0) + 42;
                const cx = (x1 + x2) / 2;
                const cy = (y1 + y2) / 2;
                const selected = selectedEdgeId === edge.id;

                return (
                  <g key={edge.id}>
                    <line
                      x1={x1}
                      y1={y1}
                      x2={x2}
                      y2={y2}
                      stroke={selected ? "hsl(var(--primary))" : "hsl(var(--muted-foreground))"}
                      strokeWidth={selected ? 2.5 : 1.6}
                      opacity={selected ? 1 : 0.7}
                    />
                    <line
                      x1={x1}
                      y1={y1}
                      x2={x2}
                      y2={y2}
                      stroke="transparent"
                      strokeWidth={16}
                      onMouseDown={(event) => {
                        event.stopPropagation();
                        setSelectedEdgeId(edge.id);
                        setSelectedNodeId(null);
                        setConnectSourceNodeId(null);
                      }}
                    />
                    <text
                      x={cx}
                      y={cy - 6}
                      textAnchor="middle"
                      fontSize="11"
                      fill={selected ? "hsl(var(--primary))" : "hsl(var(--muted-foreground))"}
                    >
                      {edge.transition_type}
                    </text>
                  </g>
                );
              })}
            </g>
          </svg>

          <div
            className="absolute inset-0"
            style={{
              transform: `translate(${viewport.x}px, ${viewport.y}px) scale(${viewport.zoom})`,
              transformOrigin: "0 0",
            }}
          >
            {nodes.map((node) => {
              const isSelected = selectedNodeId === node.id;
              const isConnectingFrom = connectSourceNodeId === node.id && canvasMode === "connect";
              const nodeErrors = localValidation.nodeErrors[node.id] ?? [];
              const hasNodeErrors = nodeErrors.length > 0;

              return (
                <button
                  key={node.id}
                  type="button"
                  onMouseDown={(event) => handleNodeMouseDown(event, node)}
                  className={cn(
                    "absolute w-[170px] rounded-md border bg-card p-2 text-left shadow-sm transition",
                    "hover:shadow",
                    isSelected ? "border-primary ring-2 ring-primary/20" : "border-border",
                    isConnectingFrom && "border-emerald-500 ring-2 ring-emerald-500/20",
                    hasNodeErrors && "border-destructive/70",
                    draggingNodeId === node.id && "cursor-grabbing"
                  )}
                  style={{ left: node.position_x ?? 0, top: node.position_y ?? 0 }}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10px] uppercase tracking-wide text-muted-foreground">{node.type}</span>
                    {hasNodeErrors && <AlertCircle className="h-3.5 w-3.5 text-destructive" />}
                  </div>
                  <p className="text-sm font-medium truncate mt-0.5">{node.name || node.id}</p>
                  {node.type === "agent" && (
                    <p className="text-xs text-muted-foreground truncate mt-1">
                      {String(node.config_json?.agent_name ?? t("createRun.notConfigured"))}
                    </p>
                  )}
                  {node.type === "condition" && (
                    <p className="text-xs text-muted-foreground truncate mt-1">
                      {String(node.config_json?.field ?? "field")} {String(node.config_json?.operator ?? "==")} {String(node.config_json?.value ?? "")}
                    </p>
                  )}
                </button>
              );
            })}
          </div>

          {canvasMode === "connect" && (
            <div className="absolute left-3 bottom-3 rounded-md border border-border bg-background/95 px-2.5 py-1.5 text-xs text-muted-foreground">
              {connectSourceNodeId
                ? t("createRun.connectHintTarget")
                : t("createRun.connectHintSource")}
            </div>
          )}
        </div>

        <div className="h-12 border-t border-border px-3 flex items-center justify-between bg-background">
          <div className="inline-flex items-center gap-2 text-xs">
            {hasAnyErrors ? (
              <span className="inline-flex items-center gap-1 text-destructive">
                <AlertCircle className="h-3.5 w-3.5" />
                {t("createRun.pipelineInvalid")}
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-emerald-600">
                <CheckCircle2 className="h-3.5 w-3.5" />
                {t("createRun.pipelineLooksGood")}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleValidate}
              disabled={isBusy}
              className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1.5 text-xs hover:bg-muted disabled:opacity-50"
            >
              <CheckCircle2 className="h-3.5 w-3.5" />
              {t("createRun.validate")}
            </button>
            <button
              type="button"
              onClick={() => void saveDraft(true)}
              disabled={isBusy}
              className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1.5 text-xs hover:bg-muted disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {t("createRun.saveDraft")}
            </button>
            <button
              type="button"
              onClick={handleRun}
              disabled={isBusy}
              className="inline-flex items-center gap-1.5 rounded-md bg-primary text-primary-foreground px-2.5 py-1.5 text-xs hover:bg-primary/90 disabled:opacity-50"
            >
              <Send className="h-3.5 w-3.5" />
              {t("createRun.runPipeline")}
            </button>
          </div>
        </div>
      </div>

      <div className="border-l border-border flex flex-col min-h-0">
        <div className="px-4 py-3 border-b border-border flex items-center justify-between">
          <p className="text-xs uppercase tracking-wide text-muted-foreground">{t("createRun.inspector")}</p>
          <button
            type="button"
            onClick={handleDeleteSelection}
            disabled={isBusy || (!selectedNodeId && !selectedEdgeId)}
            className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs hover:bg-muted disabled:opacity-50"
          >
            <Trash2 className="h-3.5 w-3.5" />
            {t("createRun.delete")}
          </button>
        </div>

        <div className="p-4 overflow-auto space-y-4">
          {selectedEdge ? (
            <div className="space-y-3">
              <p className="text-sm font-medium">{t("createRun.edgeSettings")}</p>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.edgeSource")}</label>
                <select
                  value={selectedEdge.source_node_id}
                  onChange={(event) => updateEdge(selectedEdge.id, { source_node_id: event.target.value })}
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                >
                  {nodes.map((node) => (
                    <option key={node.id} value={node.id}>
                      {node.name || node.id}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.edgeTarget")}</label>
                <select
                  value={selectedEdge.target_node_id}
                  onChange={(event) => updateEdge(selectedEdge.id, { target_node_id: event.target.value })}
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                >
                  {nodes.map((node) => (
                    <option key={node.id} value={node.id}>
                      {node.name || node.id}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.edgeTransition")}</label>
                <select
                  value={selectedEdge.transition_type}
                  onChange={(event) =>
                    updateEdge(selectedEdge.id, { transition_type: event.target.value as PipelineEdgeInput["transition_type"] })
                  }
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                >
                  {TRANSITIONS.map((transition) => (
                    <option key={transition} value={transition}>
                      {transition}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.edgeLabel")}</label>
                <input
                  value={selectedEdge.label ?? ""}
                  onChange={(event) => updateEdge(selectedEdge.id, { label: event.target.value })}
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.edgePriority")}</label>
                <input
                  type="number"
                  value={selectedEdge.priority ?? 0}
                  onChange={(event) => updateEdge(selectedEdge.id, { priority: Number(event.target.value) || 0 })}
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                />
              </div>
            </div>
          ) : selectedNode ? (
            <div className="space-y-3">
              <p className="text-sm font-medium">{t("createRun.nodeSettings")}</p>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">Type</label>
                <input
                  value={selectedNode.type}
                  disabled
                  className="w-full rounded-md border border-border bg-muted px-2 py-1.5 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.nodeName")}</label>
                <input
                  value={selectedNode.name ?? ""}
                  onChange={(event) => updateNode(selectedNode.id, { name: event.target.value })}
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                />
              </div>

              {selectedNode.type === "start" && (
                <div>
                  <label className="block text-xs text-muted-foreground mb-1">{t("createRun.startDescription")}</label>
                  <textarea
                    value={String(selectedNode.config_json?.description ?? "")}
                    onChange={(event) => updateNodeConfig(selectedNode.id, { description: event.target.value })}
                    rows={3}
                    className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
                  />
                </div>
              )}

              {selectedNode.type === "agent" && (
                <>
                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">{t("createRun.agentLabel")}</label>
                    <select
                      value={String(selectedNode.config_json?.agent_name ?? "")}
                      onChange={(event) => updateNodeConfig(selectedNode.id, { agent_name: event.target.value })}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    >
                      <option value="">{t("createRun.notConfigured")}</option>
                      {agents.map((agent) => (
                        <option key={agent.id} value={agent.name}>
                          {agent.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">{t("createRun.agentInstruction")}</label>
                    <textarea
                      value={String(selectedNode.config_json?.instruction_template ?? "")}
                      onChange={(event) =>
                        updateNodeConfig(selectedNode.id, { instruction_template: event.target.value })
                      }
                      rows={4}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
                    />
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <label className="block text-xs text-muted-foreground mb-1">{t("createRun.timeout")}</label>
                      <input
                        type="number"
                        value={String(selectedNode.config_json?.timeout_seconds ?? 600)}
                        onChange={(event) =>
                          updateNodeConfig(selectedNode.id, { timeout_seconds: Number(event.target.value) || 0 })
                        }
                        className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                      />
                    </div>
                    <div>
                      <label className="block text-xs text-muted-foreground mb-1">{t("createRun.retry")}</label>
                      <input
                        type="number"
                        value={String(selectedNode.config_json?.retry_max ?? 0)}
                        onChange={(event) =>
                          updateNodeConfig(selectedNode.id, { retry_max: Number(event.target.value) || 0 })
                        }
                        className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                      />
                    </div>
                  </div>
                </>
              )}

              {selectedNode.type === "condition" && (
                <>
                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">Field</label>
                    <input
                      value={String(selectedNode.config_json?.field ?? "")}
                      onChange={(event) => updateNodeConfig(selectedNode.id, { field: event.target.value })}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    />
                  </div>

                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">Operator</label>
                    <select
                      value={String(selectedNode.config_json?.operator ?? "==")}
                      onChange={(event) => updateNodeConfig(selectedNode.id, { operator: event.target.value })}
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
                  </div>

                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">Value</label>
                    <input
                      value={String(selectedNode.config_json?.value ?? "")}
                      onChange={(event) => updateNodeConfig(selectedNode.id, { value: event.target.value })}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    />
                  </div>
                </>
              )}

              {selectedNode.type === "approval" && (
                <>
                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">{t("createRun.approvalType")}</label>
                    <input
                      value={String(selectedNode.config_json?.approval_type ?? "manual_review")}
                      onChange={(event) => updateNodeConfig(selectedNode.id, { approval_type: event.target.value })}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    />
                  </div>

                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">{t("createRun.approvalMessage")}</label>
                    <textarea
                      value={String(selectedNode.config_json?.message ?? "")}
                      onChange={(event) => updateNodeConfig(selectedNode.id, { message: event.target.value })}
                      rows={3}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
                    />
                  </div>

                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">{t("createRun.timeout")}</label>
                    <input
                      type="number"
                      value={String(selectedNode.config_json?.timeout_seconds ?? 3600)}
                      onChange={(event) =>
                        updateNodeConfig(selectedNode.id, { timeout_seconds: Number(event.target.value) || 0 })
                      }
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    />
                  </div>
                </>
              )}

              {selectedNode.type === "end" && (
                <div>
                  <label className="block text-xs text-muted-foreground mb-1">{t("createRun.endType")}</label>
                  <select
                    value={String(selectedNode.config_json?.result_type ?? "success")}
                    onChange={(event) => updateNodeConfig(selectedNode.id, { result_type: event.target.value })}
                    className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                  >
                    <option value="success">success</option>
                    <option value="failed">failed</option>
                    <option value="cancelled">cancelled</option>
                    <option value="paused_for_manual">paused_for_manual</option>
                    <option value="partial_success">partial_success</option>
                  </select>
                </div>
              )}

              <details className="rounded-md border border-border p-2">
                <summary className="text-xs text-muted-foreground cursor-pointer">{t("createRun.advanced")}</summary>
                <div className="grid grid-cols-2 gap-2 mt-2">
                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">X</label>
                    <input
                      type="number"
                      value={String(selectedNode.position_x ?? 0)}
                      onChange={(event) => updateNode(selectedNode.id, { position_x: Number(event.target.value) || 0 })}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-muted-foreground mb-1">Y</label>
                    <input
                      type="number"
                      value={String(selectedNode.position_y ?? 0)}
                      onChange={(event) => updateNode(selectedNode.id, { position_y: Number(event.target.value) || 0 })}
                      className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                    />
                  </div>
                </div>
              </details>
            </div>
          ) : (
            <div className="space-y-3">
              <p className="text-sm font-medium">{t("createRun.pipelineOverview")}</p>
              <p className="text-xs text-muted-foreground">{t("createRun.selectNode")}</p>

              <div className="rounded-md border border-border p-3 space-y-1 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Nodes</span>
                  <span>{nodes.length}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Edges</span>
                  <span>{edges.length}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-muted-foreground">Errors</span>
                  <span className={hasAnyErrors ? "text-destructive" : "text-emerald-600"}>
                    {localValidation.errors.length + serverValidationErrors.length}
                  </span>
                </div>
              </div>

              {(localValidation.errors.length > 0 || serverValidationErrors.length > 0) && (
                <div className="space-y-2">
                  <div className="inline-flex items-center gap-1 text-xs text-destructive">
                    <AlertCircle className="h-3.5 w-3.5" />
                    {t("createRun.validationErrors")}
                  </div>
                  <ul className="text-xs text-destructive space-y-1 list-disc pl-4">
                    {[...localValidation.errors, ...serverValidationErrors].map((error) => (
                      <li key={error}>{error}</li>
                    ))}
                  </ul>
                </div>
              )}

              {(localValidation.warnings.length > 0 || serverValidationWarnings.length > 0) && (
                <div className="space-y-2">
                  <div className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                    <GitBranch className="h-3.5 w-3.5" />
                    {t("createRun.validationWarnings")}
                  </div>
                  <ul className="text-xs text-muted-foreground space-y-1 list-disc pl-4">
                    {[...localValidation.warnings, ...serverValidationWarnings].map((warning) => (
                      <li key={warning}>{warning}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
