import { LockKey } from "@phosphor-icons/react";
import { Navigate, Outlet, useLocation, Link } from "react-router-dom";

import { PageLoader } from "../components/ui/State";
import { useAuth } from "./useAuth";

export function RequireAuth() {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) {
    return <PageLoader label="Restoring your session" />;
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  return <Outlet />;
}

export function RequireAdmin() {
  const { user } = useAuth();

  if (user?.role !== "admin") {
    return (
      <div className="container-page pt-16">
        <LockKey size={24} className="text-muted dark:text-ash" aria-hidden="true" />
        <h1 className="display mt-6 max-w-2xl text-4xl">This desk is admins only.</h1>
        <p className="mt-4 max-w-lg text-sm leading-6 text-muted dark:text-ash">
          Your agent account can work tickets and read the dashboard, but user and key
          management require an administrator.
        </p>
        <Link to="/tickets" className="btn-primary mt-8">
          Back to the queue
        </Link>
      </div>
    );
  }

  return <Outlet />;
}
