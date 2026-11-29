import { useEffect, useMemo, useState } from "react";
import { ArrowClockwise, ArrowRight, Copy } from "@phosphor-icons/react";
import { Link, useSearchParams } from "react-router-dom";

import { useTickets, useAssignableUsers } from "../api/queries";
import type { Priority, TicketFilters as Filters, TicketStatus } from "../api/types";
import { useAuth } from "../auth/useAuth";
import { CategoryCell } from "../components/CategoryCell";
import { PageHeader } from "../components/PageHeader";
import { PriorityBadge } from "../components/PriorityBadge";
import { SlaCountdown } from "../components/SlaCountdown";
import { StatusPill } from "../components/StatusPill";
import { TicketFilters } from "../components/TicketFilters";
import { EmptyState, ErrorState, Skeleton, Spinner } from "../components/ui/State";
import { cn } from "../lib/cn";
import { formatRelative, initials, pluralize } from "../lib/format";

function filtersFrom(params: URLSearchParams): Filters {
  return {
    status: (params.get("status") as TicketStatus | null) ?? undefined,
    priority: (params.get("priority") as Priority | null) ?? undefined,
    category: params.get("category") ?? undefined,
    assignee_id: params.get("assignee_id") ?? undefined,
    q: params.get("q") ?? undefined,
  };
}

