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

  // A case with two steps at one instant: the two records beside its missing step are named
  // without a word of order, because the page cannot tell whether they share that instant (TB-36).
  await page.goto(`/conformance/${resultId}/case?case=INC-000015`);
  await expect(page.getByText("Steps joined by + were recorded at the same instant.")).toBeVisible();
  await expect(listed(page, "Deviations of this case").filter({ hasText: "missing: Resolve" })).toHaveText([
    /^missing: Resolve, next to record \d+ and record \d+$/,
  ]);
  await expect(page.getByRole("list", { name: "Deviations of this case", exact: true })).not.toContainText("between");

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

// --- reconciliation on the pages (AC-5) ------------------------------------------------------
// data-and-api.md, "Every number of the interface, and where it comes from", read on the pages:
// each number is compared with the rows of the list that it opens.

const number = (text: string) => Number(text.replaceAll(",", ""));

/** Words that the interface never says about a case (interface.md, "Never"). */
const NEVER = /\b(fits?|valid|correct|violations?)\b/i;

/** The rows of the list at an address, with every page of it loaded. */
async function lengthOf(page: Page, href: string): Promise<number> {
  const noun = /\/cases(\?|$)/.test(href) ? "cases" : /\/activities(\?|$)/.test(href) ? "activities" : "forms";
  await page.goto(href);
  const more = page.getByRole("button", { name: /^Load \d+ more$/ });
  const done = page.getByText(new RegExp(`^(No ${noun}|[\\d,]+ shown · end of list)$`));
  await expect(done.or(more).first()).toBeVisible();
  while (await more.isVisible()) {
    await more.click();
    await expect(done.or(more).first()).toBeVisible();
    await expect(page.locator("table[aria-busy=true]")).toHaveCount(0);
  }
  const rows = await page.getByRole("row").count();
  return rows === 0 ? 0 : rows - 1;
}

