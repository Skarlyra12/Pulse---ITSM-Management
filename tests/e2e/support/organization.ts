/**
 * Set-up and checks of the organisation and SLA specs. A resource is never written here as a
 * literal: every label comes from an answer of the API in the same run.
 */
import path from "node:path";

import AxeBuilder from "@axe-core/playwright";
import { type APIRequestContext, expect, type Locator, type Page } from "@playwright/test";

import { API_URL } from "../playwright.config";

export const MAPPING = {
  case_id: "case_id",
  activity: "activity",
  timestamp: "timestamp",
  lifecycle: "lifecycle",
  resource: "resource",
  // The attributes that a rule's conditions read; every log of these specs has both columns.
  attributes: ["priority", "category"],
};

const WIDTHS = [1440, 390, 320];
const SCREENSHOTS = process.env.PULSE_E2E_SCREENSHOTS;

/** axe and no sideways scroll at every width; the page is left at 1440. */
export async function audit(page: Page, name: string) {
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

/** The keyboard alone: Tab until the control has the focus, then the key. */
export async function press(page: Page, target: Locator, key: "Enter" | "Space" = "Enter") {
  await expect(target).toBeVisible();
  const focused = () => target.evaluate((element) => element === document.activeElement);
  for (let presses = 0; presses < 300 && !(await focused()); presses++) await page.keyboard.press("Tab");
  await expect(target, "reached with the Tab key").toBeFocused();
  await page.keyboard.press(key);
}

/** The job page or, when the result was stored before, the result itself. */
export async function openResult(page: Page, jobPath: RegExp, resultPath: RegExp) {
  await page.waitForURL((url) => jobPath.test(url.pathname) || resultPath.test(url.pathname));
  if (jobPath.test(new URL(page.url()).pathname)) {
    const open = page.getByRole("link", { name: "Open the result" });
    await expect(open).toBeVisible({ timeout: 180_000 });
    await audit(page, "organization-job");
    await press(page, open);
  }
  await expect(page).toHaveURL(resultPath);
  return new URL(page.url()).pathname.split("/").at(-1)!;
}

export async function get<T>(request: APIRequestContext, url: string): Promise<T> {
  const response = await request.get(`${API_URL}/api/v1${url}`);
  expect(response.status(), url).toBe(200);
  return (await response.json()) as T;
}

/** Every item of a paged list. */
export async function all<T>(request: APIRequestContext, url: string): Promise<T[]> {
  const items: T[] = [];
  let cursor: string | null = null;
  do {
    const separator = url.includes("?") ? "&" : "?";
    const page: { items: T[]; next_cursor: string | null } = await get(
      request,
      `${url}${cursor ? `${separator}cursor=${encodeURIComponent(cursor)}` : ""}`,
    );
    items.push(...page.items);
    cursor = page.next_cursor;
  } while (cursor);
  return items;
}

export type Labels = Map<number, string>;

/** The label of each resource number of a result, as this deployment shows it. */
export async function labels(request: APIRequestContext, resultId: string): Promise<Labels> {
  const items = await all<{ resource: { number: number; label: string } }>(
    request,
    `/organization-results/${resultId}/resources`,
  );
  return new Map(items.map((item) => [item.resource.number, item.resource.label]));
}

/** The notice of pseudonyms is there exactly when the deployment says so. */
export async function notice(request: APIRequestContext, page: Page) {
  const { resource_names } = await get<{ resource_names: string }>(request, "/presentation");
  const said = page.getByText(/Pseudonyms are not anonymity/);
  if (resource_names === "pseudonymised") await expect(said.first()).toBeVisible();
  else await expect(said).toHaveCount(0);
}

export async function importRule(
  request: APIRequestContext,
  document: Buffer,
): Promise<{ id: string; name: string; created: boolean }> {
  const response = await request.post(`${API_URL}/api/v1/sla-rules`, {
    headers: { "content-type": "application/json" },
    data: document.toString(),
  });
  expect([200, 201]).toContain(response.status());
  const rule = (await response.json()) as { id: string; name: string };
  return { id: rule.id, name: rule.name, created: response.status() === 201 };
}

/** A rule that a stored evaluation or a job names stays. */
export async function removeRule(request: APIRequestContext, id: string): Promise<void> {
  const response = await request.delete(`${API_URL}/api/v1/sla-rules/${id}`);
  expect([204, 404, 409]).toContain(response.status());
}

export const rows = (scope: Page | Locator) => scope.locator("tbody tr");

/** The sum of the last column of the one table of the page. */
export async function lastColumnSum(page: Page): Promise<number> {
  const cells = await rows(page).locator("td:last-child").allInnerTexts();
  return cells.reduce((sum, text) => sum + Number(text.replaceAll(",", "")), 0);
}