export function QueuePage() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const filterKey = params.toString();
  const filters = useMemo(() => filtersFrom(new URLSearchParams(filterKey)), [filterKey]);
  const qParam = params.get("q") ?? "";
  const [search, setSearch] = useState(qParam);
  const tickets = useTickets(filters);
  const users = useAssignableUsers();

  useEffect(() => {
    // Only the query syncing from the URL should overwrite the draft; changing a
    // status filter must not discard what the user is still typing.
    setSearch(qParam);
  }, [qParam]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      const trimmed = search.trim();
      setParams(
        (previous) => {
          const next = new URLSearchParams(previous);
          if (trimmed) next.set("q", trimmed);
          else next.delete("q");
          return next;
        },
        { replace: true },
      );
    }, 280);
    return () => window.clearTimeout(timer);
  }, [search, setParams]);

  function updateFilters(patch: Partial<Filters>) {
    setParams(
      (previous) => {
        const next = new URLSearchParams(previous);
        for (const [key, value] of Object.entries(patch)) {
          if (value) next.set(key, String(value));
          else next.delete(key);
        }
        return next;
      },
      { replace: true },
    );
  }

  function clearFilters() {
    setSearch("");
    setParams({}, { replace: true });
  }

  const items = tickets.data?.pages.flatMap((page) => page.items) ?? [];
  const loaded = items.length;
  const hasFilters = Boolean(
    filters.status || filters.priority || filters.category || filters.assignee_id || filters.q,
  );

  return (
    <div className="container-page">
      <PageHeader
        title="The queue."
        description="Everything the desk has been handed, ordered by what burns first. Rows update while you work."
        actions={
          <>
            <span className="inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
              <span className="size-1.5 animate-pulse-dot rounded-full bg-emerald-600 dark:bg-emerald-400" />
              Live · 10s
            </span>
            <button
              type="button"
              onClick={() => void tickets.refetch()}
              className="btn-quiet size-9 p-0"
              aria-label="Refresh the queue"
              title="Refresh"
            >
              <ArrowClockwise size={16} className={cn(tickets.isFetching && "animate-spin")} />
            </button>
          </>
        }
        meta={
          <p className="font-mono text-[11px] tabular-nums text-muted dark:text-ash">
            {tickets.isPending
              ? "Reading the queue"
              : `${pluralize(loaded, "ticket")} loaded${tickets.hasNextPage ? " · more available" : ""}`}
          </p>
        }
      />

      <TicketFilters
        filters={filters}
        search={search}
        onSearchChange={setSearch}
        onChange={updateFilters}
        onClear={clearFilters}
        users={users.data ?? []}
        currentUserId={user?.id ?? ""}
      />

      {tickets.isError ? (
        <div className="mt-8">
          <ErrorState
            message="The queue could not be read. Check the API and try again."
            onRetry={() => void tickets.refetch()}
          />
        </div>
      ) : null}

      {tickets.isPending ? (
        <div className="surface-card mt-6 divide-y divide-line dark:divide-edge">
          {Array.from({ length: 7 }).map((_, index) => (
            <div key={index} className="flex items-center gap-4 p-5">
              <Skeleton className="h-5 w-16" />
              <Skeleton className="h-4 flex-1" />
              <Skeleton className="hidden h-4 w-24 sm:block" />
              <Skeleton className="hidden h-4 w-20 md:block" />
            </div>
          ))}
        </div>
      ) : null}

      {!tickets.isPending && !tickets.isError && loaded === 0 ? (
        <div className="mt-8">
          <EmptyState
            title={hasFilters ? "Nothing in this slice." : "The queue is clear."}
            description={
              hasFilters
                ? "No ticket matches the current filters. Widen the search or clear them to see everything again."
                : "New tickets will appear here as soon as they are ingested and triaged."
            }
            action={
              hasFilters ? (
                <button type="button" className="btn-secondary" onClick={clearFilters}>
                  Clear filters
                </button>
              ) : null
            }
          />
        </div>
      ) : null}

      {loaded > 0 ? (
        <>
          <div className="mt-6 hidden overflow-hidden rounded-sm border border-line bg-surface dark:border-edge dark:bg-coal lg:block">
            <div className="grid grid-cols-[6.5rem_minmax(0,1fr)_11rem_7.5rem_9rem_9.5rem] items-center gap-4 border-b border-line px-5 py-3 dark:border-edge">
              <span className="table-head">Priority</span>
              <span className="table-head">Ticket</span>
              <span className="table-head">Category / confidence</span>
              <span className="table-head">Status</span>
              <span className="table-head">Owner</span>
              <span className="table-head">SLA</span>
            </div>
            <div className="divide-y divide-line dark:divide-edge">
              {items.map((ticket) => (
                <div
                  key={ticket.id}
                  className="group relative grid grid-cols-[6.5rem_minmax(0,1fr)_11rem_7.5rem_9rem_9.5rem] items-center gap-4 px-5 py-4 transition-colors hover:bg-paper/70 dark:hover:bg-graphite/40"
                >
                  <PriorityBadge priority={ticket.priority} compact />
                  <div className="min-w-0">
                    <Link
                      to={`/tickets/${ticket.id}`}
                      className="block truncate text-sm font-medium text-ink after:absolute after:inset-0 after:content-[''] hover:text-accent dark:text-bone dark:hover:text-accent"
                    >
                      {ticket.subject}
                    </Link>
                    <p className="mt-1 flex items-center gap-2 truncate text-xs text-muted dark:text-ash">
                      <span>{formatRelative(ticket.created_at)}</span>
                      {ticket.duplicate_of_id ? (
                        <span className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-[0.08em] text-accent">
                          <Copy size={11} aria-hidden="true" />
                          Duplicate
                        </span>
                      ) : null}
                    </p>
                  </div>
                  <CategoryCell
                    category={ticket.category}
                    confidence={ticket.category_confidence}
                  />
                  <div>
                    <StatusPill status={ticket.status} />
                  </div>
                  <div className="flex min-w-0 items-center gap-2">
                    <span className="grid size-6 shrink-0 place-items-center rounded-full border border-line font-mono text-[9px] dark:border-edge">
                      {ticket.assignee ? initials(ticket.assignee.display_name) : "—"}
                    </span>
                    <span className="truncate text-xs text-muted dark:text-ash">
                      {ticket.assignee?.display_name ?? "Unassigned"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <SlaCountdown
                      dueAt={ticket.due_at}
                      status={ticket.status}
                      breachedAt={ticket.sla_breached_at}
                    />
                    <ArrowRight
                      size={14}
                      className="text-muted opacity-0 transition-opacity group-hover:opacity-100 dark:text-ash"
                      aria-hidden="true"
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="mt-4 space-y-3 lg:hidden">
            {items.map((ticket) => (
              <Link
                key={ticket.id}
                to={`/tickets/${ticket.id}`}
                className="surface-card block p-4 transition-colors hover:border-ink dark:hover:border-bone"
              >
                <div className="flex items-center justify-between gap-3">
                  <PriorityBadge priority={ticket.priority} compact />
                  <StatusPill status={ticket.status} />
                </div>
                <h2 className="mt-3 font-display text-lg leading-snug tracking-tight">
                  {ticket.subject}
                </h2>
                <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted dark:text-ash">
                  <span>{formatRelative(ticket.created_at)}</span>
                  {ticket.duplicate_of_id ? (
                    <span className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-[0.08em] text-accent">
                      <Copy size={11} aria-hidden="true" />
                      Duplicate
                    </span>
                  ) : null}
                </p>
                <div className="mt-4 grid grid-cols-2 gap-4 border-t border-line pt-3 dark:border-edge">
                  <CategoryCell category={ticket.category} confidence={ticket.category_confidence} />
                  <div className="text-right">
                    <SlaCountdown
                      dueAt={ticket.due_at}
                      status={ticket.status}
                      breachedAt={ticket.sla_breached_at}
                    />
                    <p className="mt-1 text-xs text-muted dark:text-ash">
                      {ticket.assignee?.display_name ?? "Unassigned"}
                    </p>
                  </div>
                </div>
              </Link>
            ))}
          </div>

          <div className="mt-8 flex flex-col items-center gap-2">
            {tickets.hasNextPage ? (
              <button
                type="button"
                className="btn-secondary min-w-40"
                onClick={() => void tickets.fetchNextPage()}
                disabled={tickets.isFetchingNextPage}
              >
                {tickets.isFetchingNextPage ? <Spinner /> : null}
                {tickets.isFetchingNextPage ? "Loading" : "Load more"}
              </button>
            ) : (
              <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
                End of the current queue
              </p>
            )}
          </div>
        </>
      ) : null}
    </div>
  );
}
