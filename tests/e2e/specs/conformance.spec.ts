import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { type APIRequestContext, expect, type Locator, type Page, test } from "@playwright/test";

import { API_URL } from "../playwright.config";
import {
  checkConformance,
  importCsv,
  importModel,
  removeDataset,
  removeModel,
  sample,
  walkLog,
} from "../support/models";

// The noisy ITSM log against the ITSM scenario's model. The verdict counts are those of
// datasets/synthetic/itsm-noisy/conformance-truth.json, written by hand: 100 cases, all with a
// completed activity; 27 deviating, 6 of them maybe incomplete; 20 undetermined, all because an
// order is not recorded; the other 53 conform.
//
// Answered in the browser, because the server cannot be made to say it without changing its
// settings: the demo refusal, the refusal of a dataset over the event limit, lists that fail,
// and the states of a job after its page has loaded (running, then failed).
//
// Not covered here: a failed job as the server first renders it, a job that is still waiting
// for a worker, a result where a limit was reached or a case has no completed activity, a
// result of an earlier version, and a second page of any list.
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
const MODEL = sample("reference-models/itsm.json").toString();
const REFUSED = sample("conformance-fixtures/refused-empty-block/model.json").toString();

const VERDICTS =
  "Of 100 cases, 100 have a completed activity and 0 have none. Of those 100: 53 conform. " +
  "27 deviate: 6 may be incomplete, 21 cannot be completed. 20 are undetermined: " +
  "20 because an order is not recorded, 0 because a limit was reached.";

let datasetId = "";
let resultId = "";
// Only the models that an import of this run stored (201); one that was there before stays.
const stored = new Set<string>();

test.beforeAll(async ({ request }) => {
  datasetId = await importCsv(request, `e2e-conformance-${Date.now()}`, sample("itsm-noisy/events.csv"), MAPPING);
});

// The dataset goes first: its results leave with it, and then nothing names the models.
test.afterAll(async ({ request }) => {
  if (datasetId) await removeDataset(request, datasetId);
  for (const id of stored) await removeModel(request, id);
});

async function useModel(request: APIRequestContext, document: string): Promise<string> {
  const { id, created } = await importModel(request, document);
  if (created) stored.add(id);
  return id;
}

/**
 * The ITSM model with one activity of its own after it: another model, which only its maker
 * names. A new name alone would not be one, since the name is not part of a model's identity
 * (ADR-0044).
 */
function ownModel(name: string): string {
  const document = JSON.parse(MODEL) as { model: unknown };
  return JSON.stringify({ ...document, name, model: { sequence: [document.model, { activity: name }] } });
}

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

const region = (page: Page, name: string) => page.getByRole("region", { name, exact: true });
const importButton = (page: Page) => page.getByRole("button", { name: "Import model" });

/** Writes a document into the text area with the keyboard, replacing what it held. */
async function write(page: Page, document: string) {
  const area = page.getByRole("textbox", { name: "Model document" });
  await reach(page, area);
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.press("Delete");
  await page.keyboard.insertText(document);
}

