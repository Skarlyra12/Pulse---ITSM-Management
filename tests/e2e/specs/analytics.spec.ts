import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

import { analyse, discover, importCsv, removeDataset, sample } from "../support/models";

// Order-to-Cash (100 cases, 736 events): "Pick goods" has start and complete events, so
// processing and waiting times exist; every other activity records completions only.
test.describe.configure({ mode: "serial" });

const DESKTOP = { width: 1440, height: 900 };
const MOBILE = { width: 390, height: 844 };
const SCREENSHOTS = process.env.PULSE_E2E_SCREENSHOTS;
const MAPPING = { case_id: "case_id", activity: "activity", timestamp: "timestamp", lifecycle: "lifecycle", resource: "resource" };

let datasetId = "";
let modelId = "";
let resultId = "";

test.beforeAll(async ({ request }) => {
  datasetId = await importCsv(request, `e2e-analytics-${Date.now()}`, sample("o2c-small/events.csv"), MAPPING);
  modelId = await discover(request, datasetId, "activity_lifecycle");
});

test.afterAll(async ({ request }) => {
  if (datasetId) await removeDataset(request, datasetId);
});

async function audit(page: Page, name: string) {
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
  const found = results.violations.flatMap((v) =>
    v.nodes.map((n) => `${v.id} at ${n.target.join(" ")}: ${n.any[0]?.message ?? n.failureSummary ?? v.help}`),
  );
  expect(found).toEqual([]);
  if (SCREENSHOTS) await page.screenshot({ path: path.join(SCREENSHOTS, `${name}.png`), fullPage: true });
}

