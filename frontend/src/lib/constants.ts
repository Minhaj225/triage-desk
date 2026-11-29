import type { Priority, TicketStatus } from "../api/types";

export const CATEGORIES = [
  "billing",
  "account_access",
  "bug_report",
  "feature_request",
  "how_to",
  "outage",
  "refund",
  "other",
] as const;

export type Category = (typeof CATEGORIES)[number];

export const CATEGORY_LABELS: Record<Category, string> = {
  billing: "Billing",
  account_access: "Account access",
  bug_report: "Bug report",
  feature_request: "Feature request",
  how_to: "How-to",
  outage: "Outage",
  refund: "Refund",
  other: "Other",
};

export const STATUSES: TicketStatus[] = [
  "pending",
  "processing",
  "triaged",
  "assigned",
  "in_progress",
  "resolved",
  "closed",
  "failed",
];

export const STATUS_LABELS: Record<TicketStatus, string> = {
  pending: "Pending",
  processing: "Processing",
  triaged: "Triaged",
  assigned: "Assigned",
  in_progress: "In progress",
  resolved: "Resolved",
  closed: "Closed",
  failed: "Failed",
};

export const STATUS_STYLES: Record<TicketStatus, string> = {
  pending:
    "border-stone-400/50 bg-stone-500/5 text-stone-700 dark:text-stone-300 dark:border-stone-500/40",
  processing:
    "border-amber-600/40 bg-amber-500/10 text-amber-800 dark:text-amber-300 dark:border-amber-500/30",
  triaged:
    "border-sky-700/30 bg-sky-600/10 text-sky-800 dark:text-sky-300 dark:border-sky-500/30",
  assigned:
    "border-violet-700/30 bg-violet-600/10 text-violet-800 dark:text-violet-300 dark:border-violet-500/30",
  in_progress:
    "border-teal-700/30 bg-teal-600/10 text-teal-800 dark:text-teal-300 dark:border-teal-500/30",
  resolved:
    "border-emerald-700/30 bg-emerald-600/10 text-emerald-800 dark:text-emerald-300 dark:border-emerald-500/30",
  closed:
    "border-stone-500/30 bg-stone-500/10 text-stone-600 dark:text-stone-400 dark:border-stone-500/30",
  failed:
    "border-red-700/40 bg-red-600/10 text-red-800 dark:text-red-300 dark:border-red-500/30",
};

export const PRIORITIES: Priority[] = ["p1", "p2", "p3", "p4"];

export const PRIORITY_LABELS: Record<Priority, string> = {
  p1: "P1 Critical",
  p2: "P2 High",
  p3: "P3 Normal",
  p4: "P4 Low",
};

export const PRIORITY_SHORT: Record<Priority, string> = {
  p1: "P1",
  p2: "P2",
  p3: "P3",
  p4: "P4",
};

export const PRIORITY_STYLES: Record<Priority, string> = {
  p1: "border-red-700/40 bg-red-600/10 text-red-800 dark:border-red-500/40 dark:text-red-300",
  p2: "border-amber-700/40 bg-amber-500/10 text-amber-800 dark:border-amber-500/40 dark:text-amber-300",
  p3: "border-sky-700/40 bg-sky-600/10 text-sky-800 dark:border-sky-500/40 dark:text-sky-300",
  p4: "border-stone-500/40 bg-stone-500/10 text-stone-600 dark:border-stone-500/40 dark:text-stone-400",
};

export const PRIORITY_BAR: Record<Priority, string> = {
  p1: "#B3261E",
  p2: "#B45309",
  p3: "#0369A1",
  p4: "#78716C",
};

export const REVIEW_CONFIDENCE = 0.39;

export const NEXT_STATUS: Partial<Record<TicketStatus, { label: string; next: TicketStatus }>> = {
  triaged: { label: "Start work", next: "in_progress" },
  assigned: { label: "Start work", next: "in_progress" },
  in_progress: { label: "Resolve", next: "resolved" },
  resolved: { label: "Reopen", next: "in_progress" },
};

export const EVENT_LABELS: Record<string, string> = {
  created: "Ticket received",
  processing: "Triage started",
  triaged: "Triaged",
  assigned: "Assigned",
  duplicate_detected: "Duplicate detected",
  status_changed: "Status changed",
  category_overridden: "Category overridden",
  priority_overridden: "Priority overridden",
  reassigned: "Reassigned",
  failed: "Processing failed",
  retried: "Requeued",
  sla_breached: "SLA breached",
  summarized: "Summary added",
};
