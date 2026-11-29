import type { Priority } from "../api/types";
import { cn } from "../lib/cn";
import { PRIORITY_LABELS, PRIORITY_STYLES, PRIORITY_SHORT } from "../lib/constants";

export function PriorityBadge({
  priority,
  compact = false,
  className,
}: {
  priority: Priority | null;
  compact?: boolean;
  className?: string;
}) {
  if (!priority) {
    return (
      <span
        className={cn(
          "chip border-line text-muted dark:border-edge dark:text-ash",
          className,
        )}
      >
        Unranked
      </span>
    );
  }

  return (
    <span
      className={cn("chip", PRIORITY_STYLES[priority], className)}
      title={PRIORITY_LABELS[priority]}
    >
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {compact ? PRIORITY_SHORT[priority] : PRIORITY_LABELS[priority]}
    </span>
  );
}
