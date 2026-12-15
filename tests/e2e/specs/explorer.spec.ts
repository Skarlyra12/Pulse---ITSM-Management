import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

import { discover, importCsv, removeDataset, sample, walkLog } from "../support/models";

// One model of the committed ITSM sample (8 activities, 12 transitions, 571 events in 100
// cases) for every test here; the oversized test brings its own.
test.describe.configure({ mode: "serial" });

const DESKTOP = { width: 1440, height: 900 };
const MOBILE = { width: 390, height: 844 };
// 1280 × 1024 at 400% zoom: the width WCAG 1.4.10 asks content to reflow into.
const ZOOM_400 = { width: 320, height: 256 };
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

test("a link whose filter cannot be read loads nothing, across reloads and navigation (F-14)", async ({ page, request }) => {
  await page.setViewportSize(DESKTOP);
  const graphRequests: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/graph?")) graphRequests.push(new URL(r.url()).search);
  });
  const filters = page.getByRole("form", { name: "Filter the graph" });
  const activity = page.getByLabel("Hide activities with fewer events than");

  // No request may follow an unreadable link: give one the time to be sent, then count.
  const settled = () => page.waitForTimeout(500);

  await page.goto(explore());
  await drawn(page, 8);
  let sent = graphRequests.length;
  expect(sent).toBeGreaterThan(0);

  // Navigating to a link with a malformed threshold: the form shows it, and no view is asked for.
  await page.goto(explore("?min_activity=05&min_transition=6"));
  await expect(filters.getByRole("alert")).toHaveText(
    "This link's activity threshold “05” is not a whole number from 1 to 2,147,483,647, so no view was loaded. Correct it and apply, or show the complete model",
  );
  await expect(activity).toHaveValue("05");
  await expect(activity).toHaveAttribute("aria-invalid", "true");
  await expect(page.getByText("No view is loaded until the thresholds are corrected")).toBeVisible();
  await page.reload();
  await expect(filters.getByRole("alert")).toContainText("“05”");
  await audit(page, "explorer-unreadable-link-1440");
  await settled();
  expect(graphRequests).toHaveLength(sent);

  // Back and forward through history give each URL its own behaviour.
  await page.goBack();
  await drawn(page, 8);
  expect(graphRequests.length).toBeGreaterThan(sent);
  sent = graphRequests.length;
  await page.goForward();
  await expect(filters.getByRole("alert")).toContainText("“05”");
  await expect(page.locator(".react-flow")).toHaveCount(0);
  await settled();
  expect(graphRequests).toHaveLength(sent);

  // The API holds the same rule: what the page refuses to read, the API refuses too.
  const direct = await request.get(`/api/v1/models/${modelId}/graph?min_activity_occurrences=05`);
  expect(direct.status()).toBe(422);

  await activity.fill("2");
  await page.getByRole("button", { name: "Apply" }).click();
  await expect(page).toHaveURL(/\?min_activity=2&min_transition=6$/);
  await expect(page.getByRole("status")).toContainText("Partial view");
  expect(graphRequests.at(-1)).toBe("?min_activity_occurrences=2&min_transition_occurrences=6");

  // A selection or mode that cannot be read is ignored, and the page says so.
  await page.goto(explore("?selected=a.nope&mode=table"));
  const notice = page.getByText(/This link's selection “a\.nope”/);
  await expect(notice).toContainText("so nothing is selected.");
  await expect(notice).toContainText("This link's display mode “table” is not graph or list, so the graph is shown.");
  await drawn(page, 8);
  await page.getByRole("button", { name: "List" }).click();
  await expect(page).toHaveURL(explore("?mode=list"));
  await expect(notice).toHaveCount(0);
});

test("without a working worker, the page arranges only small views and offers the list (F-13)", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await page.setViewportSize(DESKTOP);
  // A browser where Web Workers cannot start.
  await page.addInitScript(() => {
    Object.defineProperty(window, "Worker", {
      value: function Blocked() {
        throw new Error("workers are blocked");
      },
    });
  });
  await page.goto(explore());
  await drawn(page, 8); // 8 activities: within the main-thread budget, arranged on the page

  // 80 activities: above the default main-thread budget of 60, far below the API's 300.
  const csv = walkLog({ activities: 80, successors: 3, cases: 300, eventsPerCase: 10, seed: 20261215 });
  const medium = await importCsv(request, `e2e-explorer-no-worker-${Date.now()}`, csv);
  try {
    const model = await discover(request, medium);
    await page.goto(`/models/${model}/explore`);
    await expect(page.getByRole("status").filter({ hasText: "Complete model" })).toBeVisible();
    const offer = page.getByText(/could not start the background worker/);
    await expect(offer).toContainText("the page arranges at most 60 activities and 200 transitions itself");
    await expect(offer).toContainText("this view has 80 activities");
    await expect(page.locator(".react-flow")).toHaveCount(0);
    await audit(page, "explorer-no-worker-1440");
    await page.getByRole("button", { name: "Show the list" }).click();
    await expect(page).toHaveURL(/mode=list/);
    await expect(page.getByRole("table").nth(0).getByRole("row")).toHaveCount(81);
  } finally {
    await removeDataset(request, medium);
  }
});

