import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, type Locator, type Page, test } from "@playwright/test";

import { checkConformance, importCsv, importModel, removeDataset, removeModel, sample } from "../support/models";

// Part 2: from a result of the noisy ITSM log to its forms, activities, cases and records.
// The numbers are those of datasets/synthetic/itsm-noisy/conformance-truth.json and of the
// API's recorded answers for this log.
//
// The read-only demo is not reached: it is a setting of the API process (PULSE_MODE=demo),
// which a suite cannot switch without restarting the shared stack, and it differs only in
// refusing writes. These pages send none, which the walks assert for the browser's own
// requests, so there is no refusal that an answer given in the browser could stand for.
//
// Answered in the browser, because the server cannot be made to fail: the lists that do not
// load. Not covered here: a form that a limit left unchecked or unexplained, a case without a
// completed activity or with events that are not steps, a result of an earlier version, a
// line of more than 200 steps and a second page of any list.
test.describe.configure({ mode: "serial" });

const WIDTHS = [1440, 390, 320];
const SCREENSHOTS = process.env.PULSE_E2E_SCREENSHOTS;
const MAPPING = {
  case_id: "case_id",
  activity: "activity",
  timestamp: "timestamp",
  lifecycle: "lifecycle",
  resource: "resource",
};
const EXPLANATION = "This is one explanation with the fewest changes. Another can be equally short.";
const INSTANTS = "Steps joined by + were recorded at the same instant. Their order is not recorded.";
const SHARED = "Steps recorded at the same instant are shown together.";

let datasetId = "";
let resultId = "";
// Only a model that this run's import stored (201) is removed.
let stored = "";

test.beforeAll(async ({ request }) => {
  test.setTimeout(240_000);
  datasetId = await importCsv(request, `e2e-conformance-forms-${Date.now()}`, sample("itsm-noisy/events.csv"), MAPPING);
  const model = await importModel(request, sample("reference-models/itsm.json"));
  if (model.created) stored = model.id;
  resultId = (await checkConformance(request, datasetId, model.id)).resultId;
});

// The dataset goes first: its result leaves with it, and then nothing of this run names the model.
test.afterAll(async ({ request }) => {
  if (datasetId) await removeDataset(request, datasetId);
  if (stored) await removeModel(request, stored);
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
async function press(page: Page, target: Locator) {
  await expect(target).toBeVisible();
  const focused = () => target.evaluate((element) => element === document.activeElement);
  for (let presses = 0; presses < 400 && !(await focused()); presses++) await page.keyboard.press("Tab");
  await expect(target, "reached with the Tab key").toBeFocused();
  await page.keyboard.press("Enter");
}

const narrowing = (page: Page, words: string) =>
  page.getByRole("list", { name: "Narrow the forms" }).getByRole("link", { name: new RegExp(`^${words}: `) });
const listed = (page: Page, name: string) => page.getByRole("list", { name, exact: true }).getByRole("listitem");

/** The requests of a page that are not reads; the demo would refuse each of them. */
function writes(page: Page): string[] {
  const sent: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "GET") sent.push(`${request.method()} ${request.url()}`);
  });
  return sent;
}

/** A copied link opens the same view. */
async function copied(page: Page, shows: (copy: Page) => Promise<void>) {
  const copy = await page.context().newPage();
  await copy.goto(page.url());
  await shows(copy);
  await copy.close();
}

