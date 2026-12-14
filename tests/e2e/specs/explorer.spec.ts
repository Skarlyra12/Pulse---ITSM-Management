import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

import { discover, importCsv, removeDataset, sample, walkLog } from "../support/models";

// One model of the committed ITSM sample (8 activities, 12 transitions, 571 events in 100
// cases) for every test here; the oversized test brings its own.
test.describe.configure({ mode: "serial" });

const DESKTOP = { width: 1440, height: 900 };
const MOBILE = { width: 390, height: 844 };
// Set to a folder to keep the screenshots of the review (docs/screenshots/phase-03).
const SCREENSHOTS = process.env.PULSE_E2E_SCREENSHOTS;

let datasetId = "";
let modelId = "";

test.beforeAll(async ({ request }) => {
  datasetId = await importCsv(request, `e2e-explorer-${Date.now()}`, sample("itsm-small/events.csv"));
  modelId = await discover(request, datasetId);
});

test.afterAll(async ({ request }) => {
  if (datasetId) await removeDataset(request, datasetId);
});

const explore = (search = "") => `/models/${modelId}/explore${search}`;
const node = (page: Page, name: string) => page.getByRole("group", { name: new RegExp(`^${name}: `) });
const inspector = (page: Page) => page.getByRole("complementary");

async function drawn(page: Page, activities: number) {
  await expect(page.locator(".react-flow__node")).toHaveCount(activities);
}

async function audit(page: Page, name: string) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
    .analyze();
  const found = results.violations.flatMap((v) =>
    v.nodes.map((n) => `${v.id} at ${n.target.join(" ")}: ${n.any[0]?.message ?? n.failureSummary ?? v.help}`),
  );
  expect(found).toEqual([]);
  if (SCREENSHOTS) await page.screenshot({ path: path.join(SCREENSHOTS, `${name}.png`) });
}

test("explore by pointer: select an activity, inspect it, follow its evidence", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(`/models/${modelId}`);
  await page.getByRole("link", { name: "Explore the graph" }).click();
  await expect(page).toHaveURL(explore());
  await expect(page.getByRole("status")).toContainText("All 8 activities and 12 transitions are shown");
  await drawn(page, 8);
  await expect(page.getByLabel("Reassign to Resolve: observed 24 times in 24 cases")).toHaveCount(1);

  await node(page, "Reassign").click();
  await expect(page).toHaveURL(/[?&]selected=a\.[0-9a-f-]{36}$/);
  const panel = inspector(page);
  await expect(panel.getByRole("heading", { name: "Reassign" })).toBeVisible();
  await expect(panel.getByText("Events", { exact: true }).locator("..")).toContainText("35");
  await expect(panel.getByText("Cases", { exact: true }).locator("..")).toContainText("25");

  await panel.getByRole("link", { name: "The 35 events behind this count" }).click();
  await expect(page).toHaveURL(new RegExp(`/models/${modelId}/activities/[0-9a-f-]{36}$`));
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Reassign");
});

test("explore by keyboard: search, tab into the graph, select, clear", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(explore());
  await drawn(page, 8);

  await page.getByRole("searchbox", { name: "Find an activity" }).fill("escal");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/selected=a\./);
  await expect(inspector(page).getByRole("heading", { name: "Escalate" })).toBeVisible();

  // After the search: a link past the drawing, then the activities in reading order.
  await page.getByRole("searchbox", { name: "Find an activity" }).focus();
  await page.keyboard.press("Tab");
  const skip = page.getByRole("link", { name: "Skip the graph to the selection" });
  await expect(skip).toBeFocused();
  await expect(skip).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(node(page, "Register incident")).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(node(page, "Categorise")).toBeFocused();

  await node(page, "Close").focus();
  await page.keyboard.press("Enter");
  await expect(inspector(page).getByRole("heading", { name: "Close" })).toBeVisible();

  await skip.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#explorer-selection")).toBeFocused();

  // The inspector's neighbours are buttons: from Close to the transition that reaches it.
  await inspector(page).getByRole("button", { name: /^Resolve/ }).focus();
  await page.keyboard.press("Enter");
  await expect(inspector(page).getByRole("heading", { name: "Resolve → Close" })).toBeVisible();

  await node(page, "Close").focus();
  await page.keyboard.press("Escape");
  await expect(inspector(page).getByRole("heading", { name: "Nothing selected" })).toBeVisible();
  await expect(page).toHaveURL(explore());
});

