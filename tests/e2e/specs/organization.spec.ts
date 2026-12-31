import { expect, type Locator, type Page, test } from "@playwright/test";

import { importCsv, removeDataset, sample } from "../support/models";
import {
  audit,
  get,
  labels,
  lastColumnSum,
  MAPPING,
  notice,
  openResult,
  press,
  rows,
} from "../support/organization";

// Three committed logs: itsm-tiny (hand-verified in organization-fixtures/tiny/expected.json),
// itsm-small (the ITSM log of 100 cases that the interface specification quotes) and the fixture
// one-instant, whose log has steps at one instant. Every resource label comes from the API.
//
// Answered in the browser, because the server cannot be made to say it without changing its
// settings: the demo refusal and a list that fails.
//
// Not reached here: a job that fails or is still running (component tests), a result of more than
// 12 resources, of an earlier version or without a resource, and a second page of any list.
test.describe.configure({ mode: "serial" });

const WORKLOAD =
  "These are counts of recorded steps and cases. They are not a measure of productivity, utilisation or " +
  "individual performance, nor of effort, time spent or the quality of work. A resource can be a person, a " +
  "team or a system.";
const RETURN =
  "A case returns to a resource when it has a step by it, a later step by another resource, and a later step " +
  "by the first again. A return is a recorded sequence of steps. By itself it is neither rework nor " +
  "inefficiency: nothing records that the case left the resource in between, and two resources that work on a " +
  "case at the same time look the same.";
const LEAST =
  "The order of some steps is not recorded. Each number of handovers here is the least that the log supports; " +
  "it can be higher.";

const datasets: Record<"tiny" | "itsm" | "instant", string> = { tiny: "", itsm: "", instant: "" };
const results: Record<string, string> = {};

test.beforeAll(async ({ request }) => {
  const stamp = Date.now();
  datasets.tiny = await importCsv(request, `e2e-org-tiny-${stamp}`, sample("itsm-tiny/events.csv"), MAPPING);
  datasets.itsm = await importCsv(request, `e2e-org-itsm-${stamp}`, sample("itsm-small/events.csv"), MAPPING);
  datasets.instant = await importCsv(
    request,
    `e2e-org-instant-${stamp}`,
    sample("organization-fixtures/one-instant/events.csv"),
    MAPPING,
  );
});

test.afterAll(async ({ request }) => {
  for (const id of Object.values(datasets)) if (id) await removeDataset(request, id);
});

const region = (page: Page, name: string) => page.getByRole("region", { name, exact: true });
const summary = (page: Page, name: string) => region(page, name).locator("p").first();

/** Requests the analysis from the dataset page with the keyboard, and returns the result's ID. */
async function analyse(page: Page, datasetId: string): Promise<string> {
  await page.goto(`/datasets/${datasetId}`);
  await expect(region(page, "Resources and handovers").getByText("No analysis yet")).toBeVisible();
  await press(page, page.getByRole("button", { name: "Analyse resources" }));
  return openResult(page, /\/organization-jobs\/[0-9a-f-]{36}$/, /\/organization\/[0-9a-f-]{36}$/);
}

/** How many rows the one list of a page holds, read to its end. */
async function listed(page: Page, address: string): Promise<number> {
  await page.goto(address);
  const shown = page.getByText(/^\d+ shown/);
  await expect(shown).toBeVisible();
  const more = page.getByRole("button", { name: /^Load \d+ more$/ });
  while (await more.isVisible()) {
    const before = await rows(page).count();
    await more.click();
    await expect.poll(() => rows(page).count()).toBeGreaterThan(before);
  }
  await expect(shown, address).toHaveText(/end of list$|^0 shown$/);
  return rows(page).count();
}

/** A linked figure of a cell: the address of its list and the number written on it. */
async function figure(cell: Locator) {
  const link = cell.getByRole("link");
  return { href: (await link.getAttribute("href"))!, value: Number((await link.innerText()).replaceAll(",", "")) };
}

