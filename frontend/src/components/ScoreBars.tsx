import { cn } from "../lib/cn";
import { REVIEW_CONFIDENCE } from "../lib/constants";
import { categoryLabel, formatPercent } from "../lib/format";

type ScoreBarsProps = {
  scores: Record<string, number> | null | undefined;
  selected?: string | null;
  confidence?: number | null;
  threshold?: number;
};

const barTone = [
  "bg-accent",
  "bg-ink/70 dark:bg-bone/70",
  "bg-ink/35 dark:bg-bone/35",
];

export function ScoreBars({
  scores,
  selected,
  confidence,
  threshold = REVIEW_CONFIDENCE,
}: ScoreBarsProps) {
  if (!scores || Object.keys(scores).length === 0) {
    return (
      <p className="text-sm leading-6 text-muted dark:text-ash">
        No classifier scores were recorded for this ticket.
      </p>
    );
  }

  const ranked = Object.entries(scores)
    .sort((left, right) => right[1] - left[1])
    .slice(0, 3);
  const lowConfidence = confidence !== null && confidence !== undefined && confidence < threshold;

  return (
    <div className="space-y-4">
      <ol className="space-y-3">
        {ranked.map(([category, score], index) => {
          const isSelected = category === selected;
          return (
            <li key={category}>
              <div className="mb-1.5 flex items-baseline justify-between gap-4">
                <span
                  className={cn(
                    "text-sm",
                    isSelected ? "font-medium text-ink dark:text-bone" : "text-muted dark:text-ash",
                  )}
                >
                  {categoryLabel(category)}
                  {isSelected ? (
                    <span className="ml-2 font-mono text-[10px] uppercase tracking-[0.12em] text-accent">
                      chosen
                    </span>
                  ) : null}
                </span>
                <span className="font-mono text-xs tabular-nums text-muted dark:text-ash">
                  {formatPercent(score, 1)}
                </span>
              </div>
              <div
                className="h-1.5 w-full overflow-hidden rounded-full bg-line/70 dark:bg-edge"
                role="progressbar"
                aria-label={`${categoryLabel(category)} confidence`}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(score * 100)}
              >
                <div
                  className={cn("h-full rounded-full", barTone[index] ?? barTone[2])}
                  style={{ width: `${Math.max(1, Math.min(100, score * 100))}%` }}
                />
              </div>
            </li>
          );
        })}
      </ol>
      {lowConfidence ? (
        <p className="rounded-sm border border-amber-600/30 bg-amber-500/5 px-3 py-2 text-xs leading-5 text-amber-900 dark:text-amber-200">
          Confidence is below the {formatPercent(threshold)} review threshold, so this ticket
          fell back to <span className="font-medium">Other</span>. A second look is worthwhile.
        </p>
      ) : null}
    </div>
  );
}
