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

/** The keyboard alone: Tab until the control has the focus. */
async function reach(page: Page, target: Locator) {
  await expect(target).toBeVisible();
  const focused = () => target.evaluate((element) => element === document.activeElement);
  for (let presses = 0; presses < 300 && !(await focused()); presses++) await page.keyboard.press("Tab");
  await expect(target, "reached with the Tab key").toBeFocused();
}

async function press(page: Page, target: Locator, key: "Enter" | "Space") {
  await reach(page, target);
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

// The four cases start on 2 March: INC-1 at 09:00, INC-2 at 09:30, INC-3 at 10:00, INC-4 at 10:30.
// A, before 10:00, holds INC-1 (variant 2) and INC-2 (variant 1); B, from 10:00, INC-3 (variant 3)
// and INC-4 (variant 2). So variant 3 is new and variant 1 disappeared. Variant 2 is in both only
// if INC-1's order is right: it is A's one case there, and order-dependent.
test("compare two periods, narrow to a class, open a side's cases, and reopen the link", async ({ page }) => {
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/variants/${groupingId}`);
  await press(page, page.getByRole("link", { name: "Compare two filters" }), "Enter");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Compare");
  await expect(page.getByText("No comparisons", { exact: true })).toBeVisible();
  await audit(page, "variants-compare-form");

  const side = (name: "A" | "B") => page.getByRole("group", { name, exact: true });
  for (const [name, label, time] of [
    ["A", "From", "2026-03-02 09:00"],
    ["A", "To", "2026-03-02 10:00"],
    ["B", "From", "2026-03-02 10:00"],
    ["B", "To", "2026-03-02 11:00"],
  ] as const) {
    await reach(page, side(name).getByRole("textbox", { name: label }));
    await page.keyboard.type(time);
  }
  await press(page, page.getByRole("button", { name: "Compare" }), "Enter");
  await page.waitForURL(/\/variant-(comparisons|jobs)\//);
  if (page.url().includes("/variant-jobs/")) {
    const open = page.getByRole("link", { name: "Open the result" });
    await expect(open).toBeVisible({ timeout: 120_000 });
    await press(page, open, "Enter");
  }
  await expect(page).toHaveURL(/\/variant-comparisons\/[0-9a-f-]{36}$/);
  const link = page.url();

  const answer = [
    "1 variant, with 1 case, is new.",
    "1 variant, with 1 case, disappeared.",
    "1 variant was recorded in both, with 1 case in A and 1 case in B, but another order of simultaneous events could put it on one side only.",
  ];
  const variants = page.getByRole("region", { name: "Variants", exact: true });
  const check = async (on: Page) => {
    for (const text of answer) await expect(on.getByText(text)).toBeInViewport();
    const rows = on.getByRole("region", { name: "Variants", exact: true }).getByRole("row");
    await expect(rows).toHaveCount(4);
    await expect(rows.nth(1)).toContainText("disappeared");
    await expect(rows.nth(1)).toContainText("−50 pp");
    await expect(rows.nth(2)).toContainText("new");
    await expect(rows.nth(2)).toContainText("+50 pp");
    await expect(rows.nth(3)).toContainText("in both, if the order is right");
    await expect(rows.nth(3)).toContainText("0 pp");
  };
  await check(page);
  await audit(page, "variants-comparison");

  const narrow = page.getByRole("navigation", { name: "Narrow by class" }).getByRole("link", { name: "New 1" });
  await press(page, narrow, "Enter");
  await expect(page).toHaveURL(/change=only_in_b/);
  await expect(variants.getByRole("row")).toHaveCount(2);
  await expect(variants.getByRole("status")).toHaveText("New: 1 variant");
  await expect(narrow).toBeFocused();
  await audit(page, "variants-comparison-new");

  const inB = variants.getByRole("row").nth(1).getByRole("cell").nth(2).getByRole("link");
  await press(page, inB, "Enter");
  await expect(page.getByRole("link", { name: "Events of case INC-3" })).toBeVisible();
  await expect(page.getByText("1 shown · end of list")).toBeVisible();
  await audit(page, "variants-comparison-cases");
  await press(page, page.getByRole("link", { name: "Back to the comparison" }), "Enter");

  // A copied link, and the list of earlier comparisons, open the same numbers.
  const copy = await page.context().newPage();
  await copy.setViewportSize({ width: 1440, height: 900 });
  await copy.goto(link);
  await check(copy);
  await copy.getByRole("link", { name: "Back to compare" }).click();
  await copy.getByRole("list", { name: "Stored comparisons" }).getByRole("link").click();
  await expect(copy).toHaveURL(link);
  await check(copy);
  await copy.close();

  await page.goto(`${link}?change=brand_new`);
  await expect(variants.getByRole("alert")).toContainText("Correct change");
  await audit(page, "variants-comparison-unreadable");
});

// Variant 2 is the most frequent. Variants 1 and 3 are each two added steps from it, so at 1 step
// nothing is grouped and at 2 steps all three are.
test("group similar variants, change the threshold, open a difference and a member", async ({ page }) => {
  test.setTimeout(180_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/variants/${groupingId}`);
  await press(page, page.getByRole("button", { name: "Group similar variants" }), "Enter");
  await page.waitForURL(/\/variant-(clusterings|jobs)\//);
  if (page.url().includes("/variant-jobs/")) {
    const open = page.getByRole("link", { name: "Open the result" });
    await expect(open).toBeVisible({ timeout: 120_000 });
    await press(page, open, "Enter");
  }
  await expect(page).toHaveURL(/\/variant-clusterings\/[0-9a-f-]{36}$/);
  const clusteringUrl = page.url();

  const guarantee = (steps: string, apart: string) =>
    page.getByText(
      `Every variant is within ${steps} of the first one of its group. Two others in a group can be up to ${apart} apart.`,
    );
  await expect(guarantee("1 step", "2 steps")).toBeInViewport();
  await expect(page.getByRole("list", { name: "Variants that take part" })).toHaveText("All 3 variants take part");
  const groups = page.getByRole("list", { name: "Groups" });
  await expect(groups.getByText("No other variant is in this group")).toHaveCount(3);
  await audit(page, "variants-similar-1");

  const two = page.getByRole("link", { name: "2 steps", exact: true });
  await press(page, two, "Enter");
  await expect(page).toHaveURL(`${clusteringUrl}?max_edits=2`);
  await expect(guarantee("2 steps", "4 steps")).toBeVisible();
  await expect(page.getByRole("status").filter({ hasText: "1 group at 2 steps" })).toBeVisible();
  await expect(two).toBeFocused();

  const show = page.getByRole("button", { name: "Show the 3 variants in the group of variant 2" });
  await press(page, show, "Enter");
  await expect(page.getByRole("list", { name: "Changes of variant 1" })).toHaveText(
    "adds Reassign, then Reassign after step 3",
  );
  await expect(page.getByRole("list", { name: "Changes of variant 3" })).toHaveText(
    "adds Reopen, then Resolve after step 4",
  );
  await audit(page, "variants-similar-2-open");

  // Guarantee and scope are visible without a click at the narrowest width too.
  await page.setViewportSize({ width: 320, height: 900 });
  await page.goto(`${clusteringUrl}?max_edits=2`);
  await expect(guarantee("2 steps", "4 steps")).toBeVisible();
  await expect(page.getByText("All 3 variants take part")).toBeVisible();
  await page.setViewportSize({ width: 1440, height: 900 });

  await press(page, show, "Enter");
  const members = page.getByRole("list", { name: "Variants in the group of variant 2" });
  await press(page, members.getByRole("link", { name: "Variant 1", exact: true }), "Enter");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Variant 1");

  // Grouped now: the ranking links to the result.
  await page.goto(`/variants/${groupingId}`);
  await press(page, page.getByRole("link", { name: "Similar variants" }), "Enter");
  await expect(page).toHaveURL(clusteringUrl);

  await page.goto(`${clusteringUrl}?max_edits=9`);
  await expect(page.getByRole("alert").filter({ hasText: "Correct the number of steps" })).toBeVisible();
  await expect(groups).toHaveCount(0);
  await audit(page, "variants-similar-unreadable");
});

// variant-fixtures/filters, counted by hand: 7 cases; F3 and F6 each have a start, which is not a
// step; F6 has nothing else, so 6 cases have a completed activity and Wait never completes.
test("what was left out is said with its numbers, and each opens its cases", async ({ page, request }) => {
  test.setTimeout(120_000);
  const id = await importCsv(request, `e2e-variants-left-out-${Date.now()}`, sample("variant-fixtures/filters/events.csv"), {
    case_id: "case_id",
    activity: "activity",
    timestamp: "timestamp",
    lifecycle: "lifecycle",
  });
  try {
    const found = await group(request, id);
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/variants/${found.groupingId}`);
    const head = page.getByRole("region", { name: "Variants", exact: true });
    await expect(head.getByRole("link", { name: "6", exact: true })).toBeVisible();
    await expect(head.getByRole("link", { name: "7", exact: true })).toBeVisible();
    const rules = page.getByRole("region", { name: "What counts" });
    await expect(rules.getByRole("listitem")).toHaveText([
      "2 events in 2 cases are not steps: 2 start",
      "1 case has no completed activity and belongs to no variant",
      "Never completed: Wait",
      "1 case has different activities at the same instant. Another order in the source file could put it in another variant",
    ]);
    await audit(page, "variants-left-out");

    await press(page, rules.getByRole("listitem").nth(1).getByRole("link"), "Enter");
    await expect(page.getByRole("link", { name: "Events of case F6" })).toBeVisible();
    await expect(page.getByText("1 shown · end of list")).toBeVisible();
    await audit(page, "variants-left-out-cases");
  } finally {
    await removeDataset(request, id);
  }
});

test("after the dataset is deleted, its variants are not found", async ({ page, request }) => {
  await removeDataset(request, datasetId);
  datasetId = "";
  const response = await page.goto(`/variants/${groupingId}`);
  expect(response?.status()).toBe(404);
  await audit(page, "variants-deleted");
});