test("itsm-tiny: the analysis, its resources, handovers, cases and one case", async ({ page, request }) => {
  test.setTimeout(600_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/datasets/${datasets.tiny}`);
  await audit(page, "organization-dataset-empty");
  results.tiny = await analyse(page, datasets.tiny);
  const id = results.tiny;

  await expect(summary(page, "What was counted")).toHaveText(
    "Of 4 cases, 4 have a completed activity and 0 have none. All 24 events are completed activities; " +
      "17 name a resource and 7 do not, in 4 cases.",
  );
  await expect(summary(page, "Neighbouring steps")).toHaveText(
    "Between neighbouring steps of a case there are 20 pairs. 5 are handovers, in 4 cases: the two steps name " +
      "different resources. 7 stay with the same resource, in 3 cases. In 8 a resource is not recorded, in 4 " +
      "cases. In 0 the order of the steps is not recorded.",
  );
  await expect(summary(page, "Returns")).toHaveText(
    "Of the 4 cases with a step that names a resource, 0 return to a resource, 0 may return (the order of " +
      "their steps is not recorded) and 4 do not.",
  );
  await expect(page.getByText(RETURN)).toBeVisible();

  const names = await labels(request, id);
  const resources = region(page, "Resources");
  await expect(rows(resources)).toHaveCount(5);
  await notice(request, page);
  await expect(resources.getByText(WORKLOAD)).toBeVisible();
  // Number, steps and cases as the fixture's expectations work them out by hand.
  const expected: [number, number, number][] = [[1, 10, 4], [2, 3, 2], [3, 1, 1], [4, 2, 1], [5, 1, 1]];
  for (const [number, steps, cases] of expected) {
    const row = resources.locator("tbody tr").filter({ hasText: names.get(number)! });
    await expect(row.locator("td").nth(0)).toHaveText(String(steps));
    await expect(row.locator("td").nth(2)).toHaveText(String(cases));
  }
  await expect(page.getByRole("table", { name: "Handovers from the resource of the row to that of the column" })).toBeVisible();
  await audit(page, "organization-analysis");

  // The steps of one resource open its cases, which do not add up to them: the page says so.
  await press(page, resources.locator("tbody tr").filter({ hasText: names.get(1)! }).locator("td").nth(0).getByRole("link"));
  await expect(rows(page)).toHaveCount(4);
  await expect(
    page.getByText(`${names.get(1)} has 10 steps in these 4 cases. This list does not show how many of a case's steps are ${names.get(1)}'s; the events of a case show them.`),
  ).toBeVisible();
  await audit(page, "organization-cases-of-resource");

  await page.goto(`/organization/${id}/resources/1`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(names.get(1)!);
  await expect(page.getByText("shares a case with 4 resources")).toBeVisible();
  await expect(rows(page)).toHaveCount(4);
  await expect(page.getByText(WORKLOAD)).toBeVisible();
  await audit(page, "organization-resource");

  await page.goto(`/organization/${id}/handovers?from=1`);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Handovers from ${names.get(1)}`);
  await expect(rows(page)).toHaveCount(4);
  await audit(page, "organization-handovers");
  await page.goto(`/organization/${id}/handovers?to=1`);
  await expect(page.getByText("No handovers", { exact: true })).toBeVisible();
  await audit(page, "organization-handovers-empty");

  await page.goto(`/organization/${id}/cases?pair_class=handover`);
  await expect(page.getByText("The 5 pairs are the sum of the last column over these 4 cases.")).toBeVisible();
  await expect(rows(page)).toHaveCount(4);
  expect(await lastColumnSum(page)).toBe(5);
  await page.goto(`/organization/${id}/cases?unattributed_step=true`);
  await expect(rows(page)).toHaveCount(4);
  expect(await lastColumnSum(page)).toBe(7);
  await audit(page, "organization-cases-summed");
  await page.goto(`/organization/${id}/cases?returns=returns`);
  await expect(page.getByText("No cases", { exact: true })).toBeVisible();
  await audit(page, "organization-cases-empty");

  await page.goto(`/organization/${id}/case?case=INC-1`);
  await expect(page.getByText("5 completed activities, 2 of them name a resource; 2 resources")).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Handovers of this case" }).getByRole("listitem"),
  ).toHaveText([`record 3, ${names.get(1)}, to record 4, ${names.get(2)}`]);
  await audit(page, "organization-case");
  await press(page, page.getByRole("link", { name: "Events of this case" }));
  await expect(page).toHaveURL(new RegExp(`/datasets/${datasets.tiny}\\?case=INC-1`));
  await expect(page.getByRole("row").filter({ hasText: names.get(2)! }).first()).toBeVisible();

  await page.goto(`/organization/${id}/case?case=nothing`);
  await expect(page.getByText("This result has no such case")).toBeVisible();
  await page.goto(`/organization/${id}/cases?resource=99`);
  await expect(page.getByText("This result has no such resource")).toBeVisible();
  await audit(page, "organization-cases-unknown-resource");
  await page.goto(`/organization/${id}/cases?returns=sometimes`);
  await expect(page.getByRole("alert").filter({ hasText: "cannot be read" })).toHaveText(
    "This address cannot be read. Correct return class",
  );
  await audit(page, "organization-cases-unreadable");

  await page.goto(`/datasets/${datasets.tiny}`);
  await expect(
    region(page, "Resources and handovers").getByRole("link", {
      name: "5 resources, 5 handovers in 4 cases with a completed activity",
    }),
  ).toBeVisible();
  await audit(page, "organization-dataset");
});

