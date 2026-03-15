import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertCircle,
  BookmarkPlus,
  CheckCircle2,
  FileUp,
  GitBranch,
  LocateFixed,
  MousePointer2,
  Save,
  Send,
  Sparkles,
  Trash2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import * as Dialog from "@radix-ui/react-dialog";
import { toast } from "sonner";
import type {
  AgentDetailResponse,
  PipelineEdgeInput,
  PipelineNodeInput,
} from "@/lib/api-client";
import { api } from "@/lib/api-client";
import {
  useCreatePipeline,
  useCreatePipelineTemplate,
  usePipelineTemplates,
  useRunPipeline,
  useUpdatePipeline,
  useUsePipelineTemplate,
  useValidatePipeline,
} from "@/hooks/use-pipelines";
import { cn } from "@/lib/utils";

type PipelineModeNodeType = "start" | "agent" | "condition" | "approval" | "end";
type SaveState = "idle" | "saving" | "saved" | "error";
const NODE_WIDTH = 170;
const NODE_HEIGHT = 84;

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
  moved: boolean;
  snapshot: GraphSnapshot;
}

interface PanState {
  startClientX: number;
  startClientY: number;
  originX: number;
  originY: number;
}

interface ConnectDragState {
  sourceNodeId: string;
  startX: number;
  startY: number;
  currentX: number;
  currentY: number;
}

interface Viewport {
  x: number;
  y: number;
  zoom: number;
}

interface GraphSnapshot {
  nodes: PipelineNodeInput[];
  edges: PipelineEdgeInput[];
  pipelineName: string;
  pipelineDescription: string;
}

interface CanvasClipboard {
  kind: "node" | "edge";
  payload: PipelineNodeInput | PipelineEdgeInput;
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
      if (!outgoingTransitions.has("on_success")) {
        const message = "Agent node: отсутствует on_success переход.";
        errors.push(`${node.name || node.id}: ${message}`);
        addNodeError(nodeErrors, node.id, message);
      }
      if (!outgoingTransitions.has("on_failure") && !outgoingTransitions.has("fallback")) {
        const message = "Agent node: нужен on_failure или fallback переход.";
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

function getEdgePath(x1: number, y1: number, x2: number, y2: number): string {
  const dx = x2 - x1;
  const controlOffset = Math.min(Math.max(Math.abs(dx) * 0.45, 72), 220);
  const c1x = x1 + controlOffset;
  const c2x = x2 - controlOffset;
  return `M ${x1} ${y1} C ${c1x} ${y1}, ${c2x} ${y2}, ${x2} ${y2}`;
}

function getBezierMidpoint(x1: number, y1: number, x2: number, y2: number): { x: number; y: number } {
  const dx = x2 - x1;
  const controlOffset = Math.min(Math.max(Math.abs(dx) * 0.45, 72), 220);
  const c1x = x1 + controlOffset;
  const c2x = x2 - controlOffset;
  const t = 0.5;
  const omt = 1 - t;

  const x =
    omt * omt * omt * x1 +
    3 * omt * omt * t * c1x +
    3 * omt * t * t * c2x +
    t * t * t * x2;
  const y =
    omt * omt * omt * y1 +
    3 * omt * omt * t * y1 +
    3 * omt * t * t * y2 +
    t * t * t * y2;

  return { x, y };
}

function edgeDisplayLabel(edge: PipelineEdgeInput): string {
  const custom = String(edge.label ?? "").trim();
  if (custom) return custom;
  switch (edge.transition_type) {
    case "on_condition_true":
      return "TRUE";
    case "on_condition_false":
      return "FALSE";
    case "on_success":
      return "SUCCESS";
    case "on_failure":
      return "FAIL";
    case "on_approved":
      return "APPROVED";
    case "on_rejected":
      return "REJECTED";
    case "on_timeout":
      return "TIMEOUT";
    case "fallback":
      return "FALLBACK";
    default:
      return edge.transition_type;
  }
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
  const pipelineTemplatesQuery = usePipelineTemplates();
  const createTemplateMutation = useCreatePipelineTemplate();
  const useTemplateMutation = useUsePipelineTemplate();

  const [pipelineId, setPipelineId] = useState<string | null>(null);
  const [pipelineName, setPipelineName] = useState("Visual Pipeline");
  const [pipelineDescription, setPipelineDescription] = useState("");
  const [viewport, setViewport] = useState<Viewport>({ x: 140, y: 120, zoom: 1 });
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [saveError, setSaveError] = useState("");
  const [undoDepth, setUndoDepth] = useState(0);
  const [redoDepth, setRedoDepth] = useState(0);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>("start-1");
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null);
  const [connectSourceNodeId, setConnectSourceNodeId] = useState<string | null>(null);
  const [connectDrag, setConnectDrag] = useState<ConnectDragState | null>(null);
  const [isSpacePressed, setIsSpacePressed] = useState(false);
  const [draggingNodeId, setDraggingNodeId] = useState<string | null>(null);
  const [showTemplateDialog, setShowTemplateDialog] = useState(false);
  const [templateFormName, setTemplateFormName] = useState("");
  const [templateFormDescription, setTemplateFormDescription] = useState("");

  const [serverValidationErrors, setServerValidationErrors] = useState<string[]>([]);
  const [serverValidationWarnings, setServerValidationWarnings] = useState<string[]>([]);
  const [isImprovingTask, setIsImprovingTask] = useState(false);
  const [inputFiles, setInputFiles] = useState<File[]>([]);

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
  const connectDragRef = useRef<ConnectDragState | null>(null);
  const undoStackRef = useRef<GraphSnapshot[]>([]);
  const redoStackRef = useRef<GraphSnapshot[]>([]);
  const clipboardRef = useRef<CanvasClipboard | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);