test("compute analytics in the browser: declare the end, follow the job, read the result", async ({ page }) => {
  test.setTimeout(120_000);
  await page.setViewportSize(DESKTOP);
  await page.goto(`/models/${modelId}`);
  await page.getByRole("link", { name: "Performance analytics" }).click();
  await expect(page.getByText("No analytics computed for this model yet")).toBeVisible();
  await audit(page, "analytics-request-1440");

  // The keyboard alone: tick the end activity, then send the form.
  await page.getByRole("checkbox", { name: /^Receive payment/ }).focus();
  await page.keyboard.press("Space");
  await expect(page.getByRole("group", { name: "Start activities (optional)" })).toBeVisible();
  await page.getByRole("button", { name: "Compute analytics" }).focus();
  await page.keyboard.press("Enter");
  await page.waitForURL(/\/analytics(-jobs)?\//);
  if (page.url().includes("/analytics-jobs/")) {
    await page.getByRole("link", { name: "Open the result" }).click();
  }
  await expect(page).toHaveURL(/\/analytics\/[0-9a-f-]{36}$/);
  resultId = page.url().split("/").at(-1)!;

  await expect(page.getByText("Complete: a case whose last event is a finished Receive payment")).toBeVisible();
  const throughput = page.getByRole("region", { name: "Case throughput" });
  await expect(throughput).toContainText("100 of 100 cases measured");
  await expect(throughput.getByRole("table", { name: "Case throughput: count per duration" })).toBeVisible();

  const waits = page.getByRole("region", { name: "Where cases wait" });
  await expect(waits.getByRole("row")).not.toHaveCount(1);
  await expect(waits).toContainText("Not a cause");
  await waits.getByLabel("Rank by").selectOption("total");
  await expect(waits.getByRole("columnheader", { name: "Total time" })).toBeVisible();
  await waits.getByLabel("At least this many pairs").fill("0");
  await expect(waits.getByRole("alert")).toContainText("A whole number of pairs, from 1");

  const activities = page.getByRole("region", { name: "Activities" });
  const pick = activities.getByRole("row", { name: /^Pick goods/ });
  await expect(pick).not.toContainText("not recorded");
  await expect(activities.getByRole("row", { name: /^Ship goods/ })).toContainText("not recorded");
  await audit(page, "analytics-result-1440");
  await page.setViewportSize(MOBILE);
  await audit(page, "analytics-result-390");

  // The model's results list shows the engine that computed each result.
  await page.goto(`/models/${modelId}/analytics`);
  const results = page.getByRole("region", { name: "Results" });
  await expect(results.getByRole("columnheader", { name: "Engine" })).toBeVisible();
  await expect(results.getByRole("cell", { name: /^performance \d+\.\d+\.\d+$/ }).first()).toBeVisible();
});

test("every figure leads to its observations: executions, pairs and cases", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(`/analytics/${resultId}`);
  await page.getByRole("region", { name: "Activities" }).getByRole("link", { name: "Pick goods" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Pick goods");
  const processing = page.getByRole("region", { name: "Processing time" });
  await expect(processing).toContainText("Median");
  const executions = page.getByRole("region", { name: "Executions and unpaired events" });
  await expect(executions.getByRole("row").nth(1)).toContainText("Paired");
  // A waiting time states when the earlier execution completed, and never names this row's own
  // activity as that execution (the API gives no activity for it).
  const waiting = executions
    .getByRole("cell", { name: /from .+ completed|from the previous completion at/ })
    .first();
  await expect(waiting).toBeVisible();
  await expect(waiting).toContainText(/from the previous completion at \d{4}-\d{2}-\d{2} [\d:]+ UTC/);
  await expect(waiting).not.toContainText("Pick goods");
  await audit(page, "analytics-activity-1440");
  await page.getByLabel("Status").selectOption("missing_start");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/status=missing_start/);
  await expect(page.getByText("No executions")).toBeVisible();

  await page.goto(`/analytics/${resultId}`);
  const first = page.getByRole("region", { name: "Where cases wait" }).getByRole("row").nth(1).getByRole("link");
  await first.click();
  await expect(page).toHaveURL(new RegExp(`/analytics/${resultId}/transitions/`));
  const pairs = page.getByRole("region", { name: "Event pairs" });
  await expect(pairs.getByRole("row").nth(1)).toBeVisible();
  await audit(page, "analytics-transition-1440");

  await page.goto(`/analytics/${resultId}/cases?order=longest`);
  const spans = page.getByRole("region", { name: "Case rows" }).getByRole("row");
  await expect(spans.nth(2)).toBeVisible();
  await expect(page.getByLabel("Order")).toHaveValue("longest");
  await audit(page, "analytics-cases-1440");
});

test("the explorer measures time from the stored result", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(`/analytics/${resultId}`);
  await page.getByRole("link", { name: "Explore with time" }).click();
  await expect(page).toHaveURL(/measure=time/);
  await expect(page.getByText(/the median time from its first event to the next event/)).toBeVisible();
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  await expect(page.getByLabel(/median .* between the two events, over \d+ pairs?/).first()).toBeAttached();

  const ranking = page.getByRole("region", { name: "Longest median time between events" });
  await ranking.getByRole("button").first().click();
  const time = page.getByRole("complementary").getByRole("region", { name: "Time" });
  await expect(time).toContainText("Median");
  await expect(time.getByRole("link", { name: "The pairs behind these times" })).toBeVisible();
  await audit(page, "explorer-time-1440");

  await page.getByRole("button", { name: "List" }).click();
  await expect(page.getByRole("columnheader", { name: "Median time between" })).toBeVisible();
  await page.setViewportSize(MOBILE);
  await audit(page, "explorer-time-390");
});

test("without start events, an activity has no processing time, and says why", async ({ page, request }) => {
  test.setTimeout(120_000);
  const itsm = await importCsv(request, `e2e-analytics-itsm-${Date.now()}`, sample("itsm-small/events.csv"), MAPPING);
  try {
    const model = await discover(request, itsm, "activity");
    const result = await analyse(request, model, { end_activities: ["Close"] });
    await page.setViewportSize(DESKTOP);
    await page.goto(`/analytics/${result}`);
    const activities = page.getByRole("region", { name: "Activities" });
    await expect(activities.getByRole("row", { name: /^Resolve/ })).toContainText("not recorded");
    await activities.getByRole("link", { name: "Resolve" }).click();
    await expect(page.getByRole("region", { name: "Processing time" })).toContainText(
      "Not available. The log records no start events for this activity",
    );
    await expect(page.getByRole("region", { name: "Executions and unpaired events" })).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Cases with rework" }).getByRole("row").nth(1)).toBeVisible();
  } finally {
    await removeDataset(request, itsm);
  }
});