test("import a model, check the noisy log against it, and read the result", async ({ page }) => {
  test.setTimeout(240_000);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/datasets/${datasetId}`);
  await expect(region(page, "Conformance").getByText("No check yet")).toBeVisible();
  await audit(page, "conformance-dataset-empty");

  // Without a model the section asks for one first; with models it links to the list.
  const first = page.getByRole("link", { name: /^(Import a reference model first|Reference models)$/ });
  await press(page, first, "Enter");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reference models");
  await audit(page, "conformance-models");

  await write(page, REFUSED);
  await press(page, importButton(page), "Enter");
  await expect(page.getByRole("alert").filter({ hasText: "has no part" })).toHaveText(
    "The block at /model has no part.",
  );
  await audit(page, "conformance-model-refused");

  await write(page, MODEL);
  const imported = page.waitForResponse(
    (response) => response.url().endsWith("/api/v1/reference-models") && response.request().method() === "POST",
  );
  await press(page, importButton(page), "Enter");
  const status = (await imported).status();
  await expect(page).toHaveURL(/\/reference-models\/[0-9a-f-]{36}$/);
  const modelId = page.url().split("/").at(-1)!;
  if (status === 201) stored.add(modelId);
  await expect(page.getByRole("list", { name: "Outline of the model" })).toContainText("Register incident");
  await audit(page, "conformance-model");

  await page.goto(`/datasets/${datasetId}`);
  const choice = page.getByRole("combobox", { name: "Reference model" });
  await reach(page, choice);
  await page.keyboard.type("Incident management");
  await expect(choice.locator("option:checked")).toHaveText("Incident management");
  await press(page, page.getByRole("button", { name: "Check against this model" }), "Enter");
  await page.waitForURL(/\/conformance(-jobs)?\//);
  if (page.url().includes("/conformance-jobs/")) {
    const open = page.getByRole("link", { name: "Open the result" });
    await expect(open).toBeVisible({ timeout: 120_000 });
    await audit(page, "conformance-job");
    await press(page, open, "Enter");
  }
  await expect(page).toHaveURL(/\/conformance\/[0-9a-f-]{36}$/);
  resultId = page.url().split("/").at(-1)!;

  await expect(region(page, "Verdicts").locator("p").first()).toHaveText(VERDICTS);
  await expect(region(page, "Verdicts")).toContainText("it does not show that the work itself went wrong");
  const fitness = region(page, "Fitness");
  await expect(fitness).toContainText("Case fitness: 53 of 80 decided cases conform.");
  await expect(fitness).toContainText(
    "Counting the 20 undetermined cases either way, between 53 and 73 of the 100 cases with a completed activity conform.",
  );
  await audit(page, "conformance-result");

  await press(page, page.getByRole("heading", { level: 1 }).getByRole("link", { name: "Incident management" }), "Enter");
  await expect(page).toHaveURL(new RegExp(`/reference-models/${modelId}$`));
  await expect(page.getByText(/This model has [\d,]+ results?\. A result leaves only with its dataset/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Delete model" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: /^Result of / }).first()).toBeVisible();
  await audit(page, "conformance-model-in-use");

  await page.goto(`/datasets/${datasetId}`);
  await expect(region(page, "Conformance")).toContainText(
    "53 conforming, 27 deviating (6 may be incomplete, 21 cannot be completed), " +
      "20 undetermined (20 order not recorded, 0 not checked) of 100 cases with a completed activity",
  );
  await audit(page, "conformance-dataset");
});

// The browser's own requests are answered with a refusal or a failure; the server is untouched.
test("the read-only demo and a list that did not load are said, not shown as empty", async ({ page, request }) => {
  test.setTimeout(180_000);
  const id = await useModel(request, MODEL);
  // The page of one model has to have a result to list, also when this test runs alone.
  await checkConformance(request, datasetId, id);
  const demo = {
    status: 403,
    contentType: "application/problem+json",
    body: JSON.stringify({ type: "urn:pulse:problem:demo-read-only", title: "Read-only demo", status: 403 }),
  };
  const refused = "This demo shows prepared results only";

  await page.goto(`/datasets/${datasetId}`);
  await page.route("**/api/v1/datasets/*/conformance", (route) => route.fulfill(demo));
  await press(page, page.getByRole("button", { name: "Check against this model" }), "Enter");
  await expect(page.getByText(refused)).toBeVisible();
  await audit(page, "conformance-demo-check");

  const tooLarge = {
    status: 422,
    contentType: "application/problem+json",
    body: JSON.stringify({
      type: "urn:pulse:problem:dataset-too-large",
      title: "Dataset exceeds the conformance limit",
      status: 422,
      detail: "The limit is 5.",
    }),
  };
  await page.goto(`/datasets/${datasetId}`);
  await page.route("**/api/v1/datasets/*/conformance", (route) => route.fulfill(tooLarge));
  await press(page, page.getByRole("button", { name: "Check against this model" }), "Enter");
  await expect(page.getByText("The limit is 5.")).toBeVisible();
  await audit(page, "conformance-dataset-too-large");

  await page.route("**/api/v1/reference-models", (route) =>
    route.request().method() === "POST" ? route.fulfill(demo) : route.continue(),
  );
  await page.goto("/reference-models");
  await write(page, MODEL);
  await press(page, importButton(page), "Enter");
  await expect(page.getByText(refused)).toBeVisible();
  await audit(page, "conformance-demo-import");

  const down = {
    status: 503,
    contentType: "application/problem+json",
    body: JSON.stringify({ title: "Query timeout", status: 503, detail: "The query was stopped." }),
  };
  await page.route(/\/api\/v1\/reference-models\?/, (route) => route.fulfill(down));
  await page.goto("/reference-models");
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByText("No reference models", { exact: true })).toHaveCount(0);
  await audit(page, "conformance-models-failed");

  await page.route(/\/api\/v1\/reference-models\/[^/]+\/conformance/, (route) => route.fulfill(down));
  await page.goto(`/reference-models/${id}`);
  await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
  await expect(page.getByText("No results", { exact: true })).toHaveCount(0);
  await audit(page, "conformance-model-results-failed");
});

test("the confirmation of a deletion, by keyboard", async ({ page, request }) => {
  test.setTimeout(120_000);
  // A model of this run alone, so that nothing names it and it may be deleted.
  const name = `e2e deletion ${Date.now()}`;
  const id = await useModel(request, ownModel(name));
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/reference-models/${id}`);

  const open = page.getByRole("button", { name: "Delete model" });
  const keep = page.getByRole("button", { name: "Keep model" });
  await press(page, open, "Enter");
  await expect(keep).toBeFocused();
  await audit(page, "conformance-model-delete-confirm");
  await press(page, keep, "Enter");
  await expect(open).toBeFocused();

  await page.keyboard.press("Enter");
  await press(page, page.getByRole("button", { name: "Delete permanently" }), "Enter");
  await expect(page).toHaveURL(/\/reference-models$/);
  // Only a loaded list can say that the model is not in it.
  await expect(page.getByText(/\d+ shown/)).toBeVisible();
  await expect(page.getByRole("link", { name })).toHaveCount(0);
});

