import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { chromium } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:8080";
const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;
const outputDir = path.resolve(process.cwd(), "../docs/screenshots");
const subject = "Charged twice for the March invoice";

if (!email || !password) {
  console.error("Set E2E_EMAIL and E2E_PASSWORD to capture the demo.");
  process.exit(1);
}

mkdirSync(outputDir, { recursive: true });
const demoDir = mkdtempSync(path.join(tmpdir(), "triagedesk-demo-"));
const shot = (page, name, fullPage = false, dir = outputDir) =>
  page.screenshot({ path: path.join(dir, name), fullPage });

const browser = await chromium.launch({ channel: "chrome" });
const context = await browser.newContext({
  viewport: { width: 1440, height: 1000 },
  deviceScaleFactor: 1,
  colorScheme: "light",
});
const page = await context.newPage();

try {
  await page.goto(`${baseURL}/login`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1200);
  await shot(page, "login.png");

  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/tickets$/);
  await page.waitForTimeout(800);
  await shot(page, "queue-light.png");

  await page.getByLabel("Search subject").fill(subject);
  const ticket = page.getByRole("link", { name: subject }).first();
  await ticket.waitFor();
  await ticket.click();
  await page.getByRole("heading", { name: subject }).waitFor();
  await page.waitForTimeout(600);
  await shot(page, "ticket-detail.png", true);
  await shot(page, "demo-ticket.png", false, demoDir);

  await page.getByRole("button", { name: "Override model output" }).click();
  await page.getByRole("dialog").waitFor();
  await page.waitForTimeout(300);
  await shot(page, "override-modal.png");
  await page.getByRole("dialog").getByRole("button", { name: "Cancel" }).click();

  await page.goto(`${baseURL}/dashboard`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await shot(page, "dashboard-light.png");
  await shot(page, "demo-dashboard.png", false, demoDir);
  await page.evaluate(() => window.scrollTo(0, 780));
  await page.waitForTimeout(900);
  await shot(page, "dashboard-charts.png");
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.waitForTimeout(900);
  await shot(page, "dashboard-closing.png");

  await page.goto(`${baseURL}/settings/api-keys`, { waitUntil: "networkidle" });
  await page.waitForTimeout(500);
  await shot(page, "api-keys.png");

  await page.goto(`${baseURL}/settings/users`, { waitUntil: "networkidle" });
  await page.waitForTimeout(500);
  await shot(page, "users.png");

  await page.emulateMedia({ colorScheme: "dark" });
  await page.goto(`${baseURL}/tickets`, { waitUntil: "networkidle" });
  await page.waitForTimeout(800);
  await shot(page, "queue-dark.png");
  await page.goto(`${baseURL}/dashboard`, { waitUntil: "networkidle" });
  await page.waitForTimeout(1000);
  await shot(page, "dashboard-dark.png");
  await page.evaluate(() => window.scrollTo(0, 780));
  await page.waitForTimeout(900);
  await shot(page, "dashboard-dark-charts.png");
  await page.emulateMedia({ colorScheme: "light" });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${baseURL}/tickets`, { waitUntil: "networkidle" });
  await page.waitForTimeout(700);
  await shot(page, "queue-mobile.png");
  await page.setViewportSize({ width: 1440, height: 1000 });

  const frames = [
    path.join(outputDir, "login.png"),
    path.join(outputDir, "queue-light.png"),
    path.join(demoDir, "demo-ticket.png"),
    path.join(outputDir, "override-modal.png"),
    path.join(demoDir, "demo-dashboard.png"),
  ];
  const listFile = path.join(tmpdir(), "triagedesk-gif-frames.txt");
  writeFileSync(
    listFile,
    frames.map((frame) => `file '${frame}'\nduration 2`).join("\n") + "\n" + `file '${frames[frames.length - 1]}'`,
  );

  try {
    execFileSync(
      "ffmpeg",
      [
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        listFile,
        "-vf",
        "scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer",
        "-loop",
        "0",
        path.join(outputDir, "demo.gif"),
      ],
      { stdio: "pipe" },
    );
    console.log("wrote docs/screenshots/demo.gif");
  } catch (error) {
    console.warn("ffmpeg could not build the GIF:", error.message);
  }

  console.log(`screenshots written to ${outputDir}`);
} finally {
  await browser.close();
}