test("from the result to a form, its alignment, its cases, one case and its records", async ({ page }) => {
  test.setTimeout(240_000);
  const sent = writes(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/conformance/${resultId}`);
  await expect(narrowing(page, "All forms")).toHaveText("All forms: 34");
  await expect(page.getByRole("table")).toBeVisible();
  await audit(page, "conformance-forms");

  await press(page, narrowing(page, "Deviating"));
  await expect(page).toHaveURL(/\?verdict=deviating#forms$/);
  await expect(page.getByRole("row")).toHaveCount(23);
  await expect(page.getByText(INSTANTS)).toBeVisible();
  await audit(page, "conformance-forms-deviating");

  await copied(page, async (copy) => {
    await expect(copy.getByRole("row")).toHaveCount(23);
    await expect(narrowing(copy, "Deviating")).toHaveAttribute("aria-current", "page");
  });

  await press(page, page.getByRole("rowheader").getByRole("link", { name: "26", exact: true }));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Form 26");
  await expect(listed(page, "Deviations of form 26")).toHaveText(["missing: Close, after Resolve, at the end"]);
  await expect(page.getByText("At least 1 change separates these cases from the model.")).toBeVisible();
  await expect(page.getByText(EXPLANATION)).toBeVisible();
  await expect(page.getByText(SHARED)).toHaveCount(0);
  await expect(listed(page, "Alignment of form 26")).toHaveText([
    "Register incident",
    "Categorise",
    "Assign to group",
    "Resolve",
    "missing: Close",
  ]);
  await copied(page, async (copy) => {
    await expect(copy.getByRole("heading", { level: 1 })).toHaveText("Form 26");
    await expect(listed(copy, "Alignment of form 26")).toHaveCount(5);
  });
  await audit(page, "conformance-form");

  await press(page, page.getByRole("link", { name: "3", exact: true }));
  await expect(page.getByText("Cases of form 26", { exact: true })).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(4);
  await copied(page, async (copy) => {
    await expect(copy.getByText("Cases of form 26", { exact: true })).toBeVisible();
    await expect(copy.getByRole("row")).toHaveCount(4);
  });
  await audit(page, "conformance-cases-of-form");

  await press(page, page.getByRole("link", { name: "INC-000014", exact: true }));
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Case INC-000014");
  await expect(listed(page, "Deviations of this case")).toHaveText([/^missing: Close, after record \d+$/]);
  await expect(page.getByText("it does not show that the work itself went wrong")).toBeVisible();
  await copied(page, async (copy) => {
    await expect(copy.getByRole("heading", { level: 1 })).toHaveText("Case INC-000014");
    await expect(listed(copy, "Deviations of this case")).toHaveCount(1);
  });
  await audit(page, "conformance-case");

  // A case with two deviations: the records are those of its events.
  await page.goto(`/conformance/${resultId}/case?case=INC-000005`);
  await expect(listed(page, "Deviations of this case")).toHaveText([
    "extra: Categorise, record 22",
    "missing: Resolve, between record 23 and record 24",
  ]);
  await press(page, page.getByRole("link", { name: "Events of this case" }));
  await expect(page).toHaveURL(new RegExp(`/datasets/${datasetId}\\?case=INC-000005`));
  for (const record of ["22", "23", "24"]) {
    await expect(page.getByRole("cell", { name: record, exact: true })).toBeVisible();
  }
  await audit(page, "conformance-case-events");

  // A form with several admissible orders.
  await page.goto(`/conformance/${resultId}/forms/1`);
  await expect(page.getByText("This form has several possible orders. The check counted 2 pairs.")).toBeVisible();
  await expect(page.getByText(SHARED)).toBeVisible();
  await audit(page, "conformance-form-several-orders");
  expect(sent).toEqual([]);
});

test("from the result to the activities and the cases behind one activity", async ({ page }) => {
  test.setTimeout(180_000);
  const sent = writes(page);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/conformance/${resultId}`);
  await press(page, page.getByRole("link", { name: "Deviations by activity" }));
  await expect(page.getByText("Counted over the deviating cases whose deviations are listed.")).toBeVisible();
  const close = page.getByRole("row").filter({ has: page.getByRole("rowheader", { name: "Close", exact: true }) });
  await expect(close).toBeVisible();
  await audit(page, "conformance-activities");

  await press(page, close.getByRole("link", { name: "7", exact: true }));
  await expect(page.getByText("Cases with a missing Close", { exact: true })).toBeVisible();
  await expect(page.getByRole("row")).toHaveCount(8);
  await audit(page, "conformance-cases-of-activity");

  await page.goto(`/conformance/${resultId}/activities?in_model=false`);
  await expect(page.getByText("Activities of the log that the model does not name")).toBeVisible();
  await expect(page.getByText("No activities")).toBeVisible();
  await audit(page, "conformance-activities-none");
  expect(sent).toEqual([]);
});

test("unreadable addresses, what does not exist and lists that did not load", async ({ page }) => {
  test.setTimeout(240_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const [address, name] of [
    [`/conformance/${resultId}?verdict=private`, "conformance-forms-unreadable"],
    [`/conformance/${resultId}/cases?activity=private`, "conformance-cases-unreadable"],
    [`/conformance/${resultId}/activities?in_log=private`, "conformance-activities-unreadable"],
    [`/conformance/${resultId}/case`, "conformance-case-unreadable"],
  ] as const) {
    await page.goto(address);
    await expect(page.getByRole("alert").filter({ hasText: "cannot be read" })).not.toContainText("private");
    await audit(page, name);
  }

  await page.goto(`/conformance/${resultId}/case?case=private`);
  await expect(page.getByText("This result has no such case")).toBeVisible();
  await expect(page.getByRole("main")).not.toContainText("private");
  await audit(page, "conformance-case-unknown");

  await page.goto(`/conformance/${resultId}?reason=limit#forms`);
  await expect(page.getByText("No forms")).toBeVisible();
  await audit(page, "conformance-forms-none");

  const down = {
    status: 503,
    contentType: "application/problem+json",
    body: JSON.stringify({ title: "Query timeout", status: 503, detail: "The query was stopped." }),
  };
  await page.route(/\/api\/v1\/conformance-results\//, (route) => route.fulfill(down));
  for (const [address, sentence, name] of [
    [`/conformance/${resultId}`, "The forms could not be loaded", "conformance-forms-failed"],
    [`/conformance/${resultId}/forms/26`, "The alignment could not be loaded", "conformance-form-failed"],
    [`/conformance/${resultId}/activities`, "The activities could not be loaded", "conformance-activities-failed"],
    [`/conformance/${resultId}/cases`, "The cases could not be loaded", "conformance-cases-failed"],
    [`/conformance/${resultId}/case?case=INC-000005`, "The deviations could not be loaded", "conformance-case-failed"],
  ] as const) {
    await page.goto(address);
    await expect(page.getByText(sentence)).toBeVisible();
    await audit(page, name);
  }
});

test("after the dataset is deleted, a form is not found", async ({ page, request }) => {
  await removeDataset(request, datasetId);
  datasetId = "";
  const response = await page.goto(`/conformance/${resultId}/forms/26`);
  expect(response?.status()).toBe(404);
  await audit(page, "conformance-form-deleted");
});