// The page of a job is rendered by the server, so the job has to be unfinished when it loads: a
// log of 100,000 events keeps the worker busy long enough. From then on the browser's own
// requests for the job are answered here, which holds it running and then fails it.
test("a running job and a failed job", async ({ page, request }) => {
  test.setTimeout(600_000);
  // A model of this test alone: publishing this check holds its model for seconds, and a deletion
  // of the shared model that another test asks for in that time would answer 503 (TB-45).
  const id = await useModel(request, ownModel(`e2e large check ${Date.now()}`));
  const log = walkLog({ activities: 8, successors: 3, cases: 5_000, eventsPerCase: 20, seed: 7 });
  const large = await importCsv(request, `e2e-conformance-large-${Date.now()}`, log);
  try {
    const requested = await request.post(`${API_URL}/api/v1/datasets/${large}/conformance`, {
      data: { model_id: id },
    });
    expect(requested.status()).toBe(202);
    const job = (await requested.json()) as { id: string };
    let status = "running";
    await page.route(`**/api/v1/conformance-jobs/${job.id}`, (route) =>
      route.fulfill({
        json: {
          ...job,
          status,
          error: status === "failed" ? { code: "internal_error", detail: "The check could not be completed." } : null,
        },
      }),
    );
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`/conformance-jobs/${job.id}`);
    await expect(page.getByText("Checking", { exact: true })).toBeVisible();
    await audit(page, "conformance-job-running");

    status = "failed";
    await expect(page.getByRole("alert").filter({ hasText: "The job failed" })).toBeVisible();
    await expect(page.getByRole("link", { name: "The model of this check" })).toBeVisible();
    await audit(page, "conformance-job-failed");

    // The real job ends before its dataset is removed.
    await expect
      .poll(
        async () => ((await (await request.get(`${API_URL}/api/v1/conformance-jobs/${job.id}`)).json()) as { status: string }).status,
        { timeout: 300_000 },
      )
      .toMatch(/^(completed|failed)$/);
  } finally {
    await removeDataset(request, large);
  }
});

test("after the dataset is deleted, its result is not found", async ({ page, request }) => {
  if (!resultId) resultId = (await checkConformance(request, datasetId, await useModel(request, MODEL))).resultId;
  await removeDataset(request, datasetId);
  datasetId = "";
  const response = await page.goto(`/conformance/${resultId}`);
  expect(response?.status()).toBe(404);
  await audit(page, "conformance-deleted");
});
