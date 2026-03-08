import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";
import { useTranslation } from "@/lib/i18n";

interface JsonViewerProps {
  data: Record<string, unknown>;
}

export function JsonViewer({ data }: JsonViewerProps) {
  const [isOpen, setIsOpen] = useState(false);
  const { t } = useTranslation();

  return (
    <div>
      <button
        onClick={() => setIsOpen((prev) => !prev)}
        className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors"
      >
        {isOpen ? <ChevronDown className="h-3 w-3" /> : <ChevronRight className="h-3 w-3" />}
        {isOpen ? t("shared.hideDetails") : t("shared.showDetails")}
      </button>
      {isOpen && (
        <div className="mt-2 bg-muted rounded-lg p-3 overflow-auto max-h-64">
          <pre className="text-xs font-mono whitespace-pre-wrap break-all">
            {JSON.stringify(data, null, 2)}
          </pre>
        </div>
      )}
    </div>
  );
}
