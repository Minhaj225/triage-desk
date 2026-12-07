import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { chromium } from "@playwright/test";

const baseURL = process.env.E2E_BASE_URL ?? "http://localhost:8080";
const email = process.env.E2E_EMAIL;
const password = process.env.E2E_PASSWORD;
const seedOutputPath = process.env.DEMO_SEED_OUTPUT;
const chaosOutputPath = process.env.DEMO_CHAOS_OUTPUT;
const outputDir = path.resolve(process.cwd(), "../docs");
const outputFile = path.join(outputDir, "demo.mp4");

if (!email || !password) {
  console.error("Set E2E_EMAIL and E2E_PASSWORD to record the demo.");
  process.exit(1);
}
if (!seedOutputPath || !chaosOutputPath) {
  console.error("Set DEMO_SEED_OUTPUT and DEMO_CHAOS_OUTPUT to captured text files.");
  process.exit(1);
}

const seedOutput = readFileSync(seedOutputPath, "utf8").trim();
const chaosOutput = readFileSync(chaosOutputPath, "utf8").trim();
mkdirSync(outputDir, { recursive: true });
const workDir = mkdtempSync(path.join(tmpdir(), "triagedesk-video-"));
const escapeHtml = (value) =>
  value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");

const terminalPage = (title, command, output, note) => `<!doctype html>
<html><head><meta charset="utf-8"><style>
  :root { color-scheme: dark; }
  html, body { margin: 0; height: 100%; background: #0b0d10; color: #d7e0e8;
    font: 18px/1.55 "Geist Mono", ui-monospace, SFMono-Regular, Menlo, monospace; }
  body { display: flex; align-items: center; justify-content: center; }
  main { width: min(1120px, 90vw); padding: 42px 48px; border: 1px solid #29323b;
    border-radius: 14px; background: #10151a; box-shadow: 0 30px 80px #0008; }
  h1 { margin: 0 0 24px; color: #f3f7fa; font: 600 30px/1.2 Outfit, system-ui, sans-serif; }
  .cmd { color: #8dd6b0; margin-bottom: 18px; }
  .cmd b { color: #f0c674; font-weight: 500; }
  pre { margin: 0; white-space: pre-wrap; font: inherit; color: #c7d2dc; }
  .note { margin-top: 26px; color: #718191; font-size: 15px; }
  .bar { display: flex; gap: 8px; margin-bottom: 28px; }
  .dot { width: 12px; height: 12px; border-radius: 50%; background: #3d4a56; }
  .dot:nth-child(1) { background: #e06565; } .dot:nth-child(2) { background: #e3b341; }
  .dot:nth-child(3) { background: #62b58a; }
</style></head><body><main>
  <div class="bar"><span class="dot"></span><span class="dot"></span><span class="dot"></span></div>
  <h1>${escapeHtml(title)}</h1>
  <div class="cmd"><b>$</b> ${escapeHtml(command)}</div>
  <pre>${escapeHtml(output)}</pre>
  <div class="note">${escapeHtml(note)}</div>
</main></body></html>`;

const titlePage = (title, subtitle, footer) => `<!doctype html>
<html><head><meta charset="utf-8"><style>
  :root { color-scheme: dark; }
  html, body { margin: 0; height: 100%; background: #0b0d10; color: #e8eef3;
    font-family: Outfit, system-ui, sans-serif; }
  body { display: flex; align-items: center; justify-content: center; }
  main { width: min(1000px, 88vw); }
  .kicker { color: #8dd6b0; font: 600 16px/1 ui-monospace, monospace;
    letter-spacing: .16em; text-transform: uppercase; }
  h1 { font-size: 76px; line-height: .98; letter-spacing: -.04em; margin: 28px 0 24px; }
  p { color: #9cacb9; font-size: 25px; line-height: 1.4; max-width: 760px; }
  footer { margin-top: 64px; color: #718191; font: 17px/1.5 ui-monospace, monospace; }
  .rule { width: 96px; height: 3px; background: #8dd6b0; margin-top: 36px; }
</style></head><body><main>
  <div class="kicker">TriageDesk · local demo</div>
  <h1>${title}</h1>
  <p>${subtitle}</p>
  <div class="rule"></div>
  <footer>${footer}</footer>
</main></body></html>`;

