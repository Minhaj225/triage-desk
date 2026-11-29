import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  ArrowLeft,
  ArrowSquareOut,
  Copy,
  Sparkle,
  WarningCircle,
} from "@phosphor-icons/react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import {
  useAssignableUsers,
  useRetryTicket,
  useSimilarTickets,
  useTicket,
  useTicketEvents,
  useUpdateTicket,
} from "../api/queries";
import type { Priority, TicketStatus } from "../api/types";
import { useAuth } from "../auth/useAuth";
import { PageHeader } from "../components/PageHeader";
import { PriorityBadge } from "../components/PriorityBadge";
import { ScoreBars } from "../components/ScoreBars";
import { SlaCountdown } from "../components/SlaCountdown";
import { StatusPill } from "../components/StatusPill";
import { Timeline } from "../components/Timeline";
import { ConfirmDialog, Modal } from "../components/ui/Modal";
import { ErrorState, InlineError, PageLoader, Skeleton } from "../components/ui/State";
import { cn } from "../lib/cn";
import {
  CATEGORIES,
  CATEGORY_LABELS,
  NEXT_STATUS,
  PRIORITIES,
  PRIORITY_LABELS,
  REVIEW_CONFIDENCE,
} from "../lib/constants";
import {
  categoryLabel,
  formatDate,
  formatNumber,
  formatPercent,
  formatRelative,
  initials,
  titleCase,
} from "../lib/format";

