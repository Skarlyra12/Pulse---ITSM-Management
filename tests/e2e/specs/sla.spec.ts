import { expect, type Page, test } from "@playwright/test";

import { importCsv, removeDataset, sample } from "../support/models";
import {
  audit,
  importRule,
  MAPPING,
  openResult,
  press,
  removeRule,
  rows,
} from "../support/organization";

// The committed logs and rules: itsm-tiny with its two rules on a priority, itsm-small (the ITSM log that the
// interface specification quotes) with "P1 resolved within 4 hours", and the fixture
// end-at-start-instant, whose log has steps at one instant. The expected numbers are those of the
// hand-written expectations of each fixture. No page of an evaluation shows a resource.
//
// Answered in the browser: the demo refusal. Not reached here: a job that fails or is still
// running, a rule in use by a live job, a result of an earlier version, an evaluation without a
// decided case and a second page of any list (component or library tests, or none).
test.describe.configure({ mode: "serial" });

const WHAT =
  "A verdict compares the recorded events with the rule. A breach shows that the record holds no end within " +
  "the limit; it does not show why, and a step can happen without being recorded.";
const TIME =
  "Time is counted around the clock, in UTC. Working hours, holidays and pauses are not taken into account.";

const datasets: Record<"tiny" | "itsm" | "instant", string> = { tiny: "", itsm: "", instant: "" };
const rules: Record<string, { id: string; name: string; created: boolean }> = {};
const results: Record<string, string> = {};

const RULE_FILES = {
  p1: "sla-fixtures/tiny/rule-p1-within-4h.json",
  p2: "sla-fixtures/tiny/rule-p2-within-90m.json",
  instant: "sla-fixtures/end-at-start-instant/rule.json",
};

test.beforeAll(async ({ request }) => {
  const stamp = Date.now();
  datasets.tiny = await importCsv(request, `e2e-sla-tiny-${stamp}`, sample("itsm-tiny/events.csv"), MAPPING);
  datasets.itsm = await importCsv(request, `e2e-sla-itsm-${stamp}`, sample("itsm-small/events.csv"), MAPPING);
  datasets.instant = await importCsv(
    request,
    `e2e-sla-instant-${stamp}`,
    sample("sla-fixtures/end-at-start-instant/events.csv"),
    MAPPING,
  );
});

// The datasets first: their evaluations leave with them. A rule that was there before stays.
test.afterAll(async ({ request }) => {
  for (const id of Object.values(datasets)) if (id) await removeDataset(request, id);
  for (const rule of Object.values(rules)) if (rule.created) await removeRule(request, rule.id);
});

const region = (page: Page, name: string) => page.getByRole("region", { name, exact: true });
const verdicts = (page: Page) => region(page, "Verdicts").locator("p").first();
const compliance = (page: Page) => region(page, "Compliance");

async function evaluate(page: Page, datasetId: string, ruleName: string): Promise<string> {
  await page.goto(`/datasets/${datasetId}`);
  const choice = page.getByRole("combobox", { name: "SLA rule" });
  await choice.focus();
  await page.keyboard.type(ruleName);
  await expect(choice.locator("option:checked")).toHaveText(ruleName);
  await press(page, page.getByRole("button", { name: "Evaluate this rule" }));
  return openResult(page, /\/organization-jobs\/[0-9a-f-]{36}$/, /\/sla\/[0-9a-f-]{36}$/);
}

/** Each figure of "Cases by verdict" against the rows of its list; together they are all the cases. */
async function reconciled(page: Page, resultId: string, cases: number) {
  await page.goto(`/sla/${resultId}`);
  const links = region(page, "Cases by verdict").getByRole("link");
  await expect(links).toHaveCount(9);
  const figures = await links.evaluateAll((all) =>
    all.map((link) => ({ href: link.getAttribute("href")!, text: link.textContent! })),
  );
  let sum = 0;
  for (const { href, text } of figures) {
    const value = Number(text.split(": ").at(-1)!.replaceAll(",", ""));
    await page.goto(href);
    if (value === 0) await expect(page.getByText("No cases", { exact: true }), text).toBeVisible();
    else await expect(rows(page), text).toHaveCount(value);
    sum += value;
  }
  expect(sum).toBe(cases);
}