test("a worker that fails at runtime: small views are arranged on the page (F-13)", async ({ page }) => {
  await page.setViewportSize(DESKTOP);
  // A worker that starts, then fails on its first message.
  await page.addInitScript(() => {
    class Failing extends EventTarget {
      postMessage() {
        setTimeout(() => this.dispatchEvent(new Event("error", { cancelable: true })), 0);
      }
      terminate() {}
    }
    Object.defineProperty(window, "Worker", { value: Failing });
  });
  await page.goto(explore());
  await drawn(page, 8);
  await expect(page.getByLabel("Reassign to Resolve: observed 24 times in 24 cases")).toHaveCount(1);
});

test("400% zoom: every state reflows into 320 CSS pixels without scrolling sideways (F-17)", async ({ page }) => {
  await page.setViewportSize(ZOOM_400);
  const sideways = () =>
    page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

  await page.goto(explore());
  await drawn(page, 8);
  expect(await sideways()).toBeLessThanOrEqual(0);
  for (const control of [
    page.getByLabel("Hide activities with fewer events than"),
    page.getByLabel("Hide transitions observed fewer times than"),
    page.getByRole("button", { name: "Apply" }),
    page.getByRole("button", { name: "List" }),
    page.getByRole("searchbox", { name: "Find an activity" }),
  ]) {
    await control.scrollIntoViewIfNeeded();
    await expect(control).toBeInViewport();
  }
  await audit(page, "explorer-zoom-400");

  // Select by search: the inspector reflows too.
  await page.getByRole("searchbox", { name: "Find an activity" }).fill("reass");
  await page.keyboard.press("Enter");
  const heading = inspector(page).getByRole("heading", { name: "Reassign" });
  await heading.scrollIntoViewIfNeeded();
  await expect(heading).toBeInViewport();
  expect(await sideways()).toBeLessThanOrEqual(0);
  await audit(page, "explorer-zoom-400-selected");

  // The list: tables may scroll inside their own frame, the page never does.
  await page.goto(explore("?mode=list&min_transition=6"));
  await expect(page.getByRole("status")).toContainText("Partial view");
  expect(await sideways()).toBeLessThanOrEqual(0);
  await audit(page, "explorer-zoom-400-list");

  // An unreadable link's message wraps instead of widening the page.
  await page.goto(explore("?min_activity=abc"));
  await expect(page.getByRole("form", { name: "Filter the graph" }).getByRole("alert")).toBeVisible();
  expect(await sideways()).toBeLessThanOrEqual(0);
});

test("keyboard only: every control is reachable in order, focus is visible, and nothing traps it (F-17)", async ({
  page,
}) => {
  await page.setViewportSize(DESKTOP);
  await page.goto(explore());
  await drawn(page, 8);

  // Tab from the filter form to past the graph, noting where focus goes and whether it shows.
  await page.getByLabel("Hide activities with fewer events than").focus();
  const stops: { name: string; inGraph: boolean; visible: boolean }[] = [];
  for (let i = 0; i < 40; i++) {
    const stop = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement;
      // Past the last link, focus leaves the page; the dev server's overlay is not the page.
      if (el === document.body || el.tagName === "NEXTJS-PORTAL") return null;
      const style = getComputedStyle(el);
      const labels = el instanceof HTMLInputElement ? el.labels : null;
      const label = el.getAttribute("aria-label") ?? labels?.[0]?.textContent ?? el.textContent ?? "";
      return {
        name: label.trim().slice(0, 60),
        inGraph: el.closest(".react-flow") !== null,
        // An outline or a ring drawn with box-shadow: never no indicator at all.
        visible: (style.outlineStyle !== "none" && style.outlineWidth !== "0px") || style.boxShadow !== "none",
      };
    });
    if (stop === null) break;
    stops.push(stop);
    await page.keyboard.press("Tab");
  }
  const names = stops.map((s) => s.name);
  const order = [
    "Hide activities with fewer events than",
    "Hide transitions observed fewer times than",
    "Apply",
    "Graph",
    "List",
    "Find an activity",
    "Skip the graph to the selection",
    "Register incident: ",
  ].map((start) => names.findIndex((n) => n.startsWith(start)));
  expect(order.every((index) => index >= 0)).toBe(true);
  expect([...order].sort((a, b) => a - b)).toEqual(order);
  // Each activity once, and then focus leaves the graph.
  expect(stops.filter((s) => s.inGraph && /: \d+ events? in/.test(s.name))).toHaveLength(8);
  const lastInGraph = stops.map((s) => s.inGraph).lastIndexOf(true);
  expect(lastInGraph).toBeLessThan(stops.length - 1);
  expect(stops.filter((s) => !s.visible).map((s) => s.name)).toEqual([]);

  // Filter, switch mode and select with the keyboard alone.
  await page.getByLabel("Hide transitions observed fewer times than").focus();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("6");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status")).toContainText("10 of 12 transitions");
  await page.getByRole("button", { name: "List" }).focus();
  await page.keyboard.press("Space");
  await expect(page).toHaveURL(/mode=list/);
  await page.getByRole("table").nth(0).getByRole("button", { name: "Escalate" }).focus();
  await page.keyboard.press("Enter");
  await expect(inspector(page).getByRole("heading", { name: "Escalate" })).toBeVisible();
});

