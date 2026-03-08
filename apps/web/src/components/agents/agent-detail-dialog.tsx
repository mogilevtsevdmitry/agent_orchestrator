import * as Dialog from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import type { AgentResponse } from "@/lib/api-client";
import { useTranslation } from "@/lib/i18n";

interface AgentDetailDialogProps {
  agent: AgentResponse | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function AgentDetailDialog({ agent, open, onOpenChange }: AgentDetailDialogProps) {
  const { t } = useTranslation();
  if (!agent) return null;

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/50 z-50 data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2 w-full max-w-lg rounded-xl border bg-card shadow-lg data-[state=open]:animate-in data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:fade-in-0 data-[state=closed]:zoom-out-95 data-[state=open]:zoom-in-95 max-h-[90vh] overflow-y-auto">
          <div className="flex items-start justify-between p-6 border-b border-border">
            <div>
              <Dialog.Title className="text-lg font-semibold">{agent.name}</Dialog.Title>
              <span className="mt-1 inline-block rounded-full bg-muted px-2 py-0.5 text-xs text-muted-foreground">
                v{agent.version}
              </span>
            </div>
            <Dialog.Close asChild>
              <button className="rounded-lg p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted transition-colors">
                <X className="h-4 w-4" />
              </button>
            </Dialog.Close>
          </div>

          <div className="p-6 space-y-6">
            <div>
              <h3 className="text-sm font-medium mb-2">{t("agents.descriptionLabel")}</h3>
              <p className="text-sm text-muted-foreground">{agent.description}</p>
            </div>

            {agent.capabilities.length > 0 && (
              <div>
                <h3 className="text-sm font-medium mb-2">{t("agents.capabilities")}</h3>
                <div className="flex flex-wrap gap-1.5">
                  {agent.capabilities.map((cap) => (
                    <span
                      key={cap}
                      className="rounded-full bg-primary/10 text-primary px-2.5 py-0.5 text-xs font-medium"
                    >
                      {cap}
                    </span>
                  ))}
                </div>
              </div>
            )}

            <div>
              <h3 className="text-sm font-medium mb-3">{t("agents.modelConfiguration")}</h3>
              <dl className="grid grid-cols-2 gap-3">
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agents.model")}</dt>
                  <dd className="text-sm font-mono font-medium">{agent.model_name}</dd>
                </div>
                <div className="rounded-lg bg-muted p-3">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agents.temperature")}</dt>
                  <dd className="text-sm font-mono font-medium">{agent.temperature}</dd>
                </div>
                <div className="rounded-lg bg-muted p-3 col-span-2">
                  <dt className="text-xs text-muted-foreground mb-1">{t("agents.maxTokens")}</dt>
                  <dd className="text-sm font-mono font-medium">{agent.max_tokens.toLocaleString()}</dd>
                </div>
              </dl>
            </div>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
