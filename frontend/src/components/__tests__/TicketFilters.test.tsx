import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { TicketFilters } from "../TicketFilters";

const users = [
  { id: "u1", display_name: "Ava Okafor", role: "agent" as const, skills: ["billing"] },
  { id: "u2", display_name: "Sam Lee", role: "admin" as const, skills: [] },
];

function setup(overrides: Partial<Parameters<typeof TicketFilters>[0]> = {}) {
  const onChange = vi.fn();
  const onClear = vi.fn();
  const onSearchChange = vi.fn();
  render(
    <TicketFilters
      filters={{}}
      search=""
      onSearchChange={onSearchChange}
      onChange={onChange}
      onClear={onClear}
      users={users}
      currentUserId="u1"
      {...overrides}
    />,
  );
  return { onChange, onClear, onSearchChange };
}

describe("TicketFilters", () => {
  it("sends the selected status and clears it back to all", async () => {
    const user = userEvent.setup();
    const { onChange } = setup();

    await user.selectOptions(screen.getByLabelText("Status"), "assigned");
    expect(onChange).toHaveBeenCalledWith({ status: "assigned" });

    await user.selectOptions(screen.getByLabelText("Status"), "");
    expect(onChange).toHaveBeenLastCalledWith({ status: undefined });
  });

  it("sends priority, category and assignee changes", async () => {
    const user = userEvent.setup();
    const { onChange } = setup();

    await user.selectOptions(screen.getByLabelText("Priority"), "p1");
    await user.selectOptions(screen.getByLabelText("Category"), "outage");
    await user.selectOptions(screen.getByLabelText("Owner"), "u2");

    expect(onChange).toHaveBeenNthCalledWith(1, { priority: "p1" });
    expect(onChange).toHaveBeenNthCalledWith(2, { category: "outage" });
    expect(onChange).toHaveBeenNthCalledWith(3, { assignee_id: "u2" });
  });

  it("toggles my tickets against the current user", async () => {
    const user = userEvent.setup();
    const { onChange } = setup();

    const toggle = screen.getByRole("button", { name: "My tickets" });
    await user.click(toggle);
    expect(onChange).toHaveBeenCalledWith({ assignee_id: "u1" });

    const { onChange: secondChange } = setup({
      filters: { assignee_id: "u1" },
    });
    await user.click(screen.getAllByRole("button", { name: "My tickets" })[1]);
    expect(secondChange).toHaveBeenCalledWith({ assignee_id: undefined });
  });

  it("edits the subject search and clears every filter", async () => {
    const user = userEvent.setup();
    const { onChange, onClear, onSearchChange } = setup({
      filters: { q: "invoice" },
      search: "invoice",
    });

    await user.type(screen.getByLabelText("Search subject"), "!");
    expect(onSearchChange).toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "Clear" }));
    expect(onClear).toHaveBeenCalledTimes(1);
    expect(onChange).not.toHaveBeenCalled();
  });
});
