import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <main className="container-page flex min-h-screen max-w-3xl flex-col justify-center py-20">
      <p className="font-mono text-[11px] uppercase tracking-[0.16em] text-accent">404</p>
      <h1 className="display mt-4 text-[clamp(2.5rem,6vw,4.5rem)]">
        This page is off the desk.
      </h1>
      <p className="mt-5 max-w-md text-sm leading-6 text-muted dark:text-ash">
        The address does not match a queue, dashboard or settings screen. Everything
        else is still where you left it.
      </p>
      <Link to="/tickets" className="btn-primary mt-8 w-fit">
        Back to the queue
      </Link>
    </main>
  );
}