test("the ITSM log: the figures of the specification, reconciled with their lists", async ({ page, request }) => {
  test.setTimeout(600_000);
  const id = await analyse(page, datasets.itsm);
  results.itsm = id;
  await expect(summary(page, "What was counted")).toHaveText(
    "Of 100 cases, 100 have a completed activity and 0 have none. All 571 events are completed activities; " +
      "396 name a resource and 175 do not, in 100 cases.",
  );
  await expect(summary(page, "Neighbouring steps")).toHaveText(
    "Between neighbouring steps of a case there are 471 pairs. 110 are handovers, in 100 cases: the two steps " +
      "name different resources. 171 stay with the same resource, in 79 cases. In 190 a resource is not " +
      "recorded, in 100 cases. In 0 the order of the steps is not recorded.",
  );
  await expect(summary(page, "Returns")).toHaveText(
    "Of the 100 cases with a step that names a resource, 1 returns to a resource, 0 may return (the order of " +
      "their steps is not recorded) and 99 do not.",
  );
  const names = await labels(request, id);
  expect(names.size).toBe(5);
  const resources = await get<{ items: { steps: number; cases: number; resource: { number: number } }[] }>(
    request,
    `/organization-results/${id}/resources`,
  );
  expect(resources.items.reduce((sum, item) => sum + item.steps, 0)).toBe(396);
  const pairs = await get<{ items: { handovers_ab: number; handovers_ba: number }[] }>(
    request,
    `/organization-results/${id}/pairs`,
  );
  expect(pairs.items.reduce((sum, p) => sum + p.handovers_ab + p.handovers_ba, 0)).toBe(110);
  await audit(page, "organization-itsm");

  await page.goto(`/organization/${id}?handovers=true`);
  await expect(rows(region(page, "Handovers and common cases")).last()).toBeVisible();
  await page.goto(`/organization/${id}/cases?pair_class=same_resource`);
  await expect(page.getByText("The 171 pairs are the sum of the last column over these 79 cases.")).toBeVisible();
  await expect(rows(page)).toHaveCount(79);
  expect(await lastColumnSum(page)).toBe(171);
  await page.goto(`/organization/${id}/cases?returns=none`);
  await expect(rows(page)).toHaveCount(99);
  for (const item of resources.items) {
    await page.goto(`/organization/${id}/cases?resource=${item.resource.number}`);
    await expect(rows(page)).toHaveCount(Math.min(item.cases, 100));
  }
});

test("steps at one instant: bounds, least numbers and a return that may be", async ({ page, request }) => {
  test.setTimeout(600_000);
  const id = await analyse(page, datasets.instant);
  await expect(summary(page, "Neighbouring steps")).toHaveText(
    "Between neighbouring steps of a case there are 12 pairs. 1 is a handover, in 1 case: the two steps name " +
      "different resources. 2 stay with the same resource, in 2 cases. In 3 a resource is not recorded, in 1 " +
      "case. In 6 the order of the steps is not recorded. Steps recorded at the same instant have no recorded " +
      "order, so 6 pairs, in 2 cases, cannot be read. The log holds at least 1 and at most 7 handovers. These " +
      "are bounds: the number lies between them and need not reach either.",
  );
  await expect(page.getByText(LEAST).first()).toBeVisible();
  const names = await labels(request, id);
  await audit(page, "organization-instant");

  for (const address of [`/organization/${id}/resources/3`, `/organization/${id}/handovers?from=1`, `/organization/${id}/cases`]) {
    await page.goto(address);
    await expect(page.getByText(LEAST)).toBeVisible();
  }
  await page.goto(`/organization/${id}/case?case=C1`);
  await expect(page.getByText(LEAST)).toBeVisible();
  await expect(page.getByText("May return: order not recorded")).toBeVisible();
  await expect(page.getByRole("link", { name: names.get(3)!, exact: true })).toBeVisible();
  await expect(page.getByText(RETURN)).toBeVisible();
  await audit(page, "organization-case-may-return");

  await page.goto(`/datasets/${datasets.instant}`);
  await expect(
    region(page, "Resources and handovers").getByRole("link", {
      name:
        "3 resources, at least 1 handover in 4 cases with a completed activity; " +
        "the order of 6 neighbouring pairs is not recorded",
    }),
  ).toBeVisible();
});

