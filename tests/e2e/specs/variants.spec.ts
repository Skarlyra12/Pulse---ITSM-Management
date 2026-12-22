import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page, test } from "@playwright/test";

import { group, importCsv, removeDataset, sample } from "../support/models";

// ITSM tiny: 4 incidents, 24 events, all completions. Worked out by hand from the file:
//   variant 1: ... Assign, Reassign, Reassign, Resolve, Close (INC-2)
//   variant 2: Register, Categorise, Assign, Resolve, Close  (INC-1 and INC-4)
//   variant 3: ... Resolve, Reopen, Resolve, Close            (INC-3)
// INC-1 registers and categorises at one instant: it is order-dependent, and borderline for a
// first step "Register incident".
test.describe.configure({ mode: "serial" });

const WIDTHS = [1440, 390, 320];
const SCREENSHOTS = process.env.PULSE_E2E_SCREENSHOTS;
const MAPPING = { case_id: "case_id", activity: "activity", timestamp: "timestamp", lifecycle: "lifecycle", resource: "resource" };

let datasetId = "";
let groupingId = "";

test.beforeAll(async ({ request }) => {
  datasetId = await importCsv(request, `e2e-variants-${Date.now()}`, sample("itsm-tiny/events.csv"), MAPPING);
});

test.afterAll(async ({ request }) => {
  if (datasetId) await removeDataset(request, datasetId);
});

