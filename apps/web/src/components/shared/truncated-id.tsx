import { Copy } from "lucide-react";
import { toast } from "sonner";
import { truncateId } from "@/lib/utils";

interface TruncatedIdProps {
  id: string;
}

export function TruncatedId({ id }: TruncatedIdProps) {
  function handleCopy(e: React.MouseEvent) {
    e.stopPropagation();
    navigator.clipboard.writeText(id).then(() => {
      toast("ID copied");
    });
  }

  return (
    <button
      onClick={handleCopy}
      className="inline-flex items-center gap-1 font-mono text-xs text-muted-foreground hover:text-foreground transition-colors group"
      title={id}
    >
      <span>{truncateId(id, 8)}</span>
      <Copy className="h-3 w-3 opacity-0 group-hover:opacity-100 transition-opacity" />
    </button>
  );
}
