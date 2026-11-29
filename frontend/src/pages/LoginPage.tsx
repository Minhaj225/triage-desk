import { useRef, useState, type FormEvent } from "react";
import { ArrowRight, WarningCircle } from "@phosphor-icons/react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { useAuth } from "../auth/useAuth";
import { InlineError, Spinner } from "../components/ui/State";
import { gsap, prefersReducedMotion, useGSAP } from "../lib/gsap";

type LocationState = { from?: string };

export function LoginPage() {
  const { user, isLoading, signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const scope = useRef<HTMLDivElement>(null);

  useGSAP(
    () => {
      if (!scope.current || prefersReducedMotion()) return;
      gsap.from("[data-enter]", {
        y: 18,
        opacity: 0,
        duration: 0.8,
        stagger: 0.08,
        ease: "power3.out",
      });
      gsap.fromTo(
        "[data-hero-image]",
        { clipPath: "inset(0 0 100% 0)", scale: 1.06 },
        {
          clipPath: "inset(0 0 0% 0)",
          scale: 1,
          duration: 1.25,
          ease: "power3.out",
        },
      );
      gsap.from("[data-hero-card]", {
        y: 24,
        opacity: 0,
        duration: 0.9,
        delay: 0.35,
        ease: "power3.out",
      });
    },
    { scope },
  );

  if (!isLoading && user) {
    return <Navigate to="/tickets" replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await signIn(email.trim(), password);
      const from = (location.state as LocationState | null)?.from;
      navigate(from && from.startsWith("/") ? from : "/tickets", { replace: true });
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Sign-in failed. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div ref={scope} className="relative min-h-screen w-full max-w-full overflow-x-hidden">
      <header className="container-page flex items-center justify-between py-6">
        <div className="flex items-center gap-2.5">
          <span className="grid size-7 place-items-center rounded-sm bg-accent font-mono text-[11px] font-semibold text-white">
            TD
          </span>
          <span className="font-display text-lg tracking-tight">TriageDesk</span>
        </div>
        <span className="font-mono text-[10px] uppercase tracking-[0.16em] text-muted dark:text-ash">
          Local-first triage
        </span>
      </header>

      <main className="container-page grid items-center gap-14 pb-20 pt-6 lg:min-h-[calc(100svh-7rem)] lg:grid-cols-12 lg:gap-8 lg:pb-24">
        <section className="relative z-10 lg:col-span-7">
          <h1
            data-enter
            className="display max-w-4xl text-[clamp(2.5rem,5vw,4.5rem)]"
          >
            Support, sorted{" "}
            <span
              aria-hidden="true"
              className="mx-1 inline-block h-8 w-16 rounded-full bg-cover bg-center align-middle contrast-125 grayscale md:h-11 md:w-24"
              style={{ backgroundImage: "url(/media/desk.jpg)" }}
            />
            before it burns.
          </h1>

          <p
            data-enter
            className="mt-7 max-w-lg text-base leading-7 text-muted dark:text-ash"
          >
            TriageDesk reads every incoming ticket, names the problem, explains the
            priority, finds the duplicate and hands it to the right agent — before
            anyone opens a queue.
          </p>

          <div
            data-enter
            className="mt-10 max-w-md border border-line bg-surface p-6 shadow-[6px_6px_0_0_#171612] dark:border-edge dark:bg-coal dark:shadow-[6px_6px_0_0_#F2EEE4] sm:p-7"
          >
            <h2 className="font-display text-2xl tracking-tight">Sign in to the desk</h2>
            <p className="mt-1.5 text-sm text-muted dark:text-ash">
              Use the credentials issued by your workspace admin.
            </p>

            <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
              <div>
                <label htmlFor="email" className="mb-1.5 block text-sm font-medium">
                  Email address
                </label>
                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  autoFocus
                  required
                  className="input"
                  placeholder="you@company.com"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                />
              </div>
              <div>
                <label htmlFor="password" className="mb-1.5 block text-sm font-medium">
                  Password
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  className="input"
                  placeholder="Your password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </div>

              {error ? (
                <div className="flex items-start gap-2">
                  <WarningCircle
                    size={17}
                    className="mt-2.5 shrink-0 text-red-700 dark:text-red-400"
                    aria-hidden="true"
                  />
                  <div className="flex-1">
                    <InlineError message={error} />
                  </div>
                </div>
              ) : null}

              <button type="submit" className="btn-primary w-full" disabled={busy}>
                {busy ? <Spinner /> : null}
                {busy ? "Signing in" : "Sign in"}
                {!busy ? <ArrowRight size={16} aria-hidden="true" /> : null}
              </button>
            </form>

            <p className="mt-5 border-t border-line pt-4 text-xs leading-5 text-muted dark:border-edge dark:text-ash">
              The session lives in this browser tab and ends when you close it. Ask your
              admin for a password reset if you are locked out.
            </p>
          </div>
        </section>

        <aside className="relative lg:col-span-5 lg:-mr-10 lg:pl-6">
          <div className="relative overflow-hidden rounded-sm border border-line bg-ink dark:border-edge">
            <div data-hero-image className="h-[320px] sm:h-[420px] lg:h-[min(68vh,680px)]">
              <img
                src="/media/desk.jpg"
                alt="Layered support forms, a metal ruler and a burnt-orange tab on a dark desk"
                className="h-full w-full object-cover opacity-90 contrast-110 grayscale-[25%]"
              />
            </div>
            <div
              className="pointer-events-none absolute inset-0 bg-gradient-to-t from-graphite/75 via-graphite/10 to-transparent"
              aria-hidden="true"
            />
          </div>

          <div
            data-hero-card
            className="relative -mt-10 ml-4 mr-4 border border-line bg-surface p-5 dark:border-edge dark:bg-coal sm:ml-8 sm:mr-8 sm:p-6 lg:-ml-14 lg:mr-0"
          >
            <p className="font-display text-xl leading-snug tracking-tight md:text-2xl">
              Every ticket arrives with a category, a reason, a priority and an owner.
            </p>
            <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.16em] text-muted dark:text-ash">
              Explainable by default
            </p>
          </div>
        </aside>
      </main>

      <footer className="container-page border-t border-line py-5 dark:border-edge">
        <p className="flex flex-wrap justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
          <span>TriageDesk</span>
          <span>No external AI · no paid APIs · runs on your machine</span>
        </p>
      </footer>
    </div>
  );
}
