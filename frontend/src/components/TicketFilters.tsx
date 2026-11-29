import { MagnifyingGlass, X } from "@phosphor-icons/react";

import type { AssigneeOption, TicketFilters as Filters, TicketStatus, Priority } from "../api/types";
import { CATEGORIES, CATEGORY_LABELS, PRIORITIES, PRIORITY_LABELS, STATUSES, STATUS_LABELS } from "../lib/constants";
import { cn } from "../lib/cn";

type TicketFiltersProps = {
  filters: Filters;
  search: string;
  onSearchChange: (value: string) => void;
  onChange: (patch: Partial<Filters>) => void;
  onClear: () => void;
  users: AssigneeOption[];
  currentUserId: string;
  className?: string;
};

export function TicketFilters({
  filters,
  search,
  onSearchChange,
  onChange,
  onClear,
  users,
  currentUserId,
  className,
}: TicketFiltersProps) {
  const mine = filters.assignee_id === currentUserId;
  const active = Boolean(
    filters.status || filters.priority || filters.category || filters.assignee_id || search,
  );

  return (
    <div className={cn("surface-card p-3 sm:p-4", className)}>
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
        <div className="min-w-0 flex-1">
          <label htmlFor="queue-search" className="eyebrow mb-1.5 block">
            Search subject
          </label>
          <div className="relative">
            <MagnifyingGlass
              size={16}
              className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted dark:text-ash"
              aria-hidden="true"
            />
            <input
              id="queue-search"
              type="search"
              className="input pl-9"
              placeholder="Invoice, login, outage…"
              value={search}
              onChange={(event) => onSearchChange(event.target.value)}
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:w-auto">
          <FilterSelect
            id="filter-status"
            label="Status"
            value={filters.status ?? ""}
            onChange={(value) => onChange({ status: (value || undefined) as TicketStatus | undefined })}
            options={STATUSES.map((status) => ({ value: status, label: STATUS_LABELS[status] }))}
          />
          <FilterSelect
            id="filter-priority"
            label="Priority"
            value={filters.priority ?? ""}
            onChange={(value) =>
              onChange({ priority: (value || undefined) as Priority | undefined })
            }
            options={PRIORITIES.map((priority) => ({
              value: priority,
              label: PRIORITY_LABELS[priority],
            }))}
          />
          <FilterSelect
            id="filter-category"
            label="Category"
            value={filters.category ?? ""}
            onChange={(value) => onChange({ category: value || undefined })}
            options={CATEGORIES.map((category) => ({
              value: category,
              label: CATEGORY_LABELS[category],
            }))}
          />
          <FilterSelect
            id="filter-assignee"
            label="Owner"
            value={filters.assignee_id ?? ""}
            onChange={(value) => onChange({ assignee_id: value || undefined })}
            options={users.map((user) => ({ value: user.id, label: user.display_name }))}
          />
        </div>

        <div className="flex items-center gap-2 lg:pb-0">
          <button
            type="button"
            aria-pressed={mine}
            onClick={() => onChange({ assignee_id: mine ? undefined : currentUserId })}
            className={cn(
              "btn h-11 border-line px-3 text-xs dark:border-edge",
              mine
                ? "border-ink bg-ink text-paper dark:border-bone dark:bg-bone dark:text-ink"
                : "text-muted hover:border-ink hover:text-ink dark:text-ash dark:hover:border-bone dark:hover:text-bone",
            )}
          >
            My tickets
          </button>
          {active ? (
            <button type="button" onClick={onClear} className="btn-quiet h-11 gap-1.5 px-2.5">
              <X size={14} aria-hidden="true" />
              Clear
            </button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function FilterSelect({
  id,
  label,
  value,
  onChange,
  options,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <div>
      <label htmlFor={id} className="eyebrow mb-1.5 block">
        {label}
      </label>
      <select
        id={id}
        className="select h-11 text-xs"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">All</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </div>
  );
}
