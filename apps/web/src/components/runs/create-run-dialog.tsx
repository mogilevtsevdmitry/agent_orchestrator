import { useState } from "react";
import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { useAgents } from "@/hooks/use-agents";
import { useCreateRun } from "@/hooks/use-runs";
import { cn } from "@/lib/utils";

interface CreateRunDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function CreateRunDialog({ open, onOpenChange }: CreateRunDialogProps) {
  const navigate = useNavigate();
  const agentsQuery = useAgents();
  const createRunMutation = useCreateRun();

  const [task, setTask] = useState("");
  const [selectedAgent, setSelectedAgent] = useState("");

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!task.trim()) return;

    createRunMutation.mutate(
      {
        user_task: task.trim(),
        agent: selectedAgent || undefined,
      },
      {
        onSuccess: (run) => {
          toast.success("Run created successfully");
          onOpenChange(false);
          setTask("");
          setSelectedAgent("");
          navigate(`/runs/${run.id}`);
        },
        onError: () => {
          toast.error("Failed to create run");
        },
      }
    );
  }

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-full max-w-lg rounded-xl border bg-card p-6 shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95">
          <div className="flex items-center justify-between mb-5">
            <Dialog.Title className="text-lg font-semibold">Create New Run</Dialog.Title>
            <Dialog.Close asChild>
              <button className="rounded-lg p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {/* Task */}
            <div>
              <label htmlFor="task" className="block text-sm font-medium mb-1.5">
                Task <span className="text-destructive">*</span>
              </label>
              <textarea
                id="task"
                value={task}
                onChange={(e) => setTask(e.target.value)}
                placeholder="Describe the task you want the agent to perform..."
                required
                rows={4}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent resize-none"
              />
            </div>

            {/* Agent selection */}
            <div>
              <label htmlFor="agent" className="block text-sm font-medium mb-1.5">
                Agent
              </label>
              <select
                id="agent"
                value={selectedAgent}
                onChange={(e) => setSelectedAgent(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary focus:border-transparent"
              >
                <option value="">Auto-select</option>
                {agentsQuery.data?.map((agent) => (
                  <option key={agent.name} value={agent.name}>
                    {agent.name} (v{agent.version})
                  </option>
                ))}
              </select>
              <p className="mt-1 text-xs text-muted-foreground">
                Leave empty to let the system choose the best agent for the task.
              </p>
            </div>

            {/* Actions */}
            <div className="flex justify-end gap-3 pt-2">
              <Dialog.Close asChild>
                <button
                  type="button"
                  className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted transition-colors"
                >
                  Cancel
                </button>
              </Dialog.Close>
              <button
                type="submit"
                disabled={createRunMutation.isPending || !task.trim()}
                className={cn(
                  "rounded-lg bg-primary text-primary-foreground px-4 py-2 text-sm font-medium transition-colors",
                  "hover:bg-primary/90 disabled:opacity-50 disabled:cursor-not-allowed"
                )}
              >
                {createRunMutation.isPending ? "Creating..." : "Create Run"}
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
