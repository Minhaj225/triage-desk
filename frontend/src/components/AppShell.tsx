import { ChartLineUp, Key, SignOut, Tray, UsersThree } from "@phosphor-icons/react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/useAuth";
import { cn } from "../lib/cn";
import { initials } from "../lib/format";

const workLinks = [
  { to: "/tickets", label: "Queue", icon: Tray },
  { to: "/dashboard", label: "Dashboard", icon: ChartLineUp },
];

const adminLinks = [
  { to: "/settings/api-keys", label: "API keys", icon: Key },
  { to: "/settings/users", label: "Users", icon: UsersThree },
];

function navClass({ isActive }: { isActive: boolean }): string {
  return cn(
    "relative flex items-center gap-3 rounded-sm px-3 py-2.5 text-sm transition-colors",
    isActive
      ? "bg-ink text-paper dark:bg-bone dark:text-ink"
      : "text-muted hover:bg-line/40 hover:text-ink dark:text-ash dark:hover:bg-edge/60 dark:hover:text-bone",
  );
}

export function AppShell() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const isAdmin = user?.role === "admin";
  const links = isAdmin ? [...workLinks, ...adminLinks] : workLinks;

  function handleSignOut() {
    signOut();
    navigate("/login", { replace: true });
  }

  return (
    <div className="min-h-screen lg:flex">
      <a
        href="#main"
        className="sr-only z-[60] rounded-sm bg-ink px-4 py-2 text-paper focus:not-sr-only focus:fixed focus:left-4 focus:top-4"
      >
        Skip to content
      </a>

      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-surface/60 px-4 py-6 backdrop-blur dark:border-edge dark:bg-coal/50 lg:flex">
        <div className="px-3">
          <NavLink to="/tickets" className="inline-flex items-center gap-2.5">
            <span className="grid size-7 place-items-center rounded-sm bg-accent font-mono text-[11px] font-semibold text-white">
              TD
            </span>
            <span className="font-display text-lg tracking-tight">TriageDesk</span>
          </NavLink>
          <p className="mt-3 font-mono text-[10px] uppercase tracking-[0.16em] text-muted dark:text-ash">
            Support operations
          </p>
        </div>

        <nav aria-label="Primary" className="mt-10 space-y-1">
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} end={to === "/tickets"} className={navClass}>
              <Icon size={17} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto border-t border-line pt-5 dark:border-edge">
          <div className="flex items-center gap-3 px-2">
            <span className="grid size-9 shrink-0 place-items-center rounded-full border border-line bg-paper font-mono text-[11px] dark:border-edge dark:bg-graphite">
              {user ? initials(user.display_name) : "?"}
            </span>
            <div className="min-w-0">
              <p className="truncate text-sm text-ink dark:text-bone">{user?.display_name}</p>
              <p className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted dark:text-ash">
                {user?.role}
              </p>
            </div>
          </div>
          <button type="button" onClick={handleSignOut} className="btn-quiet mt-3 w-full justify-start">
            <SignOut size={16} />
            Sign out
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 border-b border-line bg-paper/90 backdrop-blur dark:border-edge dark:bg-graphite/90 lg:hidden">
          <div className="flex items-center justify-between px-5 py-3">
            <NavLink to="/tickets" className="flex items-center gap-2">
              <span className="grid size-6 place-items-center rounded-sm bg-accent font-mono text-[10px] font-semibold text-white">
                TD
              </span>
              <span className="font-display text-base tracking-tight">TriageDesk</span>
            </NavLink>
            <div className="flex items-center gap-1">
              <span className="font-mono text-[10px] uppercase tracking-[0.12em] text-muted dark:text-ash">
                {user?.role}
              </span>
              <button
                type="button"
                onClick={handleSignOut}
                className="btn-quiet size-9 p-0"
                aria-label="Sign out"
              >
                <SignOut size={17} />
              </button>
            </div>
          </div>
          <nav
            aria-label="Primary"
            className="no-scrollbar flex gap-1 overflow-x-auto border-t border-line px-3 py-2 dark:border-edge"
          >
            {links.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === "/tickets"}
                className={({ isActive }) =>
                  cn(
                    "flex shrink-0 items-center gap-2 rounded-sm px-3 py-1.5 text-xs",
                    isActive
                      ? "bg-ink text-paper dark:bg-bone dark:text-ink"
                      : "text-muted dark:text-ash",
                  )
                }
              >
                <Icon size={14} aria-hidden="true" />
                {label}
              </NavLink>
            ))}
          </nav>
        </header>

        <main id="main" className="min-w-0 flex-1 pb-20">
          <Outlet />
          <footer className="container-page mt-24 border-t border-line pt-5 dark:border-edge">
            <p className="flex flex-wrap justify-between gap-2 font-mono text-[10px] uppercase tracking-[0.14em] text-muted dark:text-ash">
              <span>TriageDesk</span>
              <span>Local-first triage · no external AI required</span>
            </p>
          </footer>
        </main>
      </div>
    </div>
  );
}
