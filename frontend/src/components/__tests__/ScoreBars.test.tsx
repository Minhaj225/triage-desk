import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ScoreBars } from "../ScoreBars";

describe("ScoreBars", () => {
  it("orders the top three scores and marks the chosen category", () => {
    render(
      <ScoreBars
        scores={{ billing: 0.42, refund: 0.31, other: 0.18, how_to: 0.09 }}
        selected="billing"
        confidence={0.42}
      />,
    );

    const rows = screen.getAllByRole("progressbar");
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveAccessibleName("Billing confidence");
    expect(rows[1]).toHaveAccessibleName("Refund confidence");
    expect(rows[2]).toHaveAccessibleName("Other confidence");
    expect(screen.getByText("chosen")).toBeInTheDocument();
    expect(screen.queryByText("How-to")).not.toBeInTheDocument();
  });

  it("flags low confidence with the review explanation", () => {
    render(
      <ScoreBars
        scores={{ other: 0.35, billing: 0.3, refund: 0.2 }}
        selected="other"
        confidence={0.35}
        threshold={0.39}
      />,
    );

    expect(screen.getByText(/below the 39% review threshold/i)).toBeInTheDocument();
    expect(screen.getAllByText("Other").length).toBeGreaterThan(0);
  });

  it("handles a ticket without classifier scores", () => {
    render(<ScoreBars scores={null} />);

    expect(screen.getByText(/no classifier scores/i)).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("renders scores as accessible values", () => {
    render(<ScoreBars scores={{ billing: 0.9 }} selected="billing" confidence={0.9} />);

    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "90");
  });
});
