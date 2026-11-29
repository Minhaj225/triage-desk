import { expect, test } from "@playwright/test";

const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;
const seededSubject = "Charged twice for the March invoice";

test.describe("triage desk", () => {
  test.skip(!email || !password, "Set E2E_EMAIL and E2E_PASSWORD to run the browser flow.");

  test("login, open a seeded ticket, override its category and see the event", async ({
    page,
  }) => {
    await page.goto("/login");
    await page.getByLabel("Email address").fill(email ?? "");
    await page.getByLabel("Password").fill(password ?? "");
    await page.getByRole("button", { name: "Sign in" }).click();

    await expect(page).toHaveURL(/\/tickets$/);
    await expect(page.getByRole("heading", { name: "The queue." })).toBeVisible();

    await page.getByLabel("Search subject").fill(seededSubject);
    const ticketLink = page.getByRole("link", { name: seededSubject }).first();
    await expect(ticketLink).toBeVisible();
    await ticketLink.click();

    await expect(page.getByRole("heading", { name: seededSubject })).toBeVisible();

    const categoryChip = page.getByTestId("ticket-category");
    const currentCategory = (await categoryChip.innerText()).trim().toLowerCase();
    const targetCategory = currentCategory === "billing" ? "refund" : "billing";
    const targetLabel = targetCategory === "billing" ? "Billing" : "Refund";

    await page.getByRole("button", { name: "Override model output" }).click();
    const dialog = page.getByRole("dialog", { name: "Override the model" });
    await expect(dialog).toBeVisible();
    await dialog.getByLabel("Category").selectOption(targetCategory);
    await dialog.getByRole("button", { name: "Confirm override" }).click();

    await expect(dialog).toBeHidden();
    await expect(categoryChip).toHaveText(targetLabel);
    await expect(page.getByTestId("timeline")).toContainText("Category overridden");
  });
});