test("filters are absolute and exact, live in the URL, and keep the selection", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(explore());
  await drawn(page, 8);
  await node(page, "Escalate").click();

  await page.getByLabel("Hide transitions observed fewer times than").fill("6");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/min_transition=6/);
  const status = page.getByRole("status");
  await expect(status).toContainText("8 of 8 activities and 10 of 12 transitions are shown");
  await expect(status).toContainText("Hidden: 2 transitions observed fewer than 6 times");
  await expect(status).toContainText("Counts are the complete model's: 571 events in 100 cases");
  await expect(inspector(page).getByRole("heading", { name: "Escalate" })).toBeVisible();

  // Escalate has 6 events: a threshold of 7 hides it, and the inspector says so.
  await page.getByLabel("Hide activities with fewer events than").fill("7");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(status).toContainText("7 of 8 activities");
  await expect(inspector(page).getByRole("heading", { name: "Hidden by the filter" })).toBeVisible();
  await drawn(page, 7);

  await page.reload();
  await expect(status).toContainText("7 of 8 activities");
  await expect(page.getByLabel("Hide activities with fewer events than")).toHaveValue("7");

  await page.getByRole("button", { name: "Show the complete model" }).click();
  await expect(status).toContainText("Complete model");
  await expect(inspector(page).getByRole("heading", { name: "Escalate" })).toBeVisible();

  await page.getByLabel("Hide activities with fewer events than").fill("0");
  await page.getByRole("button", { name: "Apply" }).click();
  const filters = page.getByRole("form", { name: "Filter the graph" });
  await expect(filters.getByRole("alert")).toContainText("whole numbers from 1 to 2,147,483,647");
});

test("the list shows the same view without the drawing, and links to event pairs", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(explore());
  await page.getByRole("button", { name: "List" }).click();
  await expect(page).toHaveURL(/mode=list/);
  await expect(page.locator(".react-flow")).toHaveCount(0);
  const tables = page.getByRole("table");
  await expect(tables.nth(0).getByRole("row")).toHaveCount(9);
  await expect(tables.nth(1).getByRole("row")).toHaveCount(13);

  await tables.nth(1).getByRole("button", { name: "Reassign → Resolve" }).click();
  const panel = inspector(page);
  await expect(panel.getByRole("heading", { name: "Reassign → Resolve" })).toBeVisible();
  await expect(panel).toContainText("not a cause");
  await panel.getByRole("link", { name: "The 24 event pairs behind this count" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Reassign → Resolve");
});

test("accessibility: WCAG 2.2 A and AA rules on every state, at both sizes", async ({ page }) => {
  for (const [size, viewport] of [
    ["1440", DESKTOP],
    ["390", MOBILE],
  ] as const) {
    await page.setViewportSize(viewport);
    await page.goto(explore());
    await drawn(page, 8);
    await audit(page, `explorer-${size}`);
    await node(page, "Reassign").click();
    await expect(inspector(page).getByRole("heading", { name: "Reassign" })).toBeVisible();
    await audit(page, `explorer-selected-${size}`);
    await page.goto(explore("?min_transition=6&mode=list"));
    await expect(page.getByRole("status")).toContainText("Partial view");
    await audit(page, `explorer-list-${size}`);
  }
});

test("a phone ranks activities top to bottom and keeps every control", async ({ page }) => {
  await page.setViewportSize(MOBILE);
  await page.goto(explore());
  await drawn(page, 8);
  const top = async (name: string) => (await node(page, name).boundingBox())!.y;
  expect(await top("Register incident")).toBeLessThan(await top("Categorise"));
  expect(await top("Categorise")).toBeLessThan(await top("Close"));
  const width = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(width).toBeLessThanOrEqual(MOBILE.width);

  await page.getByRole("searchbox", { name: "Find an activity" }).fill("reop");
  await page.keyboard.press("Enter");
  await expect(inspector(page).getByRole("heading", { name: "Reopen" })).toBeVisible();
});

test("a view too large to draw is refused whole, with a filter that fits", async ({ page, request }) => {
  test.setTimeout(180_000);
  // 400 activities: more than the 300 the explorer draws by default.
  const csv = walkLog({ activities: 400, successors: 8, cases: 500, eventsPerCase: 10, seed: 20261214 });
  const large = await importCsv(request, `e2e-explorer-large-${Date.now()}`, csv);
  try {
    const model = await discover(request, large);
    await page.setViewportSize(DESKTOP);
    await page.goto(`/models/${model}/explore`);
    // Next.js announces route changes in an alert of its own: name the refusal by its text.
    const refusal = page.getByRole("alert").filter({ hasText: "Too large to draw" });
    await expect(refusal).toContainText("Too large to draw");
    await expect(refusal).toContainText("leave 400 activities");
    await expect(refusal).toContainText("Nothing has been cut");
    await expect(page.locator(".react-flow")).toHaveCount(0);
    await expect(refusal.getByRole("link", { name: "Open the ranked tables" })).toHaveAttribute(
      "href",
      `/models/${model}`,
    );
    await audit(page, "explorer-too-large-1440");
    await page.setViewportSize(MOBILE);
    await audit(page, "explorer-too-large-390");
    await page.setViewportSize(DESKTOP);

    // The suggestion says what it would show.
    await expect(refusal.getByRole("button", { name: /^Show activities with at least/ })).toContainText(
      /\(\d+ activit(y|ies), [\d,]+ transitions?\)/,
    );
    await refusal.getByRole("button", { name: /^Show activities with at least/ }).click();
    await expect(page).toHaveURL(/min_activity=\d+/);
    await expect(page.getByRole("status")).toContainText("Partial view");
    await expect(page.locator(".react-flow__node").first()).toBeVisible({ timeout: 15_000 });
    const shown = await page.locator(".react-flow__node").count();
    expect(shown).toBeLessThanOrEqual(300);
  } finally {
    await removeDataset(request, large);
  }
});
