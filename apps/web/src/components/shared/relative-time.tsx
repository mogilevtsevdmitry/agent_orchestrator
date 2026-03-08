import { formatDistanceToNow } from "date-fns";

interface RelativeTimeProps {
  date: string | null | undefined;
}

export function RelativeTime({ date }: RelativeTimeProps) {
  if (!date) return <span className="text-muted-foreground">—</span>;

  const parsed = new Date(date);
  const relative = formatDistanceToNow(parsed, { addSuffix: true });

  return (
    <span title={parsed.toISOString()} className="text-muted-foreground">
      {relative}
    </span>
  );
}
