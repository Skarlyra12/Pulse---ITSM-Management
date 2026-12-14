import path from "node:path";

import { expect, test } from "@playwright/test";

const REPOSITORY = path.resolve(__dirname, "../../..");
const TINY_CSV = path.join(REPOSITORY, "datasets/synthetic/itsm-tiny/events.csv");
const MALFORMED_CSV = path.join(REPOSITORY, "apps/api/tests/fixtures/negative/malformed.csv");

// One import at a time: each test creates and removes its own data.
test.describe.configure({ mode: "serial" });

test("import a CSV through the UI, explore its events, then delete it", async ({ page }) => {
  const name = `e2e-tiny-${Date.now()}`;
  await page.goto("/import");

  await page.getByLabel("Event log (CSV, JSON or XES)").setInputFiles(TINY_CSV);
  await expect(page.getByRole("heading", { name: "2 · Detected structure" })).toBeVisible();
  await expect(page.getByText("CSV · 7 fields")).toBeVisible();
  // The suggested mapping is the starting point the user confirms.
  await expect(page.getByLabel("Case ID")).toHaveValue("case_id");
  await expect(page.getByLabel("Activity")).toHaveValue("activity");
  await expect(page.getByLabel("Timestamp", { exact: true })).toHaveValue("timestamp");

  await page.getByLabel("Dataset name").fill(name);
  await page.getByRole("button", { name: "Start import" }).click();

  await expect(page).toHaveURL(/\/ingestions\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("job-state")).toHaveText("Completed", { timeout: 30_000 });
  const report = page.getByRole("region", { name: "Quality report" });
  await expect(report.getByText("Accepted events", { exact: true }).locator("..")).toContainText("24");
  await expect(report.getByText("Rejected records", { exact: true }).locator("..")).toContainText("0");

  await page.getByRole("link", { name: "Explore events" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
  const events = page.getByRole("region", { name: "Events" });
  await expect(events.getByRole("row")).toHaveCount(25); // header + 24 events
  await expect(events).toContainText("24 shown · end of list");

  await events.getByLabel("Case ID").fill("INC-2");
  await events.getByRole("button", { name: "Show" }).click();
  await expect(events.getByRole("row")).toHaveCount(8); // header + 7 events

  await page.getByRole("button", { name: "Delete dataset" }).click();
  await expect(page.getByRole("group", { name: "Confirm deletion" })).toContainText(
    "This cannot be undone",
  );
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("region", { name: "Event logs" })).not.toContainText(name);
});

test("a strict import of malformed records fails with a traceable report", async ({ page }) => {
  await page.goto("/import");
  await page.getByLabel("Event log (CSV, JSON or XES)").setInputFiles(MALFORMED_CSV);
  await expect(page.getByRole("heading", { name: "3 · Field mapping" })).toBeVisible();
  await page.getByLabel("Dataset name").fill(`e2e-malformed-${Date.now()}`);
  await page.getByRole("button", { name: "Start import" }).click();

  await expect(page.getByTestId("job-state")).toHaveText("Failed", { timeout: 30_000 });
  await expect(page.getByRole("main").getByRole("alert")).toContainText("Import failed");
  await expect(page.getByRole("main").getByRole("alert")).toContainText("validation_failed");
  const report = page.getByRole("region", { name: "Quality report" });
  await expect(report.getByText("Rejected records", { exact: true }).locator("..")).toContainText("5");
  await expect(report).toContainText("Timestamp without a UTC offset");
  // Each rejection names its source record (data records counted from 1).
  await expect(report.getByRole("row", { name: /^2 case_id/ })).toBeVisible();
});

test("the browser-facing proxy cannot be steered outside /api/v1", async ({ request }) => {
  for (const path of [
    "/api/v1/%2e%2e/health/live", // normalised by Next.js before routing: never proxied
    "/api/v1/datasets%2F..%2F..%2Fhealth%2Flive", // one segment, re-escaped by the proxy
  ]) {
    const response = await request.get(path);
    expect([400, 404], path).toContain(response.status());
    expect(await response.text(), path).not.toContain('"alive"');
  }
});