export function TicketPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const ticket = useTicket(id);
  const events = useTicketEvents(id);
  const similar = useSimilarTickets(id);
  const assignable = useAssignableUsers();
  const duplicate = useTicket(ticket.data?.duplicate_of_id ?? "", {
    enabled: Boolean(ticket.data?.duplicate_of_id),
    refetchInterval: 0,
  });
  const update = useUpdateTicket(id);
  const retry = useRetryTicket(id);

  const [overrideOpen, setOverrideOpen] = useState(false);
  const [draftCategory, setDraftCategory] = useState("");
  const [draftPriority, setDraftPriority] = useState<Priority | "">("");
  const [closeOpen, setCloseOpen] = useState(false);
  const [retryOpen, setRetryOpen] = useState(false);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, [id]);

  useEffect(() => {
    if (!overrideOpen || !ticket.data) return;
    setDraftCategory(ticket.data.category ?? "");
    setDraftPriority(ticket.data.priority ?? "");
  }, [overrideOpen, ticket.data]);

  const changedFields = useMemo(() => {
    if (!ticket.data) return null;
    const category = draftCategory && draftCategory !== ticket.data.category ? draftCategory : null;
    const priority = draftPriority && draftPriority !== ticket.data.priority ? draftPriority : null;
    if (!category && !priority) return null;
    return { category, priority };
  }, [draftCategory, draftPriority, ticket.data]);

  if (ticket.isPending) {
    return <PageLoader label="Opening the ticket" />;
  }

  if (ticket.isError || !ticket.data) {
    const notFound = ticket.error instanceof ApiError && ticket.error.status === 404;
    return (
      <div className="container-page pt-16">
        <Link to="/tickets" className="btn-quiet -ml-3 mb-8">
          <ArrowLeft size={16} />
          Queue
        </Link>
        <ErrorState
          title={notFound ? "That ticket is gone." : "The ticket could not load."}
          message={
            notFound
              ? "It may have been removed, or the link may be incomplete."
              : ticket.error instanceof Error
                ? ticket.error.message
                : "Try again in a moment."
          }
          onRetry={() => void ticket.refetch()}
        />
      </div>
    );
  }

  const data = ticket.data;
  const nextAction = NEXT_STATUS[data.status];
  const isAdmin = user?.role === "admin";
  const mutationError = update.error ?? retry.error;
  const busy = update.isPending || retry.isPending;

  function applyStatus(status: TicketStatus) {
    update.mutate({ status });
  }

  function applyOverride() {
    if (!changedFields) return;
    update.mutate(
      {
        ...(changedFields.category ? { category: changedFields.category } : {}),
        ...(changedFields.priority ? { priority: changedFields.priority } : {}),
      },
      { onSuccess: () => setOverrideOpen(false) },
    );
  }

  return (
    <div className="container-page">
      <div className="pt-6">
        <button type="button" onClick={() => navigate("/tickets")} className="btn-quiet -ml-3">
          <ArrowLeft size={16} />
          Queue
        </button>
      </div>

      <PageHeader
        title={data.subject}
        meta={
          <div className="flex flex-wrap items-center gap-2">
            <PriorityBadge priority={data.priority} />
            <StatusPill status={data.status} />
            <span
              data-testid="ticket-category"
              className="chip border-line text-muted dark:border-edge dark:text-ash"
            >
              {categoryLabel(data.category)}
            </span>
            {data.category_source === "agent" ? (
              <span className="chip border-accent/30 bg-accent/5 text-accent">Agent set</span>
            ) : null}
            {data.duplicate_of_id ? (
              <span className="chip border-accent/30 bg-accent/5 text-accent">
                <Copy size={11} aria-hidden="true" />
                Duplicate
              </span>
            ) : null}
          </div>
        }
        actions={
          <div className="text-right">
            <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
              Opened
            </p>
            <p className="mt-1 text-sm">{formatDate(data.created_at)}</p>
            <p className="mt-0.5 font-mono text-[11px] text-muted dark:text-ash">
              {formatRelative(data.created_at)}
            </p>
          </div>
        }
        description={`${data.requester_email} · ${titleCase(data.customer_tier)} customer · via ${data.source}`}
      />

      {data.duplicate_of_id ? (
        <div className="mb-10 flex flex-col gap-3 border-l-2 border-accent bg-accent/5 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-3">
            <Copy size={18} className="mt-0.5 shrink-0 text-accent" aria-hidden="true" />
            <div>
              <p className="text-sm font-medium">Linked to an earlier report</p>
              <p className="mt-0.5 text-sm text-muted dark:text-ash">
                {duplicate.data ? duplicate.data.subject : "Loading the original ticket…"}
              </p>
            </div>
          </div>
          <Link to={`/tickets/${data.duplicate_of_id}`} className="btn-secondary shrink-0">
            Open original
            <ArrowSquareOut size={15} aria-hidden="true" />
          </Link>
        </div>
      ) : null}

      <div className="grid gap-12 pb-8 lg:grid-cols-[minmax(0,1fr)_21rem] lg:gap-14">
        <div className="min-w-0 space-y-14">
          {data.summary ? (
            <section aria-labelledby="summary-heading">
              <div className="border border-line bg-surface p-5 dark:border-edge dark:bg-coal">
                <h2
                  id="summary-heading"
                  className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.16em] text-muted dark:text-ash"
                >
                  <Sparkle size={13} className="text-accent" aria-hidden="true" />
                  Generated summary
                </h2>
                <p className="mt-3 max-w-prose text-sm leading-7">{data.summary}</p>
              </div>
            </section>
          ) : null}

          <section aria-labelledby="message-heading">
            <SectionHeading id="message-heading" title="The message" />
            <p className="mt-5 max-w-prose whitespace-pre-wrap text-[15px] leading-7 text-ink/90 dark:text-bone/90">
              {data.body}
            </p>
          </section>

          <section aria-labelledby="classification-heading">
            <SectionHeading
              id="classification-heading"
              title="Classification"
              aside={
                data.model_version ? (
                  <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted dark:text-ash">
                    {data.model_version}
                  </span>
                ) : null
              }
            />
            <div className="mt-6 grid gap-8 sm:grid-cols-[minmax(0,1fr)_10rem]">
              <ScoreBars
                scores={data.category_scores}
                selected={data.category}
                confidence={data.category_confidence}
              />
              <dl className="space-y-4 border-t border-line pt-4 dark:border-edge sm:border-l sm:border-t-0 sm:pl-6 sm:pt-0">
                <div>
                  <dt className="eyebrow">Chosen category</dt>
                  <dd className="mt-1 text-sm">{categoryLabel(data.category)}</dd>
                </div>
                <div>
                  <dt className="eyebrow">Confidence</dt>
                  <dd className="mt-1 font-mono text-sm tabular-nums">
                    {formatPercent(data.category_confidence, 1)}
                  </dd>
                </div>
                <div>
                  <dt className="eyebrow">Source</dt>
                  <dd className="mt-1 text-sm">
                    {data.category_source === "agent" ? "Agent override" : "Model"}
                  </dd>
                </div>
                {data.category_confidence !== null &&
                data.category_confidence < REVIEW_CONFIDENCE ? (
                  <p className="flex items-start gap-1.5 text-xs leading-5 text-amber-800 dark:text-amber-300">
                    <WarningCircle size={13} className="mt-0.5 shrink-0" aria-hidden="true" />
                    Below the review threshold
                  </p>
                ) : null}
              </dl>
            </div>
          </section>

          <section aria-labelledby="priority-heading">
            <SectionHeading id="priority-heading" title="Why this priority" />
            {data.priority_reasons.length > 0 ? (
              <ul className="mt-5 space-y-3">
                {data.priority_reasons.map((reason) => (
                  <li
                    key={reason}
                    className="flex items-start gap-3 border-b border-line pb-3 text-sm leading-6 last:border-0 dark:border-edge"
                  >
                    <span className="mt-2 size-1 shrink-0 rounded-full bg-accent" aria-hidden="true" />
                    {reason}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 text-sm text-muted dark:text-ash">
                No priority rules matched this ticket.
              </p>
            )}
          </section>

          <section aria-labelledby="similar-heading">
            <SectionHeading id="similar-heading" title="Similar tickets" />
            <div className="mt-4">
              {similar.isPending ? (
                <div className="space-y-2">
                  <Skeleton className="h-10 w-full" />
                  <Skeleton className="h-10 w-full" />
                </div>
              ) : similar.isError ? (
                <p className="text-sm leading-6 text-muted dark:text-ash">
                  {similar.error instanceof ApiError && similar.error.status === 409
                    ? "This ticket has no embedding yet, so similarity is unavailable until triage finishes."
                    : "Similar tickets could not be loaded."}
                </p>
              ) : similar.data && similar.data.length > 0 ? (
                <ul className="divide-y divide-line border-y border-line dark:divide-edge dark:border-edge">
                  {similar.data.map((item) => (
                    <li key={item.id}>
                      <Link
                        to={`/tickets/${item.id}`}
                        className="group flex items-center justify-between gap-4 py-3"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm text-ink group-hover:text-accent dark:text-bone dark:group-hover:text-accent">
                            {item.subject}
                          </p>
                          <p className="mt-0.5 text-xs text-muted dark:text-ash">
                            {categoryLabel(item.category)} · {formatRelative(item.created_at)}
                          </p>
                        </div>
                        <span className="shrink-0 font-mono text-xs tabular-nums text-muted dark:text-ash">
                          {formatPercent(item.similarity, 1)}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-sm text-muted dark:text-ash">
                  Nothing close enough to link. This ticket stands on its own.
                </p>
              )}
            </div>
          </section>

          <section aria-labelledby="timeline-heading">
            <SectionHeading
              id="timeline-heading"
              title="Timeline"
              aside={
                <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted dark:text-ash">
                  {formatNumber(events.data?.length ?? 0)} events
                </span>
              }
            />
            <div className="mt-6">
              {events.isPending ? (
                <div className="space-y-4">
                  <Skeleton className="h-12 w-full" />
                  <Skeleton className="h-12 w-full" />
                  <Skeleton className="h-12 w-3/4" />
                </div>
              ) : events.isError ? (
                <ErrorState
                  title="The timeline could not load."
                  message="Events are still safe; this view just could not read them."
                  onRetry={() => void events.refetch()}
                />
              ) : (
                <Timeline events={events.data ?? []} />
              )}
            </div>
          </section>
        </div>

        <aside className="space-y-5 lg:sticky lg:top-6 lg:self-start">
          <div className="surface-card p-5">
            <p className="eyebrow">SLA clock</p>
            <div className="mt-3 text-2xl">
              <SlaCountdown
                dueAt={data.due_at}
                status={data.status}
                breachedAt={data.sla_breached_at}
              />
            </div>
            <dl className="mt-5 space-y-3 border-t border-line pt-4 text-xs dark:border-edge">
              <div className="flex justify-between gap-4">
                <dt className="text-muted dark:text-ash">Due</dt>
                <dd className="text-right">{formatDate(data.due_at)}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted dark:text-ash">Triaged</dt>
                <dd className="text-right">{formatDate(data.triaged_at)}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted dark:text-ash">Attempts</dt>
                <dd className="font-mono tabular-nums">{data.attempts}</dd>
              </div>
            </dl>
          </div>

          <div className="surface-card p-5">
            <p className="eyebrow">Workbench</p>

            <div className="mt-4">
              <p className="text-xs text-muted dark:text-ash">Owner</p>
              <div className="mt-2 flex items-center gap-2">
                <span className="grid size-7 place-items-center rounded-full border border-line font-mono text-[10px] dark:border-edge">
                  {data.assignee ? initials(data.assignee.display_name) : "—"}
                </span>
                <span className="text-sm">{data.assignee?.display_name ?? "Unassigned"}</span>
              </div>
              <label htmlFor="reassign" className="sr-only">
                Reassign ticket
              </label>
              <select
                id="reassign"
                className="select mt-3 h-9 text-xs"
                value={data.assignee?.id ?? ""}
                disabled={busy || data.status === "closed"}
                onChange={(event) =>
                  update.mutate({ assignee_id: event.target.value || null })
                }
              >
                <option value="">Unassigned</option>
                {(assignable.data ?? []).map((person) => (
                  <option key={person.id} value={person.id}>
                    {person.display_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="mt-5 space-y-2 border-t border-line pt-4 dark:border-edge">
              {nextAction ? (
                <button
                  type="button"
                  className="btn-primary w-full"
                  disabled={busy}
                  onClick={() => applyStatus(nextAction.next)}
                >
                  {nextAction.label}
                </button>
              ) : null}

              {data.status !== "closed" && data.status !== "failed" ? (
                <button
                  type="button"
                  className="btn-secondary w-full"
                  disabled={busy}
                  onClick={() => setCloseOpen(true)}
                >
                  Close ticket
                </button>
              ) : null}

              {data.status === "failed" && isAdmin ? (
                <button
                  type="button"
                  className="btn-primary w-full"
                  disabled={busy}
                  onClick={() => setRetryOpen(true)}
                >
                  Retry triage
                </button>
              ) : null}

              {data.status === "failed" && !isAdmin ? (
                <p className="text-xs leading-5 text-muted dark:text-ash">
                  Triage failed. An administrator can requeue it.
                </p>
              ) : null}

              {data.status === "closed" ? (
                <p className="text-xs leading-5 text-muted dark:text-ash">
                  This ticket is closed. Closed tickets are final in this workflow.
                </p>
              ) : null}

              {data.triaged_at && data.status !== "failed" ? (
                <button
                  type="button"
                  className="btn-secondary w-full"
                  disabled={busy}
                  onClick={() => {
                    update.reset();
                    setOverrideOpen(true);
                  }}
                >
                  Override model output
                </button>
              ) : null}
            </div>

            {mutationError ? (
              <div className="mt-4">
                <InlineError
                  message={
                    mutationError instanceof ApiError
                      ? mutationError.message
                      : "The change could not be saved."
                  }
                />
              </div>
            ) : null}
          </div>
        </aside>
      </div>

      <Modal
        open={overrideOpen}
        onClose={() => setOverrideOpen(false)}
        title="Override the model"
        description="The change is recorded on the timeline with its previous value and confidence. A priority override recalculates the SLA from the original triage time."
        footer={
          <>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setOverrideOpen(false)}
              disabled={update.isPending}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn-primary"
              disabled={!changedFields || update.isPending}
              onClick={applyOverride}
            >
              {update.isPending ? "Saving" : "Confirm override"}
            </button>
          </>
        }
      >
        <div className="space-y-5">
          <div>
            <label htmlFor="override-category" className="mb-1.5 block text-sm font-medium">
              Category
            </label>
            <select
              id="override-category"
              className="select"
              value={draftCategory}
              onChange={(event) => setDraftCategory(event.target.value)}
            >
              <option value="">Choose a category</option>
              {CATEGORIES.map((category) => (
                <option key={category} value={category}>
                  {CATEGORY_LABELS[category]}
                </option>
              ))}
            </select>
            <p className="mt-1.5 text-xs text-muted dark:text-ash">
              Current: {categoryLabel(data.category)} · model confidence{" "}
              {formatPercent(data.category_confidence, 1)}
            </p>
          </div>

          <div>
            <label htmlFor="override-priority" className="mb-1.5 block text-sm font-medium">
              Priority
            </label>
            <select
              id="override-priority"
              className="select"
              value={draftPriority}
              onChange={(event) => setDraftPriority(event.target.value as Priority | "")}
            >
              <option value="">Keep current priority</option>
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {PRIORITY_LABELS[priority]}
                </option>
              ))}
            </select>
            <p className="mt-1.5 text-xs text-muted dark:text-ash">
              Current: {data.priority ? PRIORITY_LABELS[data.priority] : "none"}
            </p>
          </div>

          {!changedFields ? (
            <p className="border border-line px-3 py-2 text-xs text-muted dark:border-edge dark:text-ash">
              Choose a different category or priority to enable the override.
            </p>
          ) : null}

          {update.error ? (
            <InlineError
              message={
                update.error instanceof ApiError
                  ? update.error.message
                  : "The override could not be saved."
              }
            />
          ) : null}
        </div>
      </Modal>

      <ConfirmDialog
        open={closeOpen}
        onClose={() => setCloseOpen(false)}
        onConfirm={() =>
          update.mutate(
            { status: "closed" },
            { onSuccess: () => setCloseOpen(false) },
          )
        }
        title="Close this ticket?"
        description="It leaves the active queue and the SLA clock stops. You can reopen it later from the resolved state if needed."
        confirmLabel="Close ticket"
        busy={update.isPending}
      />

      <ConfirmDialog
        open={retryOpen}
        onClose={() => setRetryOpen(false)}
        onConfirm={() =>
          retry.mutate(undefined, { onSuccess: () => setRetryOpen(false) })
        }
        title="Requeue this ticket?"
        description="It returns to pending, resets its attempt count and runs through triage again. The previous failed job stays on the timeline."
        confirmLabel="Retry triage"
        busy={retry.isPending}
        tone="primary"
      />
    </div>
  );
}

function SectionHeading({
  id,
  title,
  aside,
}: {
  id: string;
  title: string;
  aside?: ReactNode;
}) {
  return (
    <div className="flex items-end justify-between gap-4 border-b border-line pb-3 dark:border-edge">
      <h2 id={id} className={cn("font-display text-2xl tracking-tight")}>
        {title}
      </h2>
      {aside}
    </div>
  );
}
