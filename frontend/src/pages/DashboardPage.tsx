import { useMemo } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipContentProps,
} from "recharts";
import { ArrowClockwise, ArrowRight } from "@phosphor-icons/react";
import { Link } from "react-router-dom";

import { useMetrics } from "../api/queries";
import type { MetricsSummary } from "../api/types";
import { PageHeader } from "../components/PageHeader";
import { WordReveal } from "../components/WordReveal";
import { ErrorState, Skeleton } from "../components/ui/State";
import { cn } from "../lib/cn";
import {
  CATEGORY_LABELS,
  PRIORITIES,
  PRIORITY_BAR,
  PRIORITY_SHORT,
  STATUS_LABELS,
  type Category,
} from "../lib/constants";
import { formatHour, formatNumber, formatPercent, pluralize } from "../lib/format";

const OPEN_BREAKDOWN = ["pending", "processing", "triaged", "assigned", "in_progress"] as const;

const OPEN_BAR: Record<(typeof OPEN_BREAKDOWN)[number], string> = {
  pending: "bg-stone-400",
  processing: "bg-amber-500",
  triaged: "bg-sky-600",
  assigned: "bg-violet-600",
  in_progress: "bg-teal-600",
};

export function DashboardPage() {
  const metrics = useMetrics();

  if (metrics.isPending) {
    return (
      <div className="container-page">
        <PageHeader title="The shape of the work." description="Reading the desk." />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Skeleton className="col-span-2 row-span-2 h-72" />
          <Skeleton className="h-36" />
          <Skeleton className="h-36" />
          <Skeleton className="h-36" />
          <Skeleton className="h-36" />
          <Skeleton className="col-span-2 h-32" />
          <Skeleton className="col-span-2 h-32" />
        </div>
      </div>
    );
  }

  if (metrics.isError || !metrics.data) {
    return (
      <div className="container-page">
        <PageHeader title="The shape of the work." />
        <ErrorState
          title="The dashboard is blind."
          message={
            metrics.error instanceof Error
              ? metrics.error.message
              : "Metrics could not be read from the API."
          }
          onRetry={() => void metrics.refetch()}
        />
      </div>
    );
  }

  return (
    <DashboardContent
      data={metrics.data}
      refreshing={metrics.isFetching}
      onRefresh={() => void metrics.refetch()}
    />
  );
}