test("import a rule by keyboard, with a refusal first, and read it", async ({ page, request }) => {
  test.setTimeout(300_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/sla-rules");
  await audit(page, "sla-rules");
  const area = page.getByRole("textbox", { name: "Rule document" });
  const importButton = page.getByRole("button", { name: "Import rule" });
  await area.focus();
  await page.keyboard.insertText(sample("sla-fixtures/rules/refused-too-many-values/rule.json").toString());
  await press(page, importButton);
  await expect(page.getByRole("alert").filter({ hasText: "values" })).toHaveText(
    "The condition at /applies_to/0 has 51 values; the limit is 50.",
  );
  await audit(page, "sla-rule-refused");

  await area.focus();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.insertText(sample(RULE_FILES.p1).toString());
  const imported = page.waitForResponse(
    (response) => response.url().endsWith("/api/v1/sla-rules") && response.request().method() === "POST",
  );
  await press(page, importButton);
  const status = (await imported).status();
  await expect(page).toHaveURL(/\/sla-rules\/[0-9a-f-]{36}$/);
  const id = new URL(page.url()).pathname.split("/").at(-1)!;
  const again = await importRule(request, sample(RULE_FILES.p1));
  rules.p1 = { ...again, id, created: status === 201 };
  for (const [key, file] of [["p2", RULE_FILES.p2], ["instant", RULE_FILES.instant]] as const) {
    rules[key] = await importRule(request, sample(file));
  }

  await expect(page.getByText("Applies to cases whose first Register incident records priority as P1.")).toBeVisible();
  await expect(
    page.getByText(
      "The clock starts at the first completed Register incident and stops at the first completed Resolve after it.",
    ),
  ).toBeVisible();
  await expect(page.getByText("The limit is 4 h (14,400 seconds), counted around the clock.")).toBeVisible();
  await audit(page, "sla-rule");
});

test("the ITSM log against P1 within 4 hours, reconciled with its cases", async ({ page }) => {
  test.setTimeout(600_000);
  results.itsm = await evaluate(page, datasets.itsm, rules.p1!.name);
  const id = results.itsm;
  await expect(verdicts(page)).toHaveText(
    "Of 100 cases, 100 have a completed Register incident and 0 have none. The rule applies to 6 of them and " +
      "does not apply to 94: 93 record another value, and 1 does not record it. Of the 6: 3 are met. 3 are " +
      "breached: 3 with an end after the limit, 0 without a recorded end. 0 are open. 0 are undetermined " +
      "because an order is not recorded.",
  );
  await expect(compliance(page)).toContainText("3 of 6 decided cases are met.");
  await expect(compliance(page)).toContainText(
    "No case is open or undetermined for an order, so this is also the share of all cases the rule applies to.",
  );
  await expect(page.getByText(WHAT)).toBeVisible();
  await expect(page.getByText(TIME)).toBeVisible();
  // An evaluation shows no resource, so it carries no notice of pseudonyms in either mode.
  await expect(page.getByText(/Pseudonyms are not anonymity/)).toHaveCount(0);
  await audit(page, "sla-result");

  const lists: [string, number][] = [
    ["verdict=met", 3],
    ["verdict=breached&detail=end_recorded", 3],
    ["applies=yes", 6],
    ["applies=no", 94],
    ["verdict=not_applicable&detail=other_value", 93],
    ["verdict=not_applicable&detail=attribute_not_recorded", 1],
    ["", 100],
  ];
  for (const [query, count] of lists) {
    await page.goto(`/sla/${id}/cases${query ? `?${query}` : ""}`);
    await expect(rows(page), query).toHaveCount(count);
  }
  await audit(page, "sla-cases");
  await page.goto(`/sla/${id}/cases?verdict=no_start`);
  await expect(page.getByText("No cases", { exact: true })).toBeVisible();
  await audit(page, "sla-cases-empty");
  await page.goto(`/sla/${id}/cases?verdict=late`);
  await expect(page.getByRole("alert").filter({ hasText: "cannot be read" })).toHaveText(
    "This address cannot be read. Correct verdict",
  );
  await audit(page, "sla-cases-unreadable");

  await page.goto(`/datasets/${datasets.itsm}`);
  await expect(
    region(page, "Service levels").getByRole("link", {
      name: "3 met, 3 breached (0 without a recorded end), 0 open, 0 undetermined for an order, of 6 cases the rule applies to",
    }),
  ).toBeVisible();
  await audit(page, "sla-dataset");
});

test("itsm-tiny against the two rules that name a priority", async ({ page }) => {
  test.setTimeout(600_000);
  const p1 = await evaluate(page, datasets.tiny, rules.p1!.name);
  results.p1 = p1;
  await expect(verdicts(page)).toHaveText(
    "Of 4 cases, 4 have a completed Register incident and 0 have none. The rule applies to 1 of them and does " +
      "not apply to 3: 2 record another value, and 1 does not record it. Of the 1: 1 is met. 0 are breached: 0 " +
      "with an end after the limit, 0 without a recorded end. 0 are open. 0 are undetermined because an order " +
      "is not recorded.",
  );
  await expect(compliance(page)).toContainText("1 of 1 decided case is met.");
  await page.goto(`/sla/${p1}/cases?verdict=met`);
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page)).toContainText("record 20, 2026-03-02 10:30:00");
  await expect(rows(page)).toContainText("record 23, 2026-03-02 12:30:00");
  await expect(rows(page)).toContainText("2 h of 4 h");
  await press(page, rows(page).getByRole("link", { name: "INC-4" }));
  await expect(page).toHaveURL(new RegExp(`/datasets/${datasets.tiny}\\?case=INC-4`));

  const p2 = await evaluate(page, datasets.tiny, rules.p2!.name);
  await page.goto(`/sla/${p2}/cases?verdict=breached`);
  await expect(rows(page)).toHaveCount(1);
  await expect(rows(page)).toContainText("INC-1");
  await expect(rows(page)).toContainText("record 4, 2026-03-02 11:00:00");
  await expect(rows(page)).toContainText("2 h of 1 h 30 min");
});

