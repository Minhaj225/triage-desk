import type { TicketStatus } from "../api/types";
import { cn } from "../lib/cn";
import { STATUS_LABELS, STATUS_STYLES } from "../lib/constants";

export function StatusPill({ status, className }: { status: TicketStatus; className?: string }) {
  return (
    <span className={cn("chip", STATUS_STYLES[status], className)}>
      <span className="size-1.5 rounded-full bg-current" aria-hidden="true" />
      {STATUS_LABELS[status]}
    </span>
  );
}
