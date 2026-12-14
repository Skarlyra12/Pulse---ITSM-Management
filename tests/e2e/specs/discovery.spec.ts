import path from "node:path";

import { expect, type Page, test } from "@playwright/test";

const REPOSITORY = path.resolve(__dirname, "../../..");
const FIXTURES = path.join(REPOSITORY, "datasets/synthetic/dfg-fixtures");

// Each test imports and removes its own dataset.
test.describe.configure({ mode: "serial" });

async function importFixture(page: Page, fixture: string): Promise<string> {
  const name = `e2e-${fixture}-${Date.now()}`;
  await page.goto("/import");
  await page.getByLabel("Event log (CSV, JSON or XES)").setInputFiles(path.join(FIXTURES, fixture, "events.csv"));
  await expect(page.getByRole("heading", { name: "3 · Field mapping" })).toBeVisible();
  await page.getByLabel("Dataset name").fill(name);
  await page.getByRole("button", { name: "Start import" }).click();
  await expect(page.getByTestId("job-state")).toHaveText("Completed", { timeout: 30_000 });
  await page.getByRole("link", { name: "Explore events" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(name);
  return name;
}

async function deleteDataset(page: Page): Promise<void> {
  await page.getByRole("button", { name: "Delete dataset" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(page).toHaveURL(/\/$/);
}

test("discover the brief's example and trace a transition to its events", async ({ page }) => {
  await importFixture(page, "four-incidents");
  const models = page.getByRole("region", { name: "Process models" });
  await expect(models).toContainText("No process model yet");

  await models.getByRole("button", { name: "Discover the directly-follows graph" }).click();
  await expect(page).toHaveURL(/\/discoveries\/[0-9a-f-]{36}$/);
  await expect(page.getByTestId("discovery-state")).toHaveText("Completed", { timeout: 30_000 });
  await page.getByRole("link", { name: "Open the model" }).click();

  await expect(page).toHaveURL(/\/models\/[0-9a-f-]{36}$/);
  const facts = page.getByRole("region", { name: "Directly-follows graph" });
  await expect(facts.getByText("Activities", { exact: true }).locator("..")).toContainText("4");
  await expect(facts.getByText("Distinct transitions", { exact: true }).locator("..")).toContainText("5");
  await expect(facts).toContainText("checksum 9e401b0643a7");

  const activities = page.getByRole("region", { name: "Activities" });
  await expect(activities.getByRole("row")).toHaveCount(5); // header + 4
  await expect(activities.getByRole("row").nth(1)).toHaveText(/^Assign\s*5\s*4\s*0\s*0$/);
  const transitions = page.getByRole("region", { name: "Transitions" });
  await expect(transitions.getByRole("row")).toHaveCount(6); // header + 5

  // The rework loop: one Escalate directly followed by Assign, in INC-004.
  await transitions.getByRole("row", { name: /^Escalate Assign 1 1$/ }).getByRole("link").click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Escalate → Assign");
  const pairs = page.getByRole("region", { name: "Event pairs" });
  await expect(pairs.getByRole("row")).toHaveCount(2);
  await expect(pairs.getByRole("row").nth(1)).toContainText("INC-004");
  await expect(pairs.getByRole("row").nth(1)).toContainText(/13.*14/);
  await expect(page.getByRole("region", { name: "Cases" })).toContainText("1 shown · end of list");

  // Asking again for the same model goes straight to it: nothing is computed twice.
  await page.getByRole("link", { name: "Back to the model" }).click();
  await expect(page).toHaveURL(/\/models\/[0-9a-f-]{36}$/);
  const modelUrl = page.url();
  await page.getByRole("link", { name: /^e2e-four-incidents/ }).click();
  await page.getByRole("button", { name: "Discover the directly-follows graph" }).click();
  await expect(page).toHaveURL(modelUrl);

  await page.getByRole("link", { name: /^e2e-four-incidents/ }).click();
  await deleteDataset(page);
});

test("one node per activity joins start and complete with a self-loop", async ({ page }) => {
  await importFixture(page, "lifecycle");
  const models = page.getByRole("region", { name: "Process models" });

  await models.getByLabel("Graph nodes").selectOption("activity");
  await models.getByRole("button", { name: "Discover the directly-follows graph" }).click();
  await expect(page.getByTestId("discovery-state")).toHaveText("Completed", { timeout: 30_000 });
  await page.getByRole("link", { name: "Open the model" }).click();

  const transitions = page.getByRole("region", { name: "Transitions" });
  await expect(transitions.getByRole("row", { name: /^Pick goods Pick goods 1 1$/ })).toBeVisible();
  await page
    .getByRole("region", { name: "Activities" })
    .getByRole("link", { name: "Pick goods" })
    .click();
  const events = page.getByRole("region", { name: "Events" });
  await expect(events.getByRole("row")).toHaveCount(3); // header + start + complete
  await expect(events).toContainText("start");
  await expect(events).toContainText("complete");

  await page.getByRole("link", { name: "Back to the model" }).click();
  await page.getByRole("link", { name: /^e2e-lifecycle/ }).click();
  await deleteDataset(page);
});

test("a list whose page fails to load can be retried", async ({ page }) => {
  await importFixture(page, "alternative-paths");
  await page.getByRole("button", { name: "Discover the directly-follows graph" }).click();
  await expect(page.getByTestId("discovery-state")).toHaveText("Completed", { timeout: 30_000 });

  let failed = false;
  await page.route("**/api/v1/models/*/activities?*", async (route) => {
    if (failed) return route.continue();
    failed = true;
    return route.fulfill({
      status: 503,
      contentType: "application/problem+json",
      body: JSON.stringify({ type: "about:blank", title: "Service unavailable", status: 503 }),
    });
  });
  await page.getByRole("link", { name: "Open the model" }).click();

  const activities = page.getByRole("region", { name: "Activities" });
  await expect(activities.getByRole("alert")).toContainText("Service unavailable");
  await activities.getByRole("button", { name: "Try again" }).click();
  await expect(activities.getByRole("row")).toHaveCount(5); // header + A, B, C, D
  await expect(activities.getByRole("alert")).toHaveCount(0);

  await page.getByRole("link", { name: /^e2e-alternative-paths/ }).click();
  await deleteDataset(page);
});