test("steps at one instant: open and undetermined cases beside the rate", async ({ page }) => {
  test.setTimeout(600_000);
  const id = await evaluate(page, datasets.instant, rules.instant!.name);
  results.instant = id;
  await expect(compliance(page)).toContainText("2 of 2 decided cases are met.");
  await expect(compliance(page)).toContainText(
    "Counting the 0 open cases and the 4 undetermined for an order either way, between 2 and 6 of the 6 cases " +
      "the rule applies to are met.",
  );
  await audit(page, "sla-result-instant");
  await page.goto(`/sla/${id}/cases?verdict=undetermined&detail=order`);
  await expect(rows(page)).toHaveCount(4);
  await expect(rows(page).first()).toContainText(
    "A Resolve is recorded at the same instant as the first Register incident. If it came after, the limit is met",
  );
  await page.goto(`/sla/${id}/cases?verdict=met`);
  await expect(rows(page)).toHaveCount(2);
  await expect(rows(page).first()).toContainText("so the limit is met in whichever order they happened.");
  await audit(page, "sla-cases-instant");
});

test("every figure of the verdicts opens a list of that length, and they add up to the cases", async ({ page }) => {
  test.setTimeout(600_000);
  await reconciled(page, results.itsm!, 100);
  await reconciled(page, results.p1!, 4);
  await reconciled(page, results.instant!, 6);
});

test("by keyboard alone: from an evaluation to the cases of a verdict and the events of one", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto(`/sla/${results.p1}`);
  await press(page, region(page, "Cases by verdict").getByRole("link", { name: "Met: 1", exact: true }));
  await expect(page).toHaveURL(new RegExp(`/sla/${results.p1}/cases\\?verdict=met$`));
  await press(page, rows(page).getByRole("link", { name: "INC-4", exact: true }));
  await expect(page).toHaveURL(new RegExp(`/datasets/${datasets.tiny}\\?case=INC-4`));
});

test("by keyboard alone: a rule that nothing names is asked about, kept, then deleted", async ({ page, request }) => {
  test.setTimeout(180_000);
  // A name and a limit of its own: a rule that was not there, so deleting it takes nothing from anyone.
  const stamp = Date.now();
  const changed = {
    ...(JSON.parse(sample(RULE_FILES.p1).toString()) as object),
    name: `e2e-delete-${stamp}`,
    within_seconds: 1_000_000 + (stamp % 1_000_000),
  };
  const rule = await importRule(request, Buffer.from(JSON.stringify(changed)));
  expect(rule.created).toBe(true);
  rules.deletable = rule;

  await page.goto("/sla-rules");
  await press(page, page.getByRole("link", { name: rule.name, exact: true }));
  await expect(page).toHaveURL(new RegExp(`/sla-rules/${rule.id}$`));
  const opener = page.getByRole("button", { name: "Delete rule" });
  const keeper = page.getByRole("button", { name: "Keep rule" });
  await press(page, opener);
  await expect(keeper).toBeFocused();
  await audit(page, "sla-rule-delete-confirm");
  await press(page, keeper);
  await expect(opener).toBeFocused();
  await press(page, opener);
  await press(page, page.getByRole("button", { name: "Delete permanently" }));
  await expect(page).toHaveURL(/\/sla-rules$/);
  await expect(page.getByText(/^\d+ shown/)).toBeVisible();
  await expect(page.getByRole("link", { name: rule.name, exact: true })).toHaveCount(0);
});

test("a rule with evaluations stays; the demo refuses; a deleted dataset takes its results", async ({ page, request }) => {
  test.setTimeout(180_000);
  await page.goto(`/sla-rules/${rules.p1!.id}`);
  await expect(page.getByText(/This rule has \d+ evaluations?\. An evaluation leaves only with its dataset/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Delete rule" })).toHaveCount(0);
  await audit(page, "sla-rule-in-use");

  await page.goto(`/datasets/${datasets.tiny}`);
  await page.route("**/api/v1/datasets/*/sla", (route) =>
    route.fulfill({
      status: 403,
      contentType: "application/problem+json",
      body: JSON.stringify({ type: "urn:pulse:problem:demo-read-only", title: "Read-only demo", status: 403 }),
    }),
  );
  await press(page, page.getByRole("button", { name: "Evaluate this rule" }));
  await expect(page.getByText("This demo shows prepared results only")).toBeVisible();
  await audit(page, "sla-demo");

  await removeDataset(request, datasets.instant);
  datasets.instant = "";
  const response = await page.goto(`/sla/${results.instant}`);
  expect(response?.status()).toBe(404);
  await audit(page, "sla-deleted");
});
