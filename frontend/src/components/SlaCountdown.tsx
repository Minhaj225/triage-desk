import type { TicketStatus } from "../api/types";
import { useNow } from "../hooks/useNow";
import { cn } from "../lib/cn";
import { formatDate, formatDuration } from "../lib/format";

type SlaCountdownProps = {
  dueAt: string | null;
  status: TicketStatus;
  breachedAt: string | null;
  now?: Date;
  className?: string;
};

export function SlaCountdown({
  dueAt,
  status,
  breachedAt,
  now: providedNow,
  className,
}: SlaCountdownProps) {
  const tick = useNow(1000);
  const now = providedNow ?? tick;

  if (!dueAt) {
    return <span className={cn("text-sm text-muted dark:text-ash", className)}>No SLA</span>;
  }

  const due = new Date(dueAt);
  const remaining = due.getTime() - now.getTime();
  const finished = status === "resolved" || status === "closed";
  const breached = Boolean(breachedAt) || remaining < 0;
  const urgent = !finished && remaining >= 0 && remaining < 60 * 60 * 1000;

  if (finished) {
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1.5 text-sm",
          breached ? "text-red-700 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400",
          className,
        )}
        title={`Due ${formatDate(dueAt)}`}
      >
        <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
        {breached ? "SLA breached" : "SLA met"}
      </span>
    );
  }

  if (breached) {
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1.5 text-sm text-red-700 dark:text-red-400",
          className,
        )}
        title={`Was due ${formatDate(dueAt)}`}
      >
        <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
        Overdue {formatDuration(remaining)}
      </span>
    );
  }

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 font-mono text-xs tabular-nums",
        urgent ? "text-amber-700 dark:text-amber-300" : "text-muted dark:text-ash",
        className,
      )}
      title={`Due ${formatDate(dueAt)}`}
    >
      <span
        className={cn("size-1.5 rounded-full", urgent ? "bg-amber-600" : "bg-current")}
        aria-hidden="true"
      />
      {formatDuration(remaining)} left
    </span>
  );
}
