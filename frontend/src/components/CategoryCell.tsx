import { WarningCircle } from "@phosphor-icons/react";

import { cn } from "../lib/cn";
import { REVIEW_CONFIDENCE } from "../lib/constants";
import { categoryLabel, formatPercent } from "../lib/format";

export function CategoryCell({
  category,
  confidence,
  className,
}: {
  category: string | null;
  confidence: number | null;
  className?: string;
}) {
  const low = confidence !== null && confidence < REVIEW_CONFIDENCE;

  return (
    <div className={cn("min-w-0", className)}>
      <div className="flex items-center gap-1.5">
        <span className="truncate text-sm text-ink dark:text-bone">{categoryLabel(category)}</span>
        {low ? (
          <span
            className="inline-flex items-center gap-1 font-mono text-[10px] uppercase tracking-[0.08em] text-amber-700 dark:text-amber-300"
            title={`Confidence ${formatPercent(confidence, 1)} is below the review threshold`}
          >
            <WarningCircle size={12} aria-hidden="true" />
            Review
          </span>
        ) : null}
      </div>
      <div className="mt-1 flex items-center gap-2">
        <span
          className="h-0.5 w-14 overflow-hidden rounded-full bg-line/80 dark:bg-edge"
          aria-hidden="true"
        >
          <span
            className={cn("block h-full", low ? "bg-amber-600" : "bg-ink/40 dark:bg-bone/40")}
            style={{ width: `${Math.max(2, Math.min(100, (confidence ?? 0) * 100))}%` }}
          />
        </span>
        <span className="font-mono text-[11px] tabular-nums text-muted dark:text-ash">
          {confidence === null ? "—" : formatPercent(confidence)}
        </span>
      </div>
    </div>
  );
}
