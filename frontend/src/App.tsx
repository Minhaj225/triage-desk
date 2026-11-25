import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { PlaceholderPage } from "./pages/PlaceholderPage";

const routes = [
  { path: "/login", title: "Sign in", description: "Email and password authentication." },
  {
    path: "/tickets",
    title: "Ticket queue",
    description: "Filters, priority badges, SLA countdown and pagination.",
  },
  {
    path: "/tickets/:id",
    title: "Ticket detail",
    description: "Classification scores, reasons, duplicates, timeline and actions.",
  },
  {
    path: "/dashboard",
    title: "Dashboard",
    description: "KPI cards and ticket volume charts.",
  },
  {
    path: "/settings/api-keys",
    title: "API keys",
    description: "Create, view prefixes and revoke integration keys.",
  },
  {
    path: "/settings/users",
    title: "Users",
    description: "Manage agents, roles and skills.",
  },
];

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        {routes.map((route) => (
          <Route
            key={route.path}
            path={route.path}
            element={<PlaceholderPage title={route.title} description={route.description} />}
          />
        ))}
        <Route path="*" element={<Navigate to="/tickets" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
