/* Optional UI integration check. Start `deploylens serve` before running. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");

(async () => {
  const browser = await chromium.launch({ headless: true });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1050 },
  });
  const base = process.env.DEPLOYLENS_TEST_URL || "http://127.0.0.1:8000";
  const failures = [];
  const incidentIds = [];
  page.on("pageerror", (error) => failures.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") failures.push(message.text());
  });
  const output = path.join(__dirname, "..", "test-results");
  fs.mkdirSync(output, { recursive: true });
  const createAndWait = async (action) => {
    const responsePromise = page.waitForResponse(
      (response) =>
        response.url().endsWith("/api/incidents") &&
        response.request().method() === "POST",
    );
    await action();
    const response = await responsePromise;
    assert.equal(response.status(), 201);
    const incident = await response.json();
    incidentIds.push(incident.id);
    await page.locator("#busy").waitFor({ state: "hidden" });
    return incident;
  };
  try {
    await page.goto(base);
    await page.locator(".sample").first().waitFor();
    assert.equal(await page.locator(".sample").count(), 6);
    await page.screenshot({
      path: path.join(output, "desktop-home.png"),
      fullPage: true,
    });
    const first = await createAndWait(() =>
      page
        .locator(".sample")
        .filter({ hasText: "Out-of-memory restart" })
        .click(),
    );
    assert.equal(first.findings.length, 2);
    await page
      .locator(".finding")
      .filter({ hasText: "Container terminated: out of memory" })
      .locator("summary")
      .click();
    assert.ok(
      await page
        .locator("#findings")
        .textContent()
        .then((text) => text.includes("128Mi")),
    );
    await page.screenshot({
      path: path.join(output, "desktop-report.png"),
      fullPage: true,
    });
    await page.locator("#severity-filter").selectOption("warning");
    assert.ok(
      (await page.locator("#findings").textContent()).includes(
        "No findings match",
      ),
    );
    await page.locator("#severity-filter").selectOption("all");
    await page.getByRole("tab", { name: "Timeline" }).click();
    assert.ok((await page.locator(".timeline-item").count()) >= 3);
    await page.getByRole("tab", { name: "Sources" }).click();
    assert.equal(await page.locator(".source-card").count(), 4);
    await page.getByRole("tab", { name: "Sources" }).press("ArrowRight");
    assert.equal(
      await page.locator("#findings-tab").getAttribute("aria-selected"),
      "true",
    );
    const downloadPromise = page.waitForEvent("download");
    await page.locator("#export-md").click();
    const download = await downloadPromise;
    assert.match(download.suggestedFilename(), /^deploylens-.*\.md$/);
    const report = await page.request.get(
      `${base}/api/incidents/${first.id}/report.md`,
    );
    assert.ok((await report.text()).includes("OOMKilled"));
    await page.locator("#new-investigation").click();
    const sample = JSON.parse(
      fs.readFileSync(
        path.join(
          __dirname,
          "..",
          "src",
          "deploylens",
          "samples",
          "03-probes.json",
        ),
      ),
    );
    await page.locator("#file-input").setInputFiles(
      sample.files.map((file) => ({
        name: file.name,
        mimeType: "application/json",
        buffer: Buffer.from(file.content),
      })),
    );
    assert.equal(await page.locator(".file-row").count(), 2);
    await page.locator("#incident-title").fill("Uploaded probe investigation");
    const uploaded = await createAndWait(() =>
      page.locator("#analyze-button").click(),
    );
    assert.equal(uploaded.findings[0].rule, "probe");
    await page.reload();
    await page.locator(".history-item").first().waitFor();
    await page
      .locator(".history-item")
      .filter({ hasText: "Uploaded probe investigation" })
      .first()
      .click();
    await page.locator("#busy").waitFor({ state: "hidden" });
    assert.equal(
      await page.locator("#result-title").textContent(),
      "Uploaded probe investigation",
    );
    await page.setViewportSize({ width: 390, height: 844 });
    await page.locator("#mobile-history").selectOption(first.id);
    await page.locator("#busy").waitFor({ state: "hidden" });
    assert.equal(
      await page.locator("#result-title").textContent(),
      "Out-of-memory restart",
    );
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    );
    await page.screenshot({
      path: path.join(output, "mobile-report.png"),
      fullPage: true,
    });
    assert.deepEqual(failures, []);
    console.log(
      "PASS: samples, evidence, filters, tabs, exports, uploads, saved history, mobile layout, no browser errors.",
    );
  } finally {
    for (const id of incidentIds)
      await page.request.delete(`${base}/api/incidents/${id}`);
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
