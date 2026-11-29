import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SlaCountdown } from "../SlaCountdown";

const NOW = new Date("2026-03-01T12:00:00Z");

describe("SlaCountdown", () => {
  it("shows the remaining time before the deadline", () => {
    render(
      <SlaCountdown
        dueAt="2026-03-01T14:00:00Z"
        status="assigned"
        breachedAt={null}
        now={NOW}
      />,
    );

    expect(screen.getByText("2h 00m left")).toBeInTheDocument();
  });

  it("shows overdue time when the clock has passed", () => {
    render(
      <SlaCountdown
        dueAt="2026-03-01T11:00:00Z"
        status="assigned"
        breachedAt={null}
        now={NOW}
      />,
    );

    expect(screen.getByText("Overdue 1h 00m")).toBeInTheDocument();
  });

  it("reports a met or breached SLA for finished work", () => {
    const { rerender } = render(
      <SlaCountdown
        dueAt="2026-03-01T14:00:00Z"
        status="resolved"
        breachedAt={null}
        now={NOW}
      />,
    );
    expect(screen.getByText("SLA met")).toBeInTheDocument();

    rerender(
      <SlaCountdown
        dueAt="2026-03-01T11:00:00Z"
        status="closed"
        breachedAt="2026-03-01T11:01:00Z"
        now={NOW}
      />,
    );
    expect(screen.getByText("SLA breached")).toBeInTheDocument();
  });

  it("handles tickets without an SLA clock", () => {
    render(
      <SlaCountdown dueAt={null} status="pending" breachedAt={null} now={NOW} />,
    );

    expect(screen.getByText("No SLA")).toBeInTheDocument();
  });
});
