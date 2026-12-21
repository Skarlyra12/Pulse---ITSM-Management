import path from "node:path";

import { expect, test } from "@playwright/test";

const REPOSITORY = path.resolve(__dirname, "../../..");
const TINY_CSV = path.join(REPOSITORY, "datasets/synthetic/itsm-tiny/events.csv");
const MALFORMED_CSV = path.join(REPOSITORY, "apps/api/tests/fixtures/negative/malformed.csv");
const ONBOARDING_XES = path.join(REPOSITORY, "datasets/synthetic/onboarding-small/events.xes");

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
  // Normalised by Next.js before routing, so the proxy never sees it.
  const dotted = await request.get("/api/v1/%2e%2e/health/live");
  expect(dotted.status()).toBe(404);
  expect(await dotted.text()).not.toContain('"alive"');
  // A separator hidden inside one segment is refused by the proxy itself.
  const hidden = await request.get("/api/v1/datasets%2F..%2F..%2Fhealth%2Flive");
  expect(hidden.status()).toBe(400);
});

test("another site cannot make the browser upload through the proxy", async ({ request }) => {
  const response = await request.post("/api/v1/ingestions/preview", {
    headers: { origin: "https://evil.example" },
    multipart: { file: { name: "x.csv", mimeType: "text/csv", buffer: Buffer.from("a,b\n") } },
  });

  expect(response.status()).toBe(403);
});

test("an XES import works through the UI", async ({ page }) => {
  const name = `e2e-xes-${Date.now()}`;
  await page.goto("/import");
  await page.getByLabel("Event log (CSV, JSON or XES)").setInputFiles(ONBOARDING_XES);
  await expect(page.getByText(/^XES · /)).toBeVisible();
  await expect(page.getByLabel("Case ID")).toHaveValue("case:concept:name");
  await page.getByLabel("Dataset name").fill(name);
  await page.getByRole("button", { name: "Start import" }).click();

  await expect(page.getByTestId("job-state")).toHaveText("Completed", { timeout: 30_000 });
  const report = page.getByRole("region", { name: "Quality report" });
  await expect(report.getByText("Accepted events", { exact: true }).locator("..")).toContainText(
    "812",
  );

  // Leave the stack as found: each run used to add one e2e-xes dataset (TB-16).
  await page.getByRole("link", { name: "Explore events" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
  await page.getByRole("button", { name: "Delete dataset" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("region", { name: "Event logs" })).not.toContainText(name);
});

test("at a narrow width the events table scrolls and the keyboard can reach it (TB-20)", async ({
  page,
}) => {
  const name = `e2e-narrow-${Date.now()}`;
  await page.goto("/import");
  await page.getByLabel("Event log (CSV, JSON or XES)").setInputFiles(TINY_CSV);
  await expect(page.getByRole("heading", { name: "3 · Field mapping" })).toBeVisible();
  await page.getByLabel("Dataset name").fill(name);
  await page.getByRole("button", { name: "Start import" }).click();
  await expect(page.getByTestId("job-state")).toHaveText("Completed", { timeout: 30_000 });
  await page.getByRole("link", { name: "Explore events" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);

  await page.setViewportSize({ width: 320, height: 800 });
  const rows = page.getByRole("region", { name: "Event rows" });
  await expect(rows).toHaveAttribute("tabindex", "0");
  await rows.focus();
  await expect(rows).toBeFocused();

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "Delete dataset" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole("region", { name: "Event logs" })).not.toContainText(name);
});

test("a malformed dataset address is a not-found page, not an outage", async ({ page }) => {
  const response = await page.goto("/datasets/not-a-uuid");

  expect(response?.status()).toBe(404);
});
