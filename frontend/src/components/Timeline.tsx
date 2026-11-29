import type { TicketEvent } from "../api/types";
import { cn } from "../lib/cn";
import { EVENT_LABELS, PRIORITY_SHORT } from "../lib/constants";
import {
  categoryLabel,
  formatPercent,
  formatTime,
  humanize,
  titleCase,
} from "../lib/format";

type Detail = { label: string; value: string };

function asRecord(payload: Record<string, unknown>): Record<string, unknown> {
  return payload;
}

function eventDetails(event: TicketEvent): Detail[] {
  const payload = asRecord(event.payload);
  const details: Detail[] = [];
  const push = (label: string, value: unknown) => {
    if (value === null || value === undefined || value === "") return;
    details.push({ label, value: String(value) });
  };

  switch (event.type) {
    case "status_changed":
      push("From", humanize(String(payload.from ?? "")));
      push("To", humanize(String(payload.to ?? "")));
      break;
    case "category_overridden":
      push("From", categoryLabel(String(payload.from ?? "")));
      push("To", categoryLabel(String(payload.to ?? "")));
      push("Confidence", formatPercent(Number(payload.confidence), 1));
      break;
    case "priority_overridden":
      push("From", PRIORITY_SHORT[payload.from as keyof typeof PRIORITY_SHORT] ?? "—");
      push("To", PRIORITY_SHORT[payload.to as keyof typeof PRIORITY_SHORT] ?? "—");
      break;
    case "triaged":
      push("Category", categoryLabel(String(payload.category ?? "")));
      push("Priority", PRIORITY_SHORT[payload.priority as keyof typeof PRIORITY_SHORT] ?? "—");
      push("Score", payload.score);
      push("Confidence", formatPercent(Number(payload.confidence), 1));
      push("Model", payload.model_version);
      break;
    case "assigned":
      push("Strategy", humanize(String(payload.strategy ?? "")));
      break;
    case "reassigned":
      push("Assignee", payload.assignee_id ? String(payload.assignee_id).slice(0, 8) : "Unassigned");
      break;
    case "duplicate_detected":
      push("Similarity", formatPercent(Number(payload.similarity), 1));
      push("Original", payload.duplicate_of_id ? String(payload.duplicate_of_id).slice(0, 8) : null);
      break;
    case "failed":
      push("Error", payload.error);
      break;
    case "summarized":
      push("Provider", humanize(String(payload.provider ?? "")));
      push("Model", payload.model);
      break;
    case "sla_breached":
      push("Due", payload.due_at);
      break;
    default:
      for (const [key, value] of Object.entries(payload)) {
        if (typeof value === "string" || typeof value === "number") {
          push(titleCase(key.replaceAll("_", " ")), value);
        }
      }
  }

  return details;
}

function actorLabel(actor: string): string {
  if (actor.startsWith("user:")) return "agent";
  if (actor.startsWith("api_key:")) return "api key";
  return actor;
}

const ACCENT_EVENTS = new Set([
  "category_overridden",
  "priority_overridden",
  "reassigned",
  "summarized",
]);
const DANGER_EVENTS = new Set(["failed", "sla_breached"]);

export function Timeline({ events }: { events: TicketEvent[] }) {
  if (events.length === 0) {
    return (
      <p className="text-sm leading-6 text-muted dark:text-ash">
        No events have been recorded yet. The first triage run will add the timeline.
      </p>
    );
  }

  return (
    <ol className="relative space-y-0" data-testid="timeline">
      {events.map((event, index) => {
        const details = eventDetails(event);
        const danger = DANGER_EVENTS.has(event.type);
        const accent = ACCENT_EVENTS.has(event.type);
        return (
          <li key={event.id} className="relative flex gap-4 pb-6 last:pb-0">
            {index < events.length - 1 ? (
              <span
                className="absolute left-[5px] top-3 h-full w-px bg-line dark:bg-edge"
                aria-hidden="true"
              />
            ) : null}
            <span
              className={cn(
                "relative z-10 mt-1.5 size-[11px] shrink-0 rounded-full border-2 border-paper dark:border-graphite",
                danger
                  ? "bg-red-600"
                  : accent
                    ? "bg-accent"
                    : "bg-ink/30 dark:bg-bone/30",
              )}
              aria-hidden="true"
            />
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <p className="text-sm font-medium text-ink dark:text-bone">
                  {EVENT_LABELS[event.type] ?? titleCase(event.type.replaceAll("_", " "))}
                </p>
                <time
                  dateTime={event.created_at}
                  className="font-mono text-[11px] tabular-nums text-muted dark:text-ash"
                  title={new Date(event.created_at).toLocaleString()}
                >
                  {formatTime(event.created_at)}
                </time>
              </div>
              <p className="mt-0.5 font-mono text-[11px] text-muted dark:text-ash">
                {actorLabel(event.actor)}
              </p>
              {details.length > 0 ? (
                <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
                  {details.map((detail) => (
                    <div key={`${detail.label}-${detail.value}`} className="flex gap-1.5 text-xs">
                      <dt className="text-muted dark:text-ash">{detail.label}</dt>
                      <dd className="font-mono text-ink dark:text-bone">{detail.value}</dd>
                    </div>
                  ))}
                </dl>
              ) : null}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
