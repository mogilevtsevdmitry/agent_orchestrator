export const STATUS_COLORS: Record<string, { bg: string; text: string; dot: string }> = {
  created:   { bg: "bg-zinc-100 dark:bg-zinc-800", text: "text-zinc-600 dark:text-zinc-400", dot: "bg-zinc-400" },
  planning:  { bg: "bg-amber-50 dark:bg-amber-950", text: "text-amber-700 dark:text-amber-400", dot: "bg-amber-500" },
  ready:     { bg: "bg-blue-50 dark:bg-blue-950", text: "text-blue-700 dark:text-blue-400", dot: "bg-blue-500" },
  running:   { bg: "bg-amber-50 dark:bg-amber-950", text: "text-amber-700 dark:text-amber-400", dot: "bg-amber-500 animate-pulse" },
  needs_clarification: { bg: "bg-orange-50 dark:bg-orange-950", text: "text-orange-700 dark:text-orange-300", dot: "bg-orange-500" },
  completed: { bg: "bg-emerald-50 dark:bg-emerald-950", text: "text-emerald-700 dark:text-emerald-400", dot: "bg-emerald-500" },
  failed:    { bg: "bg-red-50 dark:bg-red-950", text: "text-red-700 dark:text-red-400", dot: "bg-red-500" },
  paused:    { bg: "bg-purple-50 dark:bg-purple-950", text: "text-purple-700 dark:text-purple-400", dot: "bg-purple-500" },
  cancelled: { bg: "bg-zinc-100 dark:bg-zinc-800", text: "text-zinc-600 dark:text-zinc-400", dot: "bg-zinc-400" },
  pending:   { bg: "bg-zinc-100 dark:bg-zinc-800", text: "text-zinc-600 dark:text-zinc-400", dot: "bg-zinc-400" },
  approved:  { bg: "bg-emerald-50 dark:bg-emerald-950", text: "text-emerald-700 dark:text-emerald-400", dot: "bg-emerald-500" },
  rejected:  { bg: "bg-red-50 dark:bg-red-950", text: "text-red-700 dark:text-red-400", dot: "bg-red-500" },
  expired:   { bg: "bg-zinc-100 dark:bg-zinc-800", text: "text-zinc-600 dark:text-zinc-400", dot: "bg-zinc-400" },
};

export const RUN_ACTIONS: Record<string, string[]> = {
  created: ["cancel"], planning: [], ready: ["cancel"],
  running: ["pause", "cancel"], paused: ["resume", "cancel"], needs_clarification: ["resume", "cancel"],
  completed: [], failed: ["retry_step"], cancelled: [],
};

export const POLLING = {
  HEALTH: 30_000, ACTIVE_RUNS: 5_000, APPROVALS: 10_000, RUN_DETAIL: 3_000,
} as const;

export const RUN_STATUSES = [
  "created",
  "planning",
  "ready",
  "running",
  "needs_clarification",
  "completed",
  "failed",
  "paused",
  "cancelled",
] as const;