  const [lastSavedSignature, setLastSavedSignature] = useState("");

  useEffect(() => {
    viewportRef.current = viewport;
  }, [viewport]);

  useEffect(() => {
    connectDragRef.current = connectDrag;
  }, [connectDrag]);

  const clientToWorld = useCallback((clientX: number, clientY: number): { x: number; y: number } => {
    const canvas = canvasRef.current;
    if (!canvas) return { x: 0, y: 0 };
    const rect = canvas.getBoundingClientRect();
    const zoom = viewportRef.current.zoom;
    return {
      x: (clientX - rect.left - viewportRef.current.x) / zoom,
      y: (clientY - rect.top - viewportRef.current.y) / zoom,
    };
  }, []);

  const captureSnapshot = useCallback((): GraphSnapshot => ({
    nodes: structuredClone(nodes),
    edges: structuredClone(edges),
    pipelineName,
    pipelineDescription,
  }), [edges, nodes, pipelineDescription, pipelineName]);

  const applySnapshot = useCallback((snapshot: GraphSnapshot) => {
    setNodes(snapshot.nodes);
    setEdges(snapshot.edges);
    setPipelineName(snapshot.pipelineName);
    setPipelineDescription(snapshot.pipelineDescription);
    setSelectedNodeId(null);
    setSelectedEdgeId(null);
    setConnectSourceNodeId(null);
    setConnectDrag(null);
  }, []);

  const pushUndoSnapshot = useCallback((snapshot: GraphSnapshot) => {
    undoStackRef.current.push(snapshot);
    if (undoStackRef.current.length > 120) {
      undoStackRef.current.shift();
    }
    setUndoDepth(undoStackRef.current.length);
    redoStackRef.current = [];
    setRedoDepth(0);
  }, []);

  const pushCurrentStateToUndo = useCallback(() => {
    pushUndoSnapshot(captureSnapshot());
  }, [captureSnapshot, pushUndoSnapshot]);

  const undo = useCallback(() => {
    const previous = undoStackRef.current.pop();
    if (!previous) return;
    redoStackRef.current.push(captureSnapshot());
    setRedoDepth(redoStackRef.current.length);
    setUndoDepth(undoStackRef.current.length);
    applySnapshot(previous);
  }, [applySnapshot, captureSnapshot]);

  const redo = useCallback(() => {
    const next = redoStackRef.current.pop();
    if (!next) return;
    undoStackRef.current.push(captureSnapshot());
    setUndoDepth(undoStackRef.current.length);
    setRedoDepth(redoStackRef.current.length);
    applySnapshot(next);
  }, [applySnapshot, captureSnapshot]);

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

    let minX = Number.POSITIVE_INFINITY;
    let minY = Number.POSITIVE_INFINITY;
    let maxX = Number.NEGATIVE_INFINITY;
    let maxY = Number.NEGATIVE_INFINITY;

