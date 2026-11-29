import type { ReactNode } from "react";
import { WarningCircle, ArrowClockwise } from "@phosphor-icons/react";

import { cn } from "../../lib/cn";

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-block size-4 animate-spin rounded-full border-2 border-current border-t-transparent",
        className,
      )}
    />
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse rounded-sm bg-line/70 dark:bg-edge", className)}
    />
  );
}

export function PageLoader({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex min-h-[50vh] flex-col items-center justify-center gap-4" role="status">
      <Spinner className="size-6 text-accent" />
      <p className="font-mono text-xs uppercase tracking-[0.16em] text-muted dark:text-ash">
        {label}
      </p>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-start gap-4 rounded-sm border border-dashed border-line px-6 py-14 dark:border-edge">
      <span className="size-2 rounded-full bg-accent" aria-hidden="true" />
      <h2 className="font-display text-2xl tracking-tight">{title}</h2>
      <p className="max-w-md text-sm leading-6 text-muted dark:text-ash">{description}</p>
      {action}
    </div>
  );
}

export function ErrorState({
  title = "This view could not load.",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start gap-4 rounded-sm border border-red-700/30 bg-red-600/5 px-6 py-10 dark:border-red-500/25"
    >
      <WarningCircle size={22} weight="regular" className="text-red-700 dark:text-red-400" />
      <div className="space-y-1">
        <h2 className="font-display text-2xl tracking-tight">{title}</h2>
        <p className="max-w-xl text-sm leading-6 text-muted dark:text-ash">{message}</p>
      </div>
      {onRetry ? (
        <button type="button" className="btn-secondary" onClick={onRetry}>
          <ArrowClockwise size={16} />
          Try again
        </button>
      ) : null}
    </div>
  );
}

export function InlineError({ message }: { message: string }) {
  return (
    <p
      role="alert"
      className="rounded-sm border border-red-700/25 bg-red-600/5 px-3 py-2 text-sm text-red-800 dark:border-red-500/25 dark:text-red-300"
    >
      {message}
    </p>
  );
}

export function InlineNotice({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-sm border border-line bg-surface px-3 py-2 text-sm text-muted dark:border-edge dark:bg-coal dark:text-ash">
      {children}
    </p>
  );
}