/** Every link of the page whose name is a count of cases, forms or activities. */
async function counts(page: Page): Promise<{ text: string; href: string; value: number }[]> {
  const links = await page
    .getByRole("main")
    .locator("a")
    .evaluateAll((all) => all.map((a) => ({ text: a.textContent!.trim(), href: a.getAttribute("href")! })));
  return links
    .filter(({ href }) => /\/(cases|activities)(\?|$)/.test(href) || /\/conformance\/[^/?#]+(\?[^#]*)?#forms$/.test(href))
    .flatMap((link) => {
      const found = /^(?:.*: )?([\d,]+)(?: (?:deviating )?(?:cases?|forms?|activity|activities))?$/.exec(link.text);
      return found ? [{ ...link, value: number(found[1]!) }] : [];
    });
}

/** Opens each counted link of the page that is shown, and returns how many were compared. */
async function reconcile(page: Page): Promise<number> {
  const found = await counts(page);
  const lengths = new Map<string, number>();
  for (const { text, href, value } of found) {
    if (!lengths.has(href)) lengths.set(href, await lengthOf(page, href));
    expect(lengths.get(href), `"${text}" opens ${href}`).toBe(value);
  }
  return found.length;
}

/** The items of a paged list, with every page loaded. */
async function items(page: Page, name: string): Promise<string[]> {
  await expect(listed(page, name).first()).toBeVisible();
  await expect(page.getByText(/shown · end of list$/).last()).toBeVisible();
  return listed(page, name).allTextContents();
}

test("every number on the pages of a result is the length of its list", async ({ page }) => {
  test.setTimeout(600_000);
  await page.goto(`/conformance/${resultId}`);
  await expect(page.getByRole("row")).toHaveCount(35);
  await expect(page.getByRole("main")).not.toContainText(NEVER);
  const verdicts = page.getByRole("region", { name: "Verdicts" });
  // Cases, without a completed activity, the three verdicts, both marks and both reasons.
  const said = (await verdicts.locator("p").first().getByRole("link").allTextContents()).map(number);
  expect(said).toEqual([100, 0, 53, 27, 6, 21, 20, 20, 0]);
  const [cases, without, conforming, deviating, incomplete, cannot, undetermined, order, limit] = said;

  // Forms table: each form's cases opens `cases?form=`, so it is among these links.
  const forms = await page.getByRole("row").evaluateAll((rows) =>
    rows.slice(1).map((row) => {
      const cells = [...row.querySelectorAll("td")];
      const link = cells.at(-1)!.querySelector("a");
      return { href: link?.getAttribute("href") ?? null, cost: link?.textContent ?? null };
    }),
  );
  // 9 in the sentences, 8 above the table, 34 in the table, and those of the fitness lines.
  expect(await reconcile(page)).toBeGreaterThanOrEqual(51);

  // A form's deviations: the list on its page is as long as the figure, as are its changes.
  const deviatingForms = forms.filter((form) => form.href !== null);
  expect(deviatingForms.length).toBeGreaterThan(0);
  for (const form of deviatingForms) {
    await page.goto(form.href!);
    const id = /forms\/(\d+)/.exec(form.href!)![1];
    expect((await items(page, `Deviations of form ${id}`)).length, form.href!).toBe(number(form.cost!));
    await expect(page.getByText(new RegExp(`^At least ${form.cost} changes? separates? `))).toBeVisible();
    const link = page.getByRole("main").getByRole("link", { name: /^[\d,]+$/ }).first();
    const have = number((await link.textContent())!);
    await expect(page.getByText(new RegExp(`^${have} cases? ha(s|ve) this form\\.$`))).toBeVisible();
    await expect(page.getByText(EXPLANATION)).toBeVisible();
    await expect(page.getByRole("main")).not.toContainText(NEVER);
  }

  // Cases: each deviating case's figure, its own list, and the sums behind the activities.
  await page.goto(`/conformance/${resultId}/cases?verdict=deviating`);
  await expect(page.getByRole("row")).toHaveCount(deviating! + 1);
  const rows = await page.getByRole("row").evaluateAll((all) =>
    all.slice(1).map((row) => ({
      case: row.querySelector("th a")!.textContent!,
      cost: row.querySelectorAll("td")[1]!.querySelector("a")!.textContent!,
    })),
  );
  const tally = new Map<string, { deviations: number; cases: Set<string> }>();
  for (const row of rows) {
    await page.goto(`/conformance/${resultId}/case?case=${row.case}`);
    const lines = await items(page, "Deviations of this case");
    expect(lines.length, row.case).toBe(number(row.cost));
    await expect(page.getByRole("main")).not.toContainText(NEVER);
    for (const line of lines) {
      // "next to" is what a case with steps at one instant says where another says "between" (TB-36).
      const [, kind, activity, place] = /^(extra|missing): (.+?), (record|between|next to|before|after) /.exec(line)!;
      expect(place).toBeTruthy();
      const key = `${kind} ${activity}`;
      const entry = tally.get(key) ?? { deviations: 0, cases: new Set<string>() };
      entry.deviations += 1;
      entry.cases.add(row.case);
      tally.set(key, entry);
    }
  }

  // Activities: deviations and cases, extra and missing, against the case pages.
  await page.goto(`/conformance/${resultId}/activities`);
  await expect(page.getByText(/shown · end of list$/)).toBeVisible();
  const table = await page.getByRole("row").evaluateAll((all) =>
    all.slice(1).map((row) => [...row.querySelectorAll("th, td")].map((cell) => cell.textContent!)),
  );
  for (const [activity, , extra, extraCases, missing, missingCases] of table) {
    for (const [kind, deviations, caseCount] of [
      ["extra", extra, extraCases],
      ["missing", missing, missingCases],
    ]) {
      const counted = tally.get(`${kind} ${activity}`);
      expect(number(deviations!), `${kind} ${activity}`).toBe(counted?.deviations ?? 0);
      expect(number(caseCount!), `cases with ${kind} ${activity}`).toBe(counted?.cases.size ?? 0);
      tally.delete(`${kind} ${activity}`);
    }
  }
  expect([...tally.keys()], "deviations of an activity that the table does not list").toEqual([]);
  expect(await reconcile(page)).toBe(table.length * 2);

  // The line of the stored result, on the dataset page and on the page of its model.
  const line =
    `${conforming} conforming, ${deviating} deviating (${incomplete} may be incomplete, ${cannot} cannot be completed), ` +
    `${undetermined} undetermined (${order} order not recorded, ${limit} not checked) of ${cases! - without!} cases with a completed activity`;
  await page.goto(`/datasets/${datasetId}`);
  await expect(page.getByRole("region", { name: "Conformance", exact: true })).toContainText(line);
  await page.goto(`/conformance/${resultId}`);
  const model = page.getByRole("heading", { level: 1 }).getByRole("link", { name: "Incident management" });
  const modelPath = (await model.getAttribute("href"))!;
  await page.goto(modelPath);
  await expect(page.getByText(/shown · end of list$/)).toBeVisible();
  await expect(page.getByRole("list", { name: "Results that use this model" }).getByRole("listitem").filter({ hasText: line })).not.toHaveCount(0);
  const uses = await page.getByRole("list", { name: "Results that use this model" }).getByRole("listitem").count();
  await expect(page.getByText(new RegExp(`This model has ${uses} results?\\.`))).toBeVisible();

  // The model's counts: the outline has one item per block, and its leaves name the activities.
  const figures = /^(\d+) activities, (\d+) blocks, (\d+) states; the shortest run has (\d+) steps$/;
  const [, activities, blocks, states] = figures.exec((await page.getByText(figures).textContent())!)!;
  const outline = page.getByRole("list", { name: "Outline of the model" });
  expect(await outline.locator("li").count()).toBe(Number(blocks));
  const leaves = await outline.locator("li").evaluateAll((all) => all.filter((li) => !li.querySelector("li")).map((li) => li.textContent));
  expect(new Set(leaves).size).toBe(Number(activities));
  await page.goto("/reference-models");
  await expect(page.getByText(/\d+ shown/)).toBeVisible();
  const listedModel = page.getByRole("row").filter({ has: page.locator(`a[href="${modelPath}"]`) });
  await expect(listedModel.getByRole("cell")).toHaveText([activities!, blocks!, states!, /\d/]);
});

// The committed fixture steps-and-lifecycle: events that are not steps, a case without one, and
// both marks. Its expected.json is written by hand: 27 events, 16 steps, 7 cases, one without a
// step, 6 with other events.
test("events that are not steps and cases without one, on the pages", async ({ page, request }) => {
  test.setTimeout(300_000);
  const csv = sample("conformance-fixtures/steps-and-lifecycle/events.csv");
  const dataset = await importCsv(request, `e2e-conformance-lifecycle-${Date.now()}`, csv, {
    case_id: "case_id",
    activity: "activity",
    timestamp: "timestamp",
    lifecycle: "lifecycle",
  });
  const model = await importModel(request, sample("conformance-fixtures/steps-and-lifecycle/model.json"));
  try {
    const { resultId: result } = await checkConformance(request, dataset, model.id);
    await page.goto(`/conformance/${result}`);
    const skipped = page.getByRole("region", { name: "What is not assessed" });
    await expect(skipped).toContainText("1 case has no completed activity");
    await expect(skipped).toContainText("11 events are not steps");
    await expect(skipped).toContainText("in 6 cases");
    await expect(page.getByRole("main")).not.toContainText(NEVER);
    await audit(page, "conformance-result-not-assessed");
    expect(await reconcile(page)).toBeGreaterThanOrEqual(17);

    // The events that are not steps, case by case, add up to the figure of the result.
    let others = 0;
    for (const id of ["L1", "L2", "L3", "L4", "L5", "L6"]) {
      await page.goto(`/conformance/${result}/case?case=${id}`);
      const words = await page.getByText(/of its events (is|are) not (a )?completed activit/).textContent();
      others += number(/^[\d,]+/.exec(words!)![0]);
      await page.goto(`/datasets/${dataset}?case=${id}`);
      await expect(page.getByRole("row").nth(1)).toBeVisible();
    }
    expect(others).toBe(11);

    await page.goto(`/conformance/${result}/case?case=L4`);
    await expect(page.getByText("Not assessed", { exact: true })).toBeVisible();
    await expect(page.getByText("This case has no completed activity.")).toBeVisible();
    await audit(page, "conformance-case-not-assessed");

    await page.goto(`/conformance/${result}/case?case=L6`);
    await expect(page.getByText(/no order reaches an end of it/)).toBeVisible();
    await expect(page.getByRole("main")).not.toContainText(NEVER);
    await audit(page, "conformance-case-may-be-incomplete");
  } finally {
    await removeDataset(request, dataset);
    if (model.created) await removeModel(request, model.id);
  }
});

// The fixture empty-populations, log without any step: there is no figure, and no 0 or dash.
test("an empty population shows no fitness figure", async ({ page, request }) => {
  test.setTimeout(300_000);
  const csv = sample("conformance-fixtures/empty-populations/events-no-steps.csv");
  const dataset = await importCsv(request, `e2e-conformance-empty-${Date.now()}`, csv, {
    case_id: "case_id",
    activity: "activity",
    timestamp: "timestamp",
    lifecycle: "lifecycle",
  });
  const model = await importModel(request, sample("conformance-fixtures/empty-populations/model.json"));
  try {
    const { resultId: result } = await checkConformance(request, dataset, model.id);
    await page.goto(`/conformance/${result}`);
    const fitness = page.getByRole("region", { name: "Fitness" });
    await expect(fitness).toContainText("No case could be decided, so there is no fitness figure.");
    await expect(fitness).not.toContainText(/\d|—/);
    await expect(page.getByText("No forms")).toBeVisible();
    await audit(page, "conformance-result-empty");
    await reconcile(page);
  } finally {
    await removeDataset(request, dataset);
    if (model.created) await removeModel(request, model.id);
  }
});

// A budget that is reached, under the settings of the stack: one case has 17 activities that the
// model does not name at one instant, so its form is larger than the limit for one explanation
// (states × 2^17). Generated here as test input; it is no business process.
test("a form that a budget leaves unexplained, on the pages", async ({ page, request }) => {
  test.setTimeout(300_000);
  const rows = ["case_id,activity,timestamp"];
  for (let i = 0; i < 17; i++) rows.push(`wide,Unnamed ${String(i).padStart(2, "0")},2026-03-02T09:00:00+00:00`);
  ["Register incident", "Categorise"].forEach((activity, i) =>
    rows.push(`short,${activity},2026-03-02T${String(9 + i).padStart(2, "0")}:00:00+00:00`),
  );
  const dataset = await importCsv(request, `e2e-conformance-limit-${Date.now()}`, `${rows.join("\n")}\n`);
  const model = await importModel(request, sample("reference-models/itsm.json"));
  try {
    const { resultId: result } = await checkConformance(request, dataset, model.id);
    await page.goto(`/conformance/${result}`);
    const limits = page.getByRole("region", { name: "Limits that were reached" });
    await expect(limits).toContainText("1 deviating form, with 1 case, has no listed deviations");
    await expect(page.getByRole("region", { name: "Fitness" })).toContainText(
      "1 deviating case is not counted: its deviations are not listed.",
    );
    await expect(page.getByRole("row")).toHaveCount(3);
    await audit(page, "conformance-result-limit");
    expect(await reconcile(page)).toBeGreaterThanOrEqual(12);

    await page.goto(`/conformance/${result}/case?case=wide`);
    await expect(page.getByText(/Its deviations are not listed|deviations are not listed/)).toBeVisible();
    await audit(page, "conformance-case-not-listed");
    await page.goto(`/conformance/${result}?not_listed=form#forms`);
    await page.getByRole("rowheader").getByRole("link").click();
    await expect(page.getByText(/Its deviations are not listed: this form is larger/)).toBeVisible();
    await audit(page, "conformance-form-not-listed");
  } finally {
    await removeDataset(request, dataset);
    if (model.created) await removeModel(request, model.id);
  }
});

test("after the dataset is deleted, a form is not found", async ({ page, request }) => {
  await removeDataset(request, datasetId);
  datasetId = "";
  const response = await page.goto(`/conformance/${resultId}/forms/26`);
  expect(response?.status()).toBe(404);
  await audit(page, "conformance-form-deleted");
});
