import type { ReactNode } from "react";

export function PageHeader({
  title,
  description,
  actions,
  meta,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  meta?: ReactNode;
}) {
  return (
    <header className="flex flex-col gap-8 pb-10 pt-10 md:flex-row md:items-end md:justify-between md:pt-16">
      <div className="min-w-0">
        <h1 className="display max-w-4xl text-[clamp(2.4rem,4.6vw,4rem)]">{title}</h1>
        {description ? (
          <p className="mt-4 max-w-xl text-sm leading-6 text-muted dark:text-ash">{description}</p>
        ) : null}
        {meta ? <div className="mt-6">{meta}</div> : null}
      </div>
      {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}
