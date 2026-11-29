import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PriorityBadge } from "../PriorityBadge";

describe("PriorityBadge", () => {
  it("always names the priority in text, not only colour", () => {
    render(<PriorityBadge priority="p1" />);

    expect(screen.getByText("P1 Critical")).toBeInTheDocument();
  });

  it("renders a compact form for dense rows", () => {
    render(<PriorityBadge priority="p3" compact />);

    expect(screen.getByText("P3")).toBeInTheDocument();
  });

  it("explains an unranked ticket", () => {
    render(<PriorityBadge priority={null} />);

    expect(screen.getByText("Unranked")).toBeInTheDocument();
  });
});