// The browser's own requests are answered with a refusal or a failure; the server is untouched.
test("the read-only demo and a list that did not load are said", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto(`/datasets/${datasets.tiny}`);
  await page.route("**/api/v1/datasets/*/organization", (route) =>
    route.fulfill({
      status: 403,
      contentType: "application/problem+json",
      body: JSON.stringify({ type: "urn:pulse:problem:demo-read-only", title: "Read-only demo", status: 403 }),
    }),
  );
  await press(page, page.getByRole("button", { name: "Analyse resources" }));
  await expect(page.getByText("This demo shows prepared results only")).toBeVisible();
  await audit(page, "organization-demo");

  await page.route(/\/api\/v1\/organization-results\/[^/]+\/cases/, (route) =>
    route.fulfill({
      status: 503,
      contentType: "application/problem+json",
      body: JSON.stringify({ title: "Query timeout", status: 503, detail: "The query was stopped." }),
    }),
  );
  await page.goto(`/organization/${results.tiny}/cases`);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByText("No cases", { exact: true })).toHaveCount(0);
  await audit(page, "organization-cases-failed");
});

test("the ITSM log: every figure of the resources, pairs and matrix against the list it opens", async ({ page }) => {
  test.setTimeout(600_000);
  const id = results.itsm!;
  await page.goto(`/organization/${id}`);
  const resources = region(page, "Resources");
  const pairs = region(page, "Handovers and common cases");
  const pairRows = pairs
    .locator("table")
    .filter({ has: page.getByRole("columnheader", { name: "Cases with both" }) })
    .locator("tbody tr");
  const matrix = pairs.getByRole("table", { name: "Handovers from the resource of the row to that of the column" });
  await expect(rows(resources)).toHaveCount(5);
  await expect(matrix).toBeVisible();
  await expect(pairs.getByText(/ shown · end of list$/)).toBeVisible();

  // Of each resource: cases, gives, receives and the two figures on returns. The column of steps opens
  // the cases of the resource, whose list is not as long as the figure; the share opens nothing.
  const figures: { href: string; value: number }[] = [];
  for (const row of await rows(resources).all()) {
    for (const column of [2, 3, 4, 5, 6]) figures.push(await figure(row.locator("td").nth(column)));
  }
  // Of each pair: the handovers in each direction and the cases with both.
  const handovers = new Map<string, number>();
  for (const row of await pairRows.all()) {
    for (const column of [1, 2]) {
      const found = await figure(row.locator("td").nth(column));
      handovers.set(found.href, found.value);
      figures.push(found);
    }
    figures.push(await figure(row.locator("td").nth(3)));
  }
  expect([...handovers.values()].reduce((sum, value) => sum + value, 0)).toBe(110);
  // A cell of the matrix says what the same direction says among the pairs, and none is left out.
  const cells = matrix.getByRole("link");
  await expect(cells).toHaveCount([...handovers.values()].filter((value) => value > 0).length);
  for (const cell of await cells.all()) {
    const href = (await cell.getAttribute("href"))!;
    expect(Number(await cell.innerText()), href).toBe(handovers.get(href));
  }

  for (const { href, value } of figures) expect(await listed(page, href), href).toBe(value);

  // The figures of the sentences above the tables.
  for (const [query, cases, sum] of [
    ["pair_class=handover", 100, 110],
    ["pair_class=resource_not_recorded", 100, 190],
    ["unattributed_step=true", 100, 175],
  ] as const) {
    expect(await listed(page, `/organization/${id}/cases?${query}`), query).toBe(cases);
    expect(await lastColumnSum(page), query).toBe(sum);
  }
  expect(await listed(page, `/organization/${id}/cases?returns=returns`)).toBe(1);
  expect(await listed(page, `/organization/${id}/cases`)).toBe(100);
});

test("itsm-tiny by keyboard alone: from the analysis to a resource, a handover, its case and the events", async ({ page, request }) => {
  test.setTimeout(300_000);
  const id = results.tiny!;
  const name = (await labels(request, id)).get(1)!;
  await page.goto(`/organization/${id}`);
  await press(page, region(page, "Resources").getByRole("link", { name, exact: true }));
  await expect(page).toHaveURL(new RegExp(`/organization/${id}/resources/1$`));
  await press(page, page.getByRole("link", { name: "4 handovers", exact: true }));
  await expect(page).toHaveURL(new RegExp(`/organization/${id}/handovers\\?from=1$`));
  await expect(rows(page)).toHaveCount(4);
  await press(page, rows(page).getByRole("link", { name: "INC-1", exact: true }));
  await expect(page).toHaveURL(new RegExp(`/organization/${id}/case\\?case=INC-1$`));
  await press(page, page.getByRole("link", { name: "Events of this case" }));
  await expect(page).toHaveURL(new RegExp(`/datasets/${datasets.tiny}\\?case=INC-1`));
});

test("after the dataset is deleted, its analysis is not found", async ({ page, request }) => {
  await removeDataset(request, datasets.tiny);
  datasets.tiny = "";
  const response = await page.goto(`/organization/${results.tiny}`);
  expect(response?.status()).toBe(404);
  await audit(page, "organization-deleted");
});
