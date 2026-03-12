import { cn } from "@/lib/utils";
import { STATUS_COLORS } from "@/lib/constants";
import { useTranslation } from "@/lib/i18n";

interface StatusBadgeProps {
  status: string;
  size?: "sm" | "md";
}

export function StatusBadge({ status, size = "sm" }: StatusBadgeProps) {
  const { t } = useTranslation();
  const colors = STATUS_COLORS[status] ?? STATUS_COLORS["cancelled"];
  const translationKey = `statuses.${status}`;
  const translated = t(translationKey);
  const label = translated !== translationKey
    ? translated
    : status.replace(/_/g, " ");

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full font-medium capitalize",
        colors.bg,
        colors.text,
        size === "sm" ? "px-2.5 py-0.5 text-xs" : "px-3 py-1 text-sm"
      )}
    >
      <span className={cn("rounded-full flex-shrink-0", colors.dot, size === "sm" ? "h-1.5 w-1.5" : "h-2 w-2")} />
      {label}
    </span>
  );
}