/** axe and no sideways scroll at every width; the page is left at 1440. */
async function audit(page: Page, name: string) {
  for (const width of WIDTHS) {
    await page.setViewportSize({ width, height: 900 });
    const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const found = results.violations.flatMap((v) =>
      v.nodes.map((n) => `${v.id} at ${n.target.join(" ")}: ${n.any[0]?.message ?? n.failureSummary ?? v.help}`),
    );
    expect(found, `${name} at ${width}`).toEqual([]);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow, `${name} scrolls sideways at ${width}`).toBeLessThanOrEqual(0);
    if (SCREENSHOTS) await page.screenshot({ path: path.join(SCREENSHOTS, `${name}-${width}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}

/** The keyboard alone: Tab until the control has the focus, then a key. */
async function press(page: Page, target: Locator, key: "Enter" | "Space") {
  await expect(target).toBeVisible();
  const focused = () => target.evaluate((element) => element === document.activeElement);
  for (let presses = 0; presses < 300 && !(await focused()); presses++) await page.keyboard.press("Tab");
  await expect(target, "reached with the Tab key").toBeFocused();
  await page.keyboard.press(key);
}

const ranking = (page: Page) => page.getByRole("region", { name: "Ranking", exact: true });
const summary = (page: Page, step: string) => page.locator("summary", { hasText: `${step}: ` });
const stepList = (page: Page, step: string) => page.locator("details").filter({ has: summary(page, step) });
const SELECTED = "3 of 4 cases selected, 1 borderline";

test("find variants, filter them, open one, and follow it to a case and its events", async ({ page }) => {
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/datasets/${datasetId}`);
  await expect(page.getByText("No variants computed yet")).toBeVisible();
  await audit(page, "variants-dataset-empty");

  await press(page, page.getByRole("button", { name: "Find variants" }), "Enter");
  await page.waitForURL(/\/variant(s|-jobs)\//);
  if (page.url().includes("/variant-jobs/")) {
    const open = page.getByRole("link", { name: "Open the result" });
    await expect(open).toBeVisible({ timeout: 120_000 });
    await press(page, open, "Enter");
  }
  await expect(page).toHaveURL(/\/variants\/[0-9a-f-]{36}$/);
  groupingId = page.url().split("/").at(-1)!;

  await expect(ranking(page).getByRole("row")).toHaveCount(4);
  await expect(ranking(page)).toContainText("3 of 3 variants cover 80% of these cases");
  await expect(ranking(page).getByRole("row").nth(1)).toContainText("50%");
  await expect(ranking(page).getByRole("row").nth(1)).toContainText("Recorded as");
  await expect(ranking(page).getByRole("row").nth(2)).toContainText("=2");
  await expect(page.getByRole("region", { name: "What counts" })).toContainText("1 case has different activities");
  // The step lists are closed, so that the ranking is near the top; audited closed, then open.
  await expect(stepList(page, "First step")).not.toHaveAttribute("open");
  await expect(stepList(page, "Last step")).not.toHaveAttribute("open");
  await audit(page, "variants-ranking");
  await press(page, summary(page, "First step"), "Enter");
  await press(page, summary(page, "Last step"), "Enter");
  await expect(stepList(page, "Last step")).toHaveAttribute("open");
  await audit(page, "variants-ranking-steps-open");

  const first = page.getByRole("group", { name: "First step" }).getByRole("checkbox", { name: "Register incident" });
  await press(page, first, "Space");
  await expect(summary(page, "First step")).toHaveText("First step: Register incident");
  const apply = page.getByRole("button", { name: "Apply the filter" });
  await press(page, apply, "Enter");
  await expect(page).toHaveURL(/starts_with=Register(\+|%20)incident/);
  await expect(ranking(page).getByRole("status")).toHaveText("Selected cases: 3, borderline: 1");
  await expect(ranking(page)).toContainText(SELECTED);
  await expect(apply).toBeFocused();
  await expect(ranking(page).getByRole("columnheader", { name: "Share of 3" })).toBeVisible();
  await audit(page, "variants-filtered");

  // A copied link opens the same view.
  const copy = await page.context().newPage();
  await copy.goto(page.url());
  await expect(ranking(copy)).toContainText(SELECTED);
  await expect(summary(copy, "First step")).toHaveText("First step: Register incident");
  await summary(copy, "First step").click();
  await expect(copy.getByRole("group", { name: "First step" }).getByRole("checkbox", { name: "Register incident" })).toBeChecked();
  await copy.close();

  await press(page, page.getByRole("link", { name: "1 borderline" }), "Enter");
  await expect(page.getByRole("link", { name: "Events of case INC-1" })).toBeVisible();
  await expect(page.getByText("1 shown · end of list")).toBeVisible();
  await audit(page, "variants-cases-borderline");

  await press(page, page.getByRole("link", { name: "Back to the variants" }), "Enter");
  await press(page, page.getByRole("link", { name: "Variant 2" }), "Enter");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Variant 2");
  await expect(page.getByRole("list", { name: "Steps of variant 2" }).getByRole("listitem")).toHaveCount(5);
  await expect(page.getByRole("link", { name: "Events of case INC-4" })).toBeVisible();
  await audit(page, "variants-one");

  // The way back keeps the filter; clearing it leaves the focus on the ranking.
  await press(page, page.getByRole("link", { name: "Back to the variants" }), "Enter");
  await expect(ranking(page)).toContainText(SELECTED);
  await press(page, page.getByRole("button", { name: "Clear the filter" }), "Enter");
  await expect(page).toHaveURL(new RegExp(`/variants/${groupingId}$`));
  await expect(page.getByRole("heading", { name: "Ranking", exact: true })).toBeFocused();

  await press(page, page.getByRole("link", { name: "Variant 2" }), "Enter");
  await press(page, page.getByRole("link", { name: "Events of case INC-4" }), "Enter");
  await expect(page).toHaveURL(new RegExp(`/datasets/${datasetId}\\?case=INC-4`));
  await expect(page.getByRole("textbox", { name: "Case ID" })).toHaveValue("INC-4");
  await expect(page.getByRole("region", { name: "Events", exact: true }).getByRole("row")).toHaveCount(6);
  await audit(page, "variants-case-events");
});

test("an empty selection, an unreadable address and a finished job say what they are", async ({ page, request }) => {
  test.setTimeout(120_000);
  const found = await group(request, datasetId);
  expect(found.groupingId).toBe(groupingId);

  await page.goto(`/variants/${groupingId}?from=2030-01-01T00%3A00%3A00Z`);
  await expect(ranking(page).getByText("No case is selected by this filter", { exact: true })).toBeVisible();
  await audit(page, "variants-empty-selection");

  await page.goto(`/variants/${groupingId}?from=tomorrow`);
  await expect(ranking(page).getByRole("alert")).toContainText("Correct From");
  await expect(ranking(page).getByRole("table")).toHaveCount(0);
  await expect(page.getByRole("textbox", { name: "From" })).toHaveAttribute("aria-invalid", "true");
  await audit(page, "variants-unreadable");

  await page.goto(`/variant-jobs/${found.jobId}`);
  await expect(page.getByRole("link", { name: "Open the result" })).toBeVisible();
  await audit(page, "variants-job");

  await page.goto(`/datasets/${datasetId}`);
  await expect(page.getByRole("link", { name: "3 variants" })).toBeVisible();
  await audit(page, "variants-dataset");
});

// The browser's own requests are answered with a refusal or a failure; the server is untouched.
test("a refused request and a list that did not load are said, not shown as empty", async ({ page }) => {
  const problem = (status: number, code: string, title: string, detail: string) => ({
    status,
    contentType: "application/problem+json",
    body: JSON.stringify({ type: `urn:pulse:problem:${code}`, title, status, detail }),
  });

  await page.goto(`/datasets/${datasetId}`);
  await page.route("**/api/v1/datasets/*/variants", (route) =>
    route.fulfill(problem(422, "dataset-too-large", "Dataset exceeds the variants limit", "The limit is 5.")),
  );
  await press(page, page.getByRole("button", { name: "Find variants" }), "Enter");
  await expect(page.getByText("The limit is 5.")).toBeVisible();
  await audit(page, "variants-refused");

  await page.route(/\/api\/v1\/variant-groupings\/[^/]+\/(variants|cases)\?/, (route) =>
    route.fulfill(problem(503, "provenance-timeout", "Query timeout", "The query was stopped.")),
  );
  await page.goto(`/variants/${groupingId}`);
  await expect(ranking(page).getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(ranking(page).getByRole("table")).toHaveCount(0);
  await audit(page, "variants-ranking-failed");

  await page.goto(`/variants/${groupingId}/cases`);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByText("No cases", { exact: true })).toHaveCount(0);
  await audit(page, "variants-cases-failed");
});

test("after the dataset is deleted, its variants are not found", async ({ page, request }) => {
  await removeDataset(request, datasetId);
  datasetId = "";
  const response = await page.goto(`/variants/${groupingId}`);
  expect(response?.status()).toBe(404);
  await audit(page, "variants-deleted");
});