test("a shared link opens on its activity, and a pick from elsewhere always brings it into view", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  // 120 activities: fitting them all zooms far out, so centring is visible in the zoom.
  const csv = walkLog({ activities: 120, successors: 3, cases: 400, eventsPerCase: 10, seed: 20261216 });
  const dataset = await importCsv(request, `e2e-explorer-centre-${Date.now()}`, csv);
  try {
    const model = await discover(request, dataset);
    const view = await (await request.get(`/api/v1/models/${model}/graph`)).json();
    const idOf = (name: string) => view.activities.find((a: { activity: string }) => a.activity === name).id;
    await page.setViewportSize(DESKTOP);

    /** The activity is fully inside the drawing, at a readable zoom. */
    const inView = async (name: string) =>
      page.evaluate((label) => {
        const pane = document.querySelector(".react-flow")!.getBoundingClientRect();
        const box = [...document.querySelectorAll(".react-flow__node")]
          .find((n) => n.getAttribute("aria-label")?.startsWith(`${label}: `))!
          .getBoundingClientRect();
        const scale = Number(/scale\(([\d.]+)\)/.exec((document.querySelector(".react-flow__viewport") as HTMLElement).style.transform)![1]);
        const inside = box.left >= pane.left && box.right <= pane.right && box.top >= pane.top && box.bottom <= pane.bottom;
        return inside && scale >= 0.89;
      }, name);

    await page.goto(`/models/${model}/explore?selected=a.${idOf("Step 060")}`);
    await expect(node(page, "Step 060")).toBeVisible();
    await expect.poll(() => inView("Step 060"), { timeout: 5_000 }).toBe(true);
    await page.waitForTimeout(500); // nothing fits the graph over it afterwards
    expect(await inView("Step 060")).toBe(true);

    // Picking on the canvas leaves the viewport alone, even when picked twice...
    await page.goto(`/models/${model}/explore`);
    await drawn(page, 120);
    // The activity drawn farthest from Step 000: centring one hides the other at 0.9.
    const far = await page.evaluate(() => {
      const pane = document.querySelector(".react-flow")!.getBoundingClientRect();
      const scale = Number(/scale\(([\d.]+)\)/.exec((document.querySelector(".react-flow__viewport") as HTMLElement).style.transform)![1]);
      const centre = (n: Element) => {
        const b = n.getBoundingClientRect();
        return [b.x + b.width / 2, b.y + b.height / 2] as const;
      };
      const nodes = [...document.querySelectorAll(".react-flow__node")];
      const origin = centre(nodes.find((n) => n.getAttribute("aria-label")?.startsWith("Step 000: "))!);
      let best = { name: "", distance: 0 };
      for (const n of nodes) {
        const [x, y] = centre(n);
        const distance = Math.hypot(x - origin[0], y - origin[1]);
        if (distance > best.distance) best = { name: n.getAttribute("aria-label")!.split(":")[0]!, distance };
      }
      return { name: best.name, apartAtCentringZoom: (best.distance / scale) * 0.9, pane: Math.max(pane.width, pane.height) };
    });
    expect(far.apartAtCentringZoom).toBeGreaterThan(far.pane);
    await node(page, "Step 000").click();
    await node(page, "Step 000").click();
    const search = page.getByRole("searchbox", { name: "Find an activity" });
    await search.fill(far.name);
    await search.press("Enter");
    await expect.poll(() => inView(far.name)).toBe(true);
    // ...and does not stop the same activity, picked later elsewhere, from coming into view.
    await search.fill("Step 000");
    await search.press("Enter");
    await expect(inspector(page).getByRole("heading", { name: "Step 000" })).toBeVisible();
    await expect.poll(() => inView("Step 000")).toBe(true);
  } finally {
    await removeDataset(request, dataset);
  }
});