    for (const node of nodes) {
      const x = node.position_x ?? 0;
      const y = node.position_y ?? 0;
      minX = Math.min(minX, x);
      minY = Math.min(minY, y);
      maxX = Math.max(maxX, x + NODE_WIDTH);
      maxY = Math.max(maxY, y + NODE_HEIGHT);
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

  const getFileRelativePath = useCallback((file: File) => {
    const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath;
    return relativePath && relativePath.trim() ? relativePath.trim() : file.name;
  }, []);

  const mergeInputFiles = useCallback((nextFiles: File[]) => {
    setInputFiles((prev) => {
      const merged = new Map<string, File>();
      for (const file of [...prev, ...nextFiles]) {
        const relativePath = getFileRelativePath(file);
        merged.set(`${relativePath}:${file.size}:${file.lastModified}`, file);
      }
      return Array.from(merged.values());
    });
  }, [getFileRelativePath]);

  const removeInputFile = useCallback((target: File) => {
    const targetKey = `${getFileRelativePath(target)}:${target.size}:${target.lastModified}`;
    setInputFiles((prev) =>
      prev.filter((file) => `${getFileRelativePath(file)}:${file.size}:${file.lastModified}` !== targetKey)
    );
  }, [getFileRelativePath]);

  const removeEdge = useCallback((edgeId: string) => {
    pushCurrentStateToUndo();
    setEdges((prev) => prev.filter((edge) => edge.id !== edgeId));
    setSelectedEdgeId((prev) => (prev === edgeId ? null : prev));
  }, [pushCurrentStateToUndo]);

  const removeNode = useCallback((nodeId: string) => {
    pushCurrentStateToUndo();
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
  }, [edges, pushCurrentStateToUndo]);

  const addNode = useCallback((type: PipelineModeNodeType) => {
    pushCurrentStateToUndo();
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
  }, [agents, pushCurrentStateToUndo]);

  const applyDevTesterTemplate = useCallback(() => {
    pushCurrentStateToUndo();
    const developerAgent =
      agents.find((agent) => /dev|developer|backend|frontend/i.test(agent.name))?.name ??
      agents[0]?.name ??
      "";
    const testerAgent =
      agents.find((agent) => /qa|test|tester|quality/i.test(agent.name))?.name ??
      agents.find((agent) => agent.name !== developerAgent)?.name ??
      developerAgent;

    const templateNodes: PipelineNodeInput[] = [
      {
        id: "tpl-start",
        type: "start",
        name: "Start",
        position_x: 60,
        position_y: 180,
        config_json: {},
      },
      {
        id: "tpl-developer",
        type: "agent",
        name: "Developer",
        position_x: 320,
        position_y: 180,
        config_json: {
          agent_name: developerAgent,
          instruction_template: "Реализуй задачу и передай результат на тестирование.",
          timeout_seconds: 900,
          retry_max: 1,
        },
      },
      {
        id: "tpl-tester",
        type: "agent",
        name: "Tester",
        position_x: 580,
        position_y: 180,
        config_json: {
          agent_name: testerAgent,
          instruction_template:
            "Проверь результат и верни СТРОГО JSON: {\"tests_passed\": true|false, \"comment\": \"...\"}.",
          timeout_seconds: 900,
          retry_max: 0,
        },
      },
      {
        id: "tpl-condition",
        type: "condition",
        name: "Tests Passed?",
        position_x: 840,
        position_y: 180,
        config_json: {
          field: "step.output.tests_passed",
          operator: "==",
          value: true,
        },
      },
      {
        id: "tpl-pr",
        type: "agent",
        name: "Create Pull Request",
        position_x: 1100,
        position_y: 120,
        config_json: {
          agent_name: developerAgent,
          instruction_template: "Подготовь описание изменений и создай Pull Request.",
          timeout_seconds: 600,
          retry_max: 0,
        },
      },
      {
        id: "tpl-end",
        type: "end",
        name: "End",
        position_x: 1360,
        position_y: 120,
        config_json: { result_type: "success" },
      },
      {
        id: "tpl-end-failed",
        type: "end",
        name: "Failed",
        position_x: 1360,
        position_y: 300,
        config_json: { result_type: "failed" },
      },
    ];

    const templateEdges: PipelineEdgeInput[] = [
      {
        id: "tpl-edge-1",
        source_node_id: "tpl-start",
        target_node_id: "tpl-developer",
        transition_type: "on_success",
        label: "start",
        priority: 0,
      },
      {
        id: "tpl-edge-2",
        source_node_id: "tpl-developer",
        target_node_id: "tpl-tester",
        transition_type: "on_success",
        label: "ready_for_test",
        priority: 0,
      },
      {
        id: "tpl-edge-2f",
        source_node_id: "tpl-developer",
        target_node_id: "tpl-end-failed",
        transition_type: "on_failure",
        label: "developer_failed",
        priority: 1,
      },
      {
        id: "tpl-edge-3",
        source_node_id: "tpl-tester",
        target_node_id: "tpl-condition",
        transition_type: "on_success",
        label: "qa_result",
        priority: 0,
      },
      {
        id: "tpl-edge-3f",
        source_node_id: "tpl-tester",
        target_node_id: "tpl-end-failed",
        transition_type: "on_failure",
        label: "tester_failed",
        priority: 1,
      },
      {
        id: "tpl-edge-4",
        source_node_id: "tpl-condition",
        target_node_id: "tpl-pr",
        transition_type: "on_condition_true",
        condition_expression: "step.output.tests_passed == true",
        label: "tests_passed",
        priority: 0,
      },
      {
        id: "tpl-edge-5",
        source_node_id: "tpl-condition",
        target_node_id: "tpl-developer",
        transition_type: "on_condition_false",
        condition_expression: "step.output.tests_passed == false",
        label: "tests_failed",
        priority: 1,
      },
      {
        id: "tpl-edge-6",
        source_node_id: "tpl-pr",
        target_node_id: "tpl-end",
        transition_type: "on_success",
        label: "pr_created",
        priority: 0,
      },
      {
        id: "tpl-edge-6f",
        source_node_id: "tpl-pr",
        target_node_id: "tpl-end-failed",
        transition_type: "on_failure",
        label: "pr_failed",
        priority: 1,
      },
    ];

    setNodes(templateNodes);
    setEdges(templateEdges);
    setSelectedNodeId("tpl-condition");
    setSelectedEdgeId(null);
    setConnectSourceNodeId(null);
    setConnectDrag(null);
    setServerValidationErrors([]);
    setServerValidationWarnings([]);
    nodeCounter.current = 20;
    edgeCounter.current = 20;
    setViewport({ x: 90, y: 120, zoom: 0.72 });
  }, [agents, pushCurrentStateToUndo]);

  const connectNodes = useCallback((sourceId: string, targetId: string) => {
    if (sourceId === targetId) return;
    const sourceNode = nodes.find((node) => node.id === sourceId);
    if (!sourceNode) return;
    pushCurrentStateToUndo();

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
  }, [edges, nodes, pushCurrentStateToUndo]);

  const updateNode = useCallback((nodeId: string, patch: Partial<PipelineNodeInput>) => {
    pushCurrentStateToUndo();
    setNodes((prev) => prev.map((node) => (node.id === nodeId ? { ...node, ...patch } : node)));
  }, [pushCurrentStateToUndo]);

  const updateNodeConfig = useCallback((nodeId: string, patch: Record<string, unknown>) => {
    pushCurrentStateToUndo();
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
  }, [pushCurrentStateToUndo]);

  const updateEdge = useCallback((edgeId: string, patch: Partial<PipelineEdgeInput>) => {
    pushCurrentStateToUndo();
    setEdges((prev) => prev.map((edge) => (edge.id === edgeId ? { ...edge, ...patch } : edge)));
  }, [pushCurrentStateToUndo]);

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

  const saveAsTemplate = useCallback(async () => {
    if (!templateFormName.trim()) {
      toast.error(t("createRun.templateName"));
      return;
    }

    try {
      await createTemplateMutation.mutateAsync({
        name: templateFormName.trim(),
        description: templateFormDescription.trim(),
        nodes,
        edges,
      });
      toast.success(t("createRun.templateSaved"));
      setShowTemplateDialog(false);
      setTemplateFormName("");
      setTemplateFormDescription("");
    } catch {
      toast.error(t("createRun.templateSaveFailed"));
    }
  }, [createTemplateMutation, edges, nodes, t, templateFormName, templateFormDescription]);

  const loadTemplate = useCallback(async (templateId: string) => {
    if (nodes.length > 0) {
      const ok = window.confirm(t("createRun.loadTemplateConfirm"));
      if (!ok) return;
    }
    try {
      const pipeline = await useTemplateMutation.mutateAsync(templateId);
      pushCurrentStateToUndo();
      setNodes(pipeline.nodes);
      setEdges(pipeline.edges);
      setPipelineId(pipeline.id);
      setPipelineName(pipeline.name);
      setPipelineDescription(pipeline.description);
      setSelectedNodeId(null);
      setSelectedEdgeId(null);
      setConnectSourceNodeId(null);
      setConnectDrag(null);
      setServerValidationErrors([]);
      setServerValidationWarnings([]);
      nodeCounter.current = 20;
      edgeCounter.current = 20;
      toast.success(t("createRun.templateLoaded"));
    } catch {
      toast.error(t("createRun.templateLoadFailed"));
    }
  }, [nodes.length, t, useTemplateMutation, pushCurrentStateToUndo]);

  const openTemplateDialog = useCallback(() => {
    setTemplateFormName(pipelineName ? `${pipelineName} (${t("createRun.saveAsTemplate").toLowerCase()})` : "");
    setTemplateFormDescription(pipelineDescription);
    setShowTemplateDialog(true);
  }, [pipelineName, pipelineDescription, t]);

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
    if (!userTask.trim() && inputFiles.length === 0) {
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
        data: {
          user_task: userTask.trim(),
          input_files:
            inputFiles.length > 0
              ? await Promise.all(
                  inputFiles.map(async (file) => ({
                    name: file.name,
                    relative_path:
                      (file as File & { webkitRelativePath?: string }).webkitRelativePath?.trim() || undefined,
                    content: await file.text(),
                    mime_type: file.type || "text/plain",
                  }))
                )
              : undefined,
        },
      });
      onRunCreated(run.id);
    } catch {
      toast.error(t("createRun.pipelineRunFailed"));
    }
  }, [
    inputFiles,
    inputFiles.length,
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

  const copySelection = useCallback(async () => {
    if (selectedNode) {
      const payload = structuredClone(selectedNode);
      clipboardRef.current = { kind: "node", payload };
      try {
        await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
      } catch {
        // ignore clipboard write errors
      }
      return;
    }

    if (selectedEdge) {
      const payload = structuredClone(selectedEdge);
      clipboardRef.current = { kind: "edge", payload };
      try {
        await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
      } catch {
        // ignore clipboard write errors
      }
    }
  }, [selectedEdge, selectedNode]);

  const pasteSelection = useCallback(async () => {
    let clip = clipboardRef.current;

    if (!clip) {
      try {
        const text = await navigator.clipboard.readText();
        const parsed = JSON.parse(text) as Record<string, unknown>;
        if (parsed && typeof parsed === "object") {
          if (typeof parsed.source_node_id === "string" && typeof parsed.target_node_id === "string") {
            clip = { kind: "edge", payload: parsed as unknown as PipelineEdgeInput };
          } else if (typeof parsed.type === "string" && typeof parsed.id === "string") {
            clip = { kind: "node", payload: parsed as unknown as PipelineNodeInput };
          }
        }
      } catch {
        // ignore parse and clipboard read errors
      }
    }

    if (!clip) return;

    pushCurrentStateToUndo();

    if (clip.kind === "node") {
      const source = clip.payload as PipelineNodeInput;
      const index = nodeCounter.current;
      nodeCounter.current += 1;
      const nextId = `${source.type}-${index}`;
      const duplicated: PipelineNodeInput = {
        ...structuredClone(source),
        id: nextId,
        name: source.name ? `${source.name} copy` : nextId,
        position_x: (source.position_x ?? 0) + 40,
        position_y: (source.position_y ?? 0) + 30,
      };
      setNodes((prev) => [...prev, duplicated]);
      setSelectedNodeId(nextId);
      setSelectedEdgeId(null);
      return;
    }

    const edgeSource = clip.payload as PipelineEdgeInput;
    const hasSource = nodes.some((node) => node.id === edgeSource.source_node_id);
    const hasTarget = nodes.some((node) => node.id === edgeSource.target_node_id);
    if (!hasSource || !hasTarget) return;

    const nextId = `edge-${edgeCounter.current}`;
    edgeCounter.current += 1;
    const duplicated: PipelineEdgeInput = {
      ...structuredClone(edgeSource),
      id: nextId,
    };
    setEdges((prev) => [...prev, duplicated]);
    setSelectedEdgeId(nextId);
    setSelectedNodeId(null);
  }, [nodes, pushCurrentStateToUndo]);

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
        if (!drag.moved && (Math.abs(dx) > 0.5 || Math.abs(dy) > 0.5)) {
          drag.moved = true;
        }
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
        return;
      }

      const connect = connectDragRef.current;
      if (connect) {
        const world = clientToWorld(event.clientX, event.clientY);
        setConnectDrag((prev) =>
          prev
            ? {
                ...prev,
                currentX: world.x,
                currentY: world.y,
              }
            : prev
        );
      }
    };

    const onMouseUp = () => {
      if (dragRef.current?.moved) {
        pushUndoSnapshot(dragRef.current.snapshot);
      }
      if (connectDragRef.current) {
        setConnectSourceNodeId(null);
      }
      dragRef.current = null;
      panRef.current = null;
      connectDragRef.current = null;
      setConnectDrag(null);
      setDraggingNodeId(null);
    };

    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [clientToWorld, pushUndoSnapshot]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const isInput =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        target?.isContentEditable;
      if (isInput) return;

      const modifierPressed = event.ctrlKey || event.metaKey;
      if (modifierPressed && event.key.toLowerCase() === "z" && !event.shiftKey) {
        event.preventDefault();
        undo();
        return;
      }
      if (modifierPressed && (event.key.toLowerCase() === "y" || (event.key.toLowerCase() === "z" && event.shiftKey))) {
        event.preventDefault();
        redo();
        return;
      }
      if (modifierPressed && event.key.toLowerCase() === "c") {
        event.preventDefault();
        void copySelection();
        return;
      }
      if (modifierPressed && event.key.toLowerCase() === "v") {
        event.preventDefault();
        void pasteSelection();
        return;
      }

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
  }, [copySelection, handleDeleteSelection, pasteSelection, redo, selectedEdgeId, selectedNodeId, undo]);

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
    if (event.button !== 0 && event.button !== 1 && !isSpacePressed) return;
    event.preventDefault();
    clearSelection();
    setConnectSourceNodeId(null);
    connectDragRef.current = null;
    setConnectDrag(null);
    panRef.current = {
      startClientX: event.clientX,
      startClientY: event.clientY,
      originX: viewportRef.current.x,
      originY: viewportRef.current.y,
    };
  }

  function handleNodeMouseDown(event: React.MouseEvent<HTMLDivElement>, node: PipelineNodeInput) {
    event.stopPropagation();
    if (event.button !== 0 || isSpacePressed) {
      return;
    }

    dragRef.current = {
      nodeId: node.id,
      startClientX: event.clientX,
      startClientY: event.clientY,
      originX: node.position_x ?? 0,
      originY: node.position_y ?? 0,
      moved: false,
      snapshot: captureSnapshot(),
    };
    setDraggingNodeId(node.id);
    setSelectedNodeId(node.id);
    setSelectedEdgeId(null);
  }

  function handleOutputHandleMouseDown(event: React.MouseEvent<HTMLDivElement>, node: PipelineNodeInput) {
    if (isBusy) return;
    if (event.button !== 0) return;
    if (isSpacePressed) return;
    event.stopPropagation();
    event.preventDefault();

    const startX = (node.position_x ?? 0) + NODE_WIDTH;
    const startY = (node.position_y ?? 0) + NODE_HEIGHT / 2;
    const world = clientToWorld(event.clientX, event.clientY);

    setConnectDrag({
      sourceNodeId: node.id,
      startX,
      startY,
      currentX: world.x,
      currentY: world.y,
    });
    setConnectSourceNodeId(node.id);
    setSelectedNodeId(node.id);
    setSelectedEdgeId(null);
  }

  function handleInputHandleMouseUp(event: React.MouseEvent<HTMLDivElement>, nodeId: string) {
    event.stopPropagation();
    event.preventDefault();
    const activeConnect = connectDragRef.current;
    if (!activeConnect) return;
    if (activeConnect.sourceNodeId === nodeId) {
      setConnectDrag(null);
      return;
    }
    connectNodes(activeConnect.sourceNodeId, nodeId);
    setConnectDrag(null);
    setConnectSourceNodeId(null);
  }

  const hasAnyErrors = localValidation.errors.length > 0 || serverValidationErrors.length > 0;

  const handleImproveTask = useCallback(async () => {
    if (!userTask.trim()) {
      toast.error(t("createRun.taskRequired"));
      return;
    }
    setIsImprovingTask(true);
    try {
      const response = await api.improveRunTask({
        task: userTask,
        input_file_names: inputFiles.map((file) => {
          const relativePath = (file as File & { webkitRelativePath?: string }).webkitRelativePath?.trim();
          return relativePath || file.name;
        }),
      });
      onUserTaskChange(response.improved_task);
      toast.success(t("createRun.taskImproved"));
    } catch {
      toast.error(t("createRun.taskImproveFailed"));
    } finally {
      setIsImprovingTask(false);
    }
  }, [inputFiles, onUserTaskChange, t, userTask]);

  return (
    <div className="h-full min-h-0 grid grid-cols-[280px_minmax(0,1fr)_320px] bg-background">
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

          <button
            type="button"
            onClick={applyDevTesterTemplate}
            disabled={isBusy}
            className="w-full rounded-md border border-primary/40 bg-primary/5 px-3 py-2 text-left text-sm hover:bg-primary/10 disabled:opacity-50"
          >
            {t("createRun.templateDevQaPr")}
          </button>

          {/* My Templates section */}
          <div className="pt-3 mt-1 border-t border-border">
            <p className="text-xs uppercase tracking-wide text-muted-foreground mb-2">{t("createRun.myTemplates")}</p>
            {pipelineTemplatesQuery.isLoading ? (
              <p className="text-xs text-muted-foreground animate-pulse">...</p>
            ) : (pipelineTemplatesQuery.data ?? []).length === 0 ? (
              <p className="text-xs text-muted-foreground">{t("createRun.noTemplates")}</p>
            ) : (
              <div className="space-y-1.5">
                {(pipelineTemplatesQuery.data ?? []).map((tpl) => (
                  <button
                    key={tpl.id}
                    type="button"
                    onClick={() => void loadTemplate(tpl.id)}
                    disabled={isBusy}
                    className="w-full rounded-md border border-primary/40 bg-primary/5 px-3 py-2 text-left text-sm hover:bg-primary/10 disabled:opacity-50 truncate"
                    title={tpl.description || tpl.name}
                  >
                    {tpl.name}
                  </button>
                ))}
              </div>
            )}
          </div>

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

            <div className="flex items-center justify-between gap-2">
              <label className="block text-xs text-muted-foreground">{t("createRun.taskLabel")}</label>
              <button
                type="button"
                onClick={handleImproveTask}
                disabled={isImprovingTask}
                className="inline-flex items-center gap-1.5 rounded-md border border-border px-2 py-1 text-[11px] text-muted-foreground transition-colors hover:bg-muted hover:text-foreground disabled:pointer-events-none disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                <span>{isImprovingTask ? t("createRun.improvingTask") : t("createRun.improveTask")}</span>
              </button>
            </div>
            <textarea
              value={userTask}
              onChange={(event) => onUserTaskChange(event.target.value)}
              rows={4}
              placeholder={t("createRun.taskPlaceholder")}
              className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm resize-none"
            />

            <div className="space-y-2.5">
              <div className="space-y-1">
                <div>
                  <p className="text-xs font-medium text-foreground">{t("createRun.inputFilesLabel")}</p>
                  <p className="text-[11px] leading-snug text-muted-foreground">{t("createRun.inputFilesHelp")}</p>
                </div>
              </div>

              <input
                ref={fileInputRef}
                type="file"
                multiple
                className="hidden"
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  if (files.length > 0) {
                    mergeInputFiles(files);
                    event.target.value = "";
                  }
                }}
              />
              <input
                ref={folderInputRef}
                type="file"
                multiple
                className="hidden"
                {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
                onChange={(event) => {
                  const files = Array.from(event.target.files ?? []);
                  if (files.length > 0) {
                    mergeInputFiles(files);
                    event.target.value = "";
                  }
                }}
              />

              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
                >
                  <FileUp className="h-3.5 w-3.5" />
                  <span>Файлы</span>
                </button>
                <button
                  type="button"
                  onClick={() => folderInputRef.current?.click()}
                  className="inline-flex items-center justify-center gap-1.5 rounded-md border border-border px-2 py-1.5 text-xs hover:bg-muted"
                >
                  <FileUp className="h-3.5 w-3.5" />
                  <span>Папка</span>
                </button>
              </div>

              {inputFiles.length > 0 ? (
                <div className="max-h-40 space-y-1 overflow-auto rounded-md border border-border bg-background p-2">
                  {inputFiles.map((file) => {
                    const relativePath = getFileRelativePath(file);
                    const key = `${relativePath}:${file.size}:${file.lastModified}`;
                    return (
                      <div key={key} className="flex items-center justify-between gap-2 text-xs">
                        <span className="truncate text-muted-foreground" title={relativePath}>
                          {relativePath}
                        </span>
                        <button
                          type="button"
                          onClick={() => removeInputFile(file)}
                          className="rounded px-1 py-0.5 text-muted-foreground hover:bg-muted hover:text-foreground"
                          title="Удалить файл"
                        >
                          ×
                        </button>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="rounded-md border border-dashed border-border px-2 py-2 text-[11px] leading-snug text-muted-foreground">
                  Файлы и папки для pipeline пока не выбраны.
                </div>
              )}
            </div>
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
          <div className="inline-flex items-center rounded-md border border-border px-2.5 py-1.5 gap-1.5 text-xs text-muted-foreground">
            <MousePointer2 className="h-3.5 w-3.5" />
            <span>Клик по узлу/линии — настройка, drag по пустому месту — панорама</span>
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
            <span className="text-[11px] text-muted-foreground ml-2">
              ↶ {undoDepth} · ↷ {redoDepth}
            </span>
          </div>
        </div>

        <div
          ref={canvasRef}
          className={cn(
            "relative flex-1 min-h-0 overflow-hidden bg-[radial-gradient(circle_at_1px_1px,hsl(var(--border))_1px,transparent_0)] bg-[size:20px_20px]",
            "select-none",
            "cursor-grab"
          )}
          onWheel={handleCanvasWheel}
          onMouseDown={handleCanvasMouseDown}
        >
          <svg className="absolute inset-0 h-full w-full">
            <defs>
              <marker
                id="pipeline-arrow"
                markerWidth="12"
                markerHeight="12"
                refX="10"
                refY="6"
                orient="auto-start-reverse"
              >
                <path d="M1,1 L11,6 L1,11 L3.5,6 Z" fill="hsl(var(--muted-foreground))" />
              </marker>
              <marker
                id="pipeline-arrow-selected"
                markerWidth="12"
                markerHeight="12"
                refX="10"
                refY="6"
                orient="auto-start-reverse"
              >
                <path d="M1,1 L11,6 L1,11 L3.5,6 Z" fill="hsl(var(--primary))" />
              </marker>
            </defs>
            <g transform={`translate(${viewport.x} ${viewport.y}) scale(${viewport.zoom})`}>
              {edges.map((edge) => {
                const source = nodes.find((node) => node.id === edge.source_node_id);
                const target = nodes.find((node) => node.id === edge.target_node_id);
                if (!source || !target) return null;

                const x1 = (source.position_x ?? 0) + NODE_WIDTH;
                const y1 = (source.position_y ?? 0) + NODE_HEIGHT / 2;
                const x2 = target.position_x ?? 0;
                const y2 = (target.position_y ?? 0) + NODE_HEIGHT / 2;
                const path = getEdgePath(x1, y1, x2, y2);
                const { x: cx, y: cy } = getBezierMidpoint(x1, y1, x2, y2);
                const selected = selectedEdgeId === edge.id;
                const edgeLabel = edgeDisplayLabel(edge);
                const labelWidth = Math.max(edgeLabel.length * 6.2 + 14, 62);

                return (
                  <g key={edge.id}>
                    <path
                      d={path}
                      fill="none"
                      stroke={selected ? "hsl(var(--primary))" : "hsl(var(--muted-foreground))"}
                      strokeWidth={selected ? 2.4 : 1.7}
                      opacity={selected ? 1 : 0.78}
                      markerEnd={selected ? "url(#pipeline-arrow-selected)" : "url(#pipeline-arrow)"}
                    />
                    <path
                      d={path}
                      fill="none"
                      stroke="transparent"
                      strokeWidth={16}
                      cursor="pointer"
                      onMouseDown={(event) => {
                        event.stopPropagation();
                        setSelectedEdgeId(edge.id);
                        setSelectedNodeId(null);
                        setConnectSourceNodeId(null);
                      }}
                      onClick={(event) => {
                        event.stopPropagation();
                        setSelectedEdgeId(edge.id);
                        setSelectedNodeId(null);
                        setConnectSourceNodeId(null);
                      }}
                    />
                    <g
                      transform={`translate(${cx} ${cy - 11})`}
                      className="cursor-pointer"
                      onMouseDown={(event) => {
                        event.stopPropagation();
                        setSelectedEdgeId(edge.id);
                        setSelectedNodeId(null);
                      }}
                      onClick={(event) => {
                        event.stopPropagation();
                        setSelectedEdgeId(edge.id);
                        setSelectedNodeId(null);
                      }}
                    >
                      <rect
                        x={-labelWidth / 2}
                        y={-9}
                        rx={6}
                        ry={6}
                        width={labelWidth}
                        height={18}
                        fill={selected ? "hsl(var(--primary) / 0.13)" : "hsl(var(--background))"}
                        stroke={selected ? "hsl(var(--primary) / 0.5)" : "hsl(var(--border))"}
                      />
                      <text
                        x={0}
                        y={3.5}
                        textAnchor="middle"
                        fontSize="10.5"
                        fill={selected ? "hsl(var(--primary))" : "hsl(var(--muted-foreground))"}
                      >
                        {edgeLabel}
                      </text>
                    </g>
                  </g>
                );
              })}

              {connectDrag && (
                <path
                  d={getEdgePath(connectDrag.startX, connectDrag.startY, connectDrag.currentX, connectDrag.currentY)}
                  fill="none"
                  stroke="hsl(var(--primary))"
                  strokeWidth={1.9}
                  strokeDasharray="5 4"
                  markerEnd="url(#pipeline-arrow-selected)"
                  opacity={0.9}
                />
              )}
            </g>
          </svg>

          <div
            className="absolute inset-0 pointer-events-none"
            style={{
              transform: `translate(${viewport.x}px, ${viewport.y}px) scale(${viewport.zoom})`,
              transformOrigin: "0 0",
            }}
          >
            {nodes.map((node) => {
              const isSelected = selectedNodeId === node.id;
              const isConnectingFrom =
                connectSourceNodeId === node.id || connectDrag?.sourceNodeId === node.id;
              const nodeErrors = localValidation.nodeErrors[node.id] ?? [];
              const hasNodeErrors = nodeErrors.length > 0;

              return (
                <div
                  key={node.id}
                  onMouseDown={(event) => handleNodeMouseDown(event, node)}
                  className={cn(
                    "absolute pointer-events-auto w-[170px] rounded-md border bg-card p-2 text-left shadow-sm transition",
                    "hover:shadow",
                    isSelected ? "border-primary ring-2 ring-primary/20" : "border-border",
                    isConnectingFrom && "border-emerald-500 ring-2 ring-emerald-500/20",
                    hasNodeErrors && "border-destructive/70",
                    draggingNodeId === node.id && "cursor-grabbing"
                  )}
                  style={{ left: node.position_x ?? 0, top: node.position_y ?? 0 }}
                >
                  <div
                    className={cn(
                      "absolute -left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 rounded-full border bg-background",
                      "border-border",
                      connectDrag && connectDrag.sourceNodeId !== node.id && "border-primary/60"
                    )}
                    onMouseUp={(event) => handleInputHandleMouseUp(event, node.id)}
                  />
                  <div
                    className={cn(
                      "absolute -right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 rounded-full border bg-background",
                      "border-border hover:border-primary hover:bg-primary/10",
                      connectDrag?.sourceNodeId === node.id && "border-primary bg-primary/15"
                    )}
                    onMouseDown={(event) => handleOutputHandleMouseDown(event, node)}
                  />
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
                </div>
              );
            })}
          </div>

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
              onClick={openTemplateDialog}
              disabled={isBusy || nodes.length === 0}
              className="inline-flex items-center gap-1.5 rounded-md border border-border px-2.5 py-1.5 text-xs hover:bg-muted disabled:opacity-50"
            >
              <BookmarkPlus className="h-3.5 w-3.5" />
              {t("createRun.saveAsTemplate")}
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
                <label className="block text-xs text-muted-foreground mb-1">{t("createRun.edgeCondition")}</label>
                <input
                  value={selectedEdge.condition_expression ?? ""}
                  onChange={(event) =>
                    updateEdge(selectedEdge.id, {
                      condition_expression: event.target.value || null,
                    })
                  }
                  placeholder='step.output.tests_passed == true'
                  className="w-full rounded-md border border-border bg-background px-2 py-1.5 text-sm"
                />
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
                    <p className="mt-1 text-xs text-muted-foreground">{t("createRun.agentInstructionHelp")}</p>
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

      {/* Save as Template Dialog */}
      <Dialog.Root open={showTemplateDialog} onOpenChange={setShowTemplateDialog}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-full max-w-md rounded-xl border bg-card p-6 shadow-lg">
            <Dialog.Title className="text-lg font-semibold">{t("createRun.saveAsTemplateTitle")}</Dialog.Title>
            <div className="mt-4 space-y-3">
              <div>
                <label className="block text-xs font-medium text-muted-foreground mb-1">{t("createRun.templateName")}</label>
                <input
                  value={templateFormName}
                  onChange={(e) => setTemplateFormName(e.target.value)}
                  placeholder={t("createRun.templateNamePlaceholder")}
                  className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm"
                  autoFocus
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-muted-foreground mb-1">{t("createRun.templateDescription")}</label>
                <textarea
                  value={templateFormDescription}
                  onChange={(e) => setTemplateFormDescription(e.target.value)}
                  rows={3}
                  className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm resize-none"
                />
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-3">
              <Dialog.Close asChild>
                <button className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted">
                  {t("shared.cancel")}
                </button>
              </Dialog.Close>
              <button
                onClick={() => void saveAsTemplate()}
                disabled={createTemplateMutation.isPending || !templateFormName.trim()}
                className="rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium hover:bg-primary/90 disabled:opacity-50"
              >
                {createTemplateMutation.isPending ? t("createRun.templateSaving") : t("createRun.saveAsTemplate")}
              </button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