const browser = await chromium.launch({ channel: process.env.E2E_CHANNEL ?? "chrome" });
const context = await browser.newContext({
  viewport: { width: 1280, height: 720 },
  recordVideo: { dir: workDir, size: { width: 1280, height: 720 } },
});
const page = await context.newPage();
const pause = (ms) => page.waitForTimeout(ms);

try {
  await page.setContent(
    titlePage(
      "Triage every ticket.<br>Keep the proof.",
      "An async support-ticket triage service: classify, prioritise, deduplicate and route — with crash recovery you can measure.",
      "seed → dashboard → override → chaos test",
    ),
  );
  await pause(10_000);

  await page.setContent(
    terminalPage(
      "1 · Seed through the real API",
      "make demo DEMO_COUNT=30",
      seedOutput,
      "Captured from the running Compose stack on this machine.",
    ),
  );
  await pause(25_000);

  await page.goto(`${baseURL}/login`, { waitUntil: "networkidle" });
  await pause(3_000);
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(password);
  await pause(2_000);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL(/\/tickets$/);
  await pause(8_000);

  await page.getByLabel("Search subject").fill("Charged twice for the March invoice");
  const ticket = page.getByRole("link", { name: "Charged twice for the March invoice" }).first();
  await ticket.waitFor();
  await pause(4_000);
  await ticket.click();
  await page.getByRole("heading", { name: "Charged twice for the March invoice" }).waitFor();
  await pause(10_000);

  await page.getByRole("button", { name: "Override model output" }).click();
  const dialog = page.getByRole("dialog", { name: "Override the model" });
  await dialog.waitFor();
  await pause(4_000);
  const categoryChip = page.getByTestId("ticket-category");
  const current = (await categoryChip.innerText()).trim().toLowerCase();
  const target = current === "billing" ? "refund" : "billing";
  await dialog.getByLabel("Category").selectOption(target);
  await pause(3_000);
  await dialog.getByRole("button", { name: "Confirm override" }).click();
  await dialog.waitFor({ state: "hidden" });
  await pause(6_000);

  await page.goto(`${baseURL}/dashboard`, { waitUntil: "networkidle" });
  await pause(12_000);

  await page.setContent(
    terminalPage(
      "2 · Kill the worker mid-run",
      "make chaos CHAOS_ARGS=\"--runs 1 --count 200\"",
      chaosOutput,
      "Recorded from the Phase 8 verification run; the full acceptance history is in docs/reliability.md.",
    ),
  );
  await pause(28_000);

  await page.setContent(
    titlePage(
      "Outcomes, not adjectives.",
      "3,035 tickets/min with two workers. Ingest p95 320 ms. Submit→triaged p95 4.43 s. Two 200-ticket crash runs: zero lost and zero duplicate triage events.",
      "Run it locally: cp .env.example .env && make up && make demo",
    ),
  );
  await pause(10_000);
} finally {
  const video = page.video();
  await context.close();
  await browser.close();
  if (!video) {
    throw new Error("Playwright did not produce a video");
  }
  const source = await video.path();
  execFileSync(
    "ffmpeg",
    [
      "-y",
      "-i",
      source,
      "-c:v",
      "libx264",
      "-preset",
      "slow",
      "-crf",
      "28",
      "-pix_fmt",
      "yuv420p",
      "-movflags",
      "+faststart",
      "-an",
      outputFile,
    ],
    { stdio: "inherit" },
  );
  rmSync(workDir, { recursive: true, force: true });
  console.log(`wrote ${outputFile}`);
}
