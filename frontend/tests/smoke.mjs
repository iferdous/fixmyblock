import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";

import { chromium } from "playwright-core";

const TESTS_DIR = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = path.resolve(TESTS_DIR, "..");

function parseArgs(argv) {
  const args = {
    url: null,
    expectMode: "demo",
    rounds: 1,
    output: null,
    port: 4173,
  };
  for (let i = 0; i < argv.length; i += 1) {
    const flag = argv[i];
    if (flag === "--url") args.url = argv[++i];
    else if (flag === "--expect-mode") args.expectMode = argv[++i];
    else if (flag === "--rounds") args.rounds = Number(argv[++i]);
    else if (flag === "--output") args.output = argv[++i];
    else if (flag === "--port") args.port = Number(argv[++i]);
  }
  return args;
}

function findChromeExecutable() {
  const candidates = [
    process.env.CHROME_PATH,
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  throw new Error("Could not find a Chrome or Chromium executable for Playwright smoke test.");
}

async function waitForHttp(url, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url);
      if (response.ok) return;
    } catch {
      // Wait for preview server to bind.
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

async function run() {
  const args = parseArgs(process.argv.slice(2));
  let server = null;
  let baseUrl = args.url;

  if (!baseUrl) {
    baseUrl = `http://localhost:${args.port}`;
    server = spawn(
      "npx",
      ["vite", "preview", "--host", "127.0.0.1", "--port", String(args.port), "--strictPort"],
      { cwd: FRONTEND_DIR, stdio: "pipe" },
    );
    await waitForHttp(baseUrl);
  }

  const executablePath = findChromeExecutable();
  const browser = await chromium.launch({
    executablePath,
    headless: true,
    args: ["--no-sandbox", "--enable-webgl", "--use-gl=angle", "--use-angle=swiftshader"],
  });

  try {
    const desktop = await browser.newPage({ viewport: { width: 1280, height: 860 } });
    const consoleErrors = [];
    desktop.on("pageerror", (err) => consoleErrors.push(err.message));

    const coldStart = performance.now();
    await desktop.goto(baseUrl, { waitUntil: "domcontentloaded" });
    await desktop.getByRole("heading", { name: "What is it?" }).waitFor({ timeout: 10000 });
    await desktop.getByRole("heading", { name: "Where does it go?" }).waitFor({ timeout: 10000 });
    await desktop.getByRole("heading", { name: "How long does it usually take?" }).waitFor({
      timeout: 10000,
    });
    const firstCardMs = performance.now() - coldStart;
    assert.ok(firstCardMs < 3000, `Expected first card under 3s, got ${firstCardMs.toFixed(1)} ms`);

    const expectedBadge =
      args.expectMode === "live" ? "Live API: connected" : "Saved demo only";
    await desktop.waitForFunction(
      (text) => {
        const badge = document.querySelector('[data-testid="api-status-badge"]');
        return badge && badge.textContent && badge.textContent.includes(text);
      },
      expectedBadge,
      { timeout: 10000 },
    );

    const badgeText = await desktop.getByTestId("api-status-badge").textContent();
    assert.ok(badgeText?.includes(expectedBadge), `Unexpected badge text: ${badgeText}`);

    // Measure clicking a demo photo end-to-end.
    const roundTimingsMs = [];
    const targetThumb = desktop.getByRole("button", { name: /Graffiti Removal/i });
    for (let r = 0; r < args.rounds; r += 1) {
      const resetThumb = desktop.getByRole("button", { name: /Pothole Repair/i });
      if (r > 0) {
        await resetThumb.click();
        await desktop.getByText(/Street Defect/).first().waitFor({ timeout: 10000 });
      }
      const start = performance.now();
      await targetThumb.click();
      await desktop
        .getByRole("radio", { name: /#1 Graffiti Removal/i })
        .waitFor({ timeout: 10000 });
      await desktop
        .getByRole("heading", { name: "Where does it go?" })
        .locator("..")
        .getByText("Community Life Improvement Program")
        .waitFor({ timeout: 10000 });
      await desktop
        .getByRole("heading", { name: "How long does it usually take?" })
        .locator("..")
        .getByText(/Graffiti Removal|Wait time unavailable/)
        .first()
        .waitFor({ timeout: 10000 });
      const elapsed = performance.now() - start;
      roundTimingsMs.push(Number(elapsed.toFixed(2)));
      assert.ok(elapsed < 10000, `Demo selection exceeded 10s target: ${elapsed.toFixed(1)} ms`);
    }

    // Verify 375 px mobile viewport keeps answer cards above the map.
    const mobile = await browser.newPage({ viewport: { width: 375, height: 812 } });
    await mobile.goto(baseUrl, { waitUntil: "domcontentloaded" });
    await mobile.getByRole("heading", { name: "What is it?" }).waitFor({ timeout: 10000 });
    const answerBox = await mobile.getByRole("heading", { name: "What is it?" }).boundingBox();
    const mapBox = await mobile.locator(".map-shell").boundingBox();
    assert.ok(answerBox && mapBox, "Missing mobile bounding boxes");
    assert.ok(
      answerBox.y < mapBox.y,
      `Expected mobile answer (${answerBox.y}) above map (${mapBox.y})`,
    );
    await mobile.close();

    assert.equal(consoleErrors.length, 0, `Page errors occurred: ${consoleErrors.join("; ")}`);

    const summary = {
      mode: args.expectMode,
      badge: badgeText?.trim(),
      first_card_ms: Number(firstCardMs.toFixed(2)),
      rounds: args.rounds,
      demo_click_ms: roundTimingsMs,
      mobile_answer_y: Math.round(answerBox.y),
      mobile_map_y: Math.round(mapBox.y),
    };

    if (args.output) {
      fs.mkdirSync(path.dirname(args.output), { recursive: true });
      fs.writeFileSync(args.output, JSON.stringify(summary, null, 2) + "\n", "utf8");
    }
    console.log(JSON.stringify(summary, null, 2));
  } finally {
    await browser.close();
    if (server) {
      server.kill("SIGTERM");
    }
  }
}

run().catch((error) => {
  console.error(error);
  process.exit(1);
});