function DashboardContent({
  data,
  refreshing,
  onRefresh,
}: {
  data: MetricsSummary;
  refreshing: boolean;
  onRefresh: () => void;
}) {
  const openTotal = data.open_tickets;
  const volume = data.tickets_per_hour.reduce((sum, point) => sum + point.count, 0);
  const p95 = data.triage_latency.p95_ms;
  const p50 = data.triage_latency.p50_ms;

  const categoryData = useMemo(
    () =>
      Object.entries(data.by_category)
        .filter(([, count]) => count > 0)
        .map(([category, count]) => ({
          category,
          label: CATEGORY_LABELS[category as Category] ?? category,
          count,
        }))
        .sort((left, right) => right.count - left.count),
    [data.by_category],
  );

  const priorityData = useMemo(
    () =>
      PRIORITIES.map((priority) => ({
        priority,
        label: PRIORITY_SHORT[priority],
        count: data.by_priority[priority] ?? 0,
      })),
    [data.by_priority],
  );

  return (
    <div className="container-page">
      <PageHeader
        title="The shape of the work."
        description="Live counts from the database and queue, refreshed every thirty seconds. No sampled or estimated numbers."
        actions={
          <>
            <span className="inline-flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
              <span className="size-1.5 animate-pulse-dot rounded-full bg-emerald-600 dark:bg-emerald-400" />
              Live · 30s
            </span>
            <button
              type="button"
              onClick={onRefresh}
              className="btn-quiet size-9 p-0"
              aria-label="Refresh metrics"
              title="Refresh"
            >
              <ArrowClockwise size={16} className={cn(refreshing && "animate-spin")} />
            </button>
          </>
        }
        meta={
          <p className="font-mono text-[11px] tabular-nums text-muted dark:text-ash">
            {pluralize(data.total_tickets, "ticket")} all time · {pluralize(openTotal, "open")}
          </p>
        }
      />

      <div className="grid grid-flow-dense grid-cols-2 gap-3 lg:grid-cols-4">
        <article className="col-span-2 row-span-2 flex min-h-72 flex-col justify-between bg-ink p-6 text-paper dark:bg-bone dark:text-ink sm:p-7">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.16em] opacity-60">
              Open tickets
            </p>
            <p className="mt-3 font-display text-[clamp(4rem,8vw,7rem)] leading-none tracking-tightest tabular-nums">
              {formatNumber(openTotal)}
            </p>
            <p className="mt-2 max-w-xs text-sm leading-6 opacity-60">
              Pending, processing, triaged, assigned or in progress.
            </p>
          </div>

          <div className="mt-8">
            <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-paper/15 dark:bg-ink/15">
              {OPEN_BREAKDOWN.map((status) => {
                const count = data.by_status[status] ?? 0;
                if (count === 0 || openTotal === 0) return null;
                return (
                  <span
                    key={status}
                    className={cn("h-full", OPEN_BAR[status])}
                    style={{ width: `${(count / openTotal) * 100}%` }}
                  />
                );
              })}
            </div>
            <ul className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1.5 text-xs sm:grid-cols-3">
              {OPEN_BREAKDOWN.map((status) => (
                <li key={status} className="flex items-baseline justify-between gap-2">
                  <span className="opacity-60">{STATUS_LABELS[status]}</span>
                  <span className="font-mono tabular-nums">{data.by_status[status] ?? 0}</span>
                </li>
              ))}
            </ul>
          </div>
        </article>

        <Link
          to="/tickets?priority=p1"
          className={cn(
            "group flex min-h-36 flex-col justify-between border p-5 transition-colors",
            data.p1_open > 0
              ? "border-red-700/35 bg-red-600/5 hover:border-red-700 dark:border-red-500/30 dark:hover:border-red-400"
              : "border-line bg-surface hover:border-ink dark:border-edge dark:bg-coal dark:hover:border-bone",
          )}
        >
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
            P1 open
          </p>
          <div>
            <p
              className={cn(
                "font-display text-4xl tabular-nums tracking-tightest",
                data.p1_open > 0 && "text-red-700 dark:text-red-400",
              )}
            >
              {formatNumber(data.p1_open)}
            </p>
            <p className="mt-2 flex items-center gap-1 text-xs text-muted transition-colors group-hover:text-ink dark:text-ash dark:group-hover:text-bone">
              Needs attention now
              <ArrowRight size={12} />
            </p>
          </div>
        </Link>

        <article
          className={cn(
            "flex min-h-36 flex-col justify-between border p-5",
            data.sla_breaches > 0
              ? "border-red-700/35 bg-red-600/5 dark:border-red-500/30"
              : "border-line bg-surface dark:border-edge dark:bg-coal",
          )}
        >
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
            SLA breaches
          </p>
          <div>
            <p
              className={cn(
                "font-display text-4xl tabular-nums tracking-tightest",
                data.sla_breaches > 0 && "text-red-700 dark:text-red-400",
              )}
            >
              {formatNumber(data.sla_breaches)}
            </p>
            <p className="mt-2 text-xs text-muted dark:text-ash">Flagged by the SLA scan</p>
          </div>
        </article>

        <article className="flex min-h-36 flex-col justify-between border border-line bg-surface p-5 dark:border-edge dark:bg-coal">
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
            Duplicate rate
          </p>
          <div>
            <p className="font-display text-4xl tabular-nums tracking-tightest">
              {formatPercent(data.duplicate_rate, 1)}
            </p>
            <p className="mt-2 text-xs text-muted dark:text-ash">Of tickets that finished triage</p>
          </div>
        </article>

        <article className="flex min-h-36 flex-col justify-between border border-line bg-surface p-5 dark:border-edge dark:bg-coal">
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
            Queue depth
          </p>
          <div>
            <p className="font-display text-4xl tabular-nums tracking-tightest">
              {data.queue_depth === null ? "—" : formatNumber(data.queue_depth)}
            </p>
            <p className="mt-2 text-xs text-muted dark:text-ash">
              {data.queue_depth === null ? "Redis unreachable" : "Messages waiting in Redis"}
            </p>
          </div>
        </article>

        <article className="col-span-2 flex flex-wrap items-end justify-between gap-6 border border-line bg-surface p-5 dark:border-edge dark:bg-coal">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
              Triage latency · p95
            </p>
            <p className="mt-2 font-display text-4xl tabular-nums tracking-tightest">
              {p95 === null ? "—" : `${(p95 / 1000).toFixed(2)}s`}
            </p>
          </div>
          <div className="text-right text-xs text-muted dark:text-ash">
            <p>p50 {p50 === null ? "—" : `${(p50 / 1000).toFixed(2)}s`}</p>
            <p className="mt-1">From ingest to triaged</p>
          </div>
        </article>

        <article className="col-span-2 flex flex-wrap items-end justify-between gap-6 border border-line bg-surface p-5 dark:border-edge dark:bg-coal">
          <div>
            <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
              Last 24 hours
            </p>
            <p className="mt-2 font-display text-4xl tabular-nums tracking-tightest">
              {formatNumber(volume)}
            </p>
          </div>
          <p className="max-w-[14rem] text-right text-xs leading-5 text-muted dark:text-ash">
            Tickets received in the rolling hourly buckets shown below.
          </p>
        </article>
      </div>

      <section className="mt-20" aria-labelledby="activity-heading">
        <div className="flex items-end justify-between gap-4 border-b border-line pb-4 dark:border-edge">
          <h2 id="activity-heading" className="font-display text-3xl tracking-tight">
            Activity
          </h2>
          <p className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
            Last 24 hours · UTC hours
          </p>
        </div>

        <figure
          className="mt-8"
          role="img"
          aria-label={`Tickets per hour over the last 24 hours, ${formatNumber(volume)} in total`}
        >
          <div className="h-64 w-full text-muted dark:text-ash">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={data.tickets_per_hour} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="volumeFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#B8431B" stopOpacity={0.28} />
                    <stop offset="100%" stopColor="#B8431B" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid vertical={false} stroke="currentColor" strokeOpacity={0.2} />
                <XAxis
                  dataKey="hour"
                  tickFormatter={formatHour}
                  tick={{ fill: "currentColor", fontSize: 10 }}
                  axisLine={false}
                  tickLine={false}
                  interval={3}
                />
                <YAxis
                  allowDecimals={false}
                  tick={{ fill: "currentColor", fontSize: 10 }}
                  axisLine={false}
                  tickLine={false}
                  width={44}
                />
                <Tooltip content={<ChartTip />} />
                <Area
                  type="monotone"
                  dataKey="count"
                  name="Tickets"
                  stroke="#B8431B"
                  strokeWidth={1.8}
                  fill="url(#volumeFill)"
                  activeDot={{ r: 3, fill: "#B8431B", strokeWidth: 0 }}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <figcaption className="sr-only">
            {data.tickets_per_hour
              .map((point) => `${formatHour(point.hour)}: ${point.count}`)
              .join(", ")}
          </figcaption>
        </figure>
      </section>

      <div className="mt-16 grid gap-10 lg:grid-cols-12">
        <section className="lg:col-span-7" aria-labelledby="category-heading">
          <div className="border-b border-line pb-4 dark:border-edge">
            <h2 id="category-heading" className="font-display text-2xl tracking-tight">
              By category
            </h2>
          </div>
          {categoryData.length === 0 ? (
            <p className="mt-6 text-sm text-muted dark:text-ash">No categorised tickets yet.</p>
          ) : (
            <figure
              className="mt-6"
              role="img"
              aria-label={categoryData.map((item) => `${item.label}: ${item.count}`).join(", ")}
            >
              <div className="h-64 w-full text-ink dark:text-bone">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={categoryData}
                    layout="vertical"
                    margin={{ top: 0, right: 12, left: 8, bottom: 0 }}
                  >
                    <CartesianGrid horizontal={false} stroke="currentColor" strokeOpacity={0.15} />
                    <XAxis type="number" hide />
                    <YAxis
                      type="category"
                      dataKey="label"
                      width={104}
                      tick={{ fill: "currentColor", fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip content={<ChartTip />} cursor={{ fill: "currentColor", opacity: 0.06 }} />
                    <Bar dataKey="count" name="Tickets" fill="currentColor" barSize={14} radius={[0, 2, 2, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </figure>
          )}
        </section>

        <section className="lg:col-span-5" aria-labelledby="priority-heading">
          <div className="border-b border-line pb-4 dark:border-edge">
            <h2 id="priority-heading" className="font-display text-2xl tracking-tight">
              Priority mix
            </h2>
          </div>
          <figure
            className="mt-6"
            role="img"
            aria-label={priorityData.map((item) => `${item.label}: ${item.count}`).join(", ")}
          >
            <div className="h-64 w-full text-muted dark:text-ash">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={priorityData} margin={{ top: 8, right: 4, left: -24, bottom: 0 }}>
                  <CartesianGrid vertical={false} stroke="currentColor" strokeOpacity={0.2} />
                  <XAxis
                    dataKey="label"
                    tick={{ fill: "currentColor", fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    allowDecimals={false}
                    tick={{ fill: "currentColor", fontSize: 10 }}
                    axisLine={false}
                    tickLine={false}
                    width={40}
                  />
                  <Tooltip content={<ChartTip />} cursor={{ fill: "currentColor", opacity: 0.06 }} />
                  <Bar dataKey="count" name="Tickets" radius={[2, 2, 0, 0]} maxBarSize={52}>
                    {priorityData.map((item) => (
                      <Cell key={item.priority} fill={PRIORITY_BAR[item.priority]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </figure>
        </section>
      </div>

      <section className="mt-32 border-t border-line pt-16 dark:border-edge">
        <WordReveal
          as="h2"
          text="Triage is a system. Judgment stays yours."
          className="max-w-5xl text-[clamp(2.2rem,4.5vw,4rem)]"
        />
        <div className="mt-10 flex flex-col gap-6 sm:flex-row sm:items-end sm:justify-between">
          <p className="max-w-md text-sm leading-6 text-muted dark:text-ash">
            The pipeline does the sorting, the counting and the first explanation. Your
            team decides what the conversation actually needs.
          </p>
          <Link to="/tickets" className="btn-primary shrink-0">
            Open the queue
            <ArrowRight size={16} aria-hidden="true" />
          </Link>
        </div>
      </section>
    </div>
  );
}

function ChartTip({ active, payload, label }: Partial<TooltipContentProps<number, string>>) {
  if (!active || !payload || payload.length === 0) return null;
  const heading =
    typeof label === "string" && label.includes("T") ? formatHour(label) : String(label ?? "");
  return (
    <div className="border border-line bg-surface px-3 py-2 text-xs shadow-lg dark:border-edge dark:bg-coal">
      <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted dark:text-ash">
        {heading}
      </p>
      {payload.map((entry) => (
        <p key={String(entry.dataKey)} className="mt-1 flex items-baseline gap-2 text-ink dark:text-bone">
          <span className="font-mono tabular-nums">{formatNumber(Number(entry.value))}</span>
          <span className="text-muted dark:text-ash">{entry.name}</span>
        </p>
      ))}
    </div>
  );
}
