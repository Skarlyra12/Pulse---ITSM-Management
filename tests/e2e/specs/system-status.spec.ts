import { expect, test } from "@playwright/test";

import { API_URL } from "../playwright.config";

test.describe("API", () => {
  test("liveness reports the running version", async ({ request }) => {
    const response = await request.get(`${API_URL}/health/live`);

    expect(response.status()).toBe(200);
    expect(await response.json()).toEqual({ status: "alive", version: expect.any(String) });
  });

  test("readiness passes every dependency check on the full stack", async ({ request }) => {
    const response = await request.get(`${API_URL}/health/ready`);

    expect(response.status()).toBe(200);
    const body = await response.json();
    expect(body.status).toBe("ready");
    const checks = Object.fromEntries(
      body.checks.map((check: { name: string; status: string }) => [check.name, check.status]),
    );
    expect(checks).toEqual({ database: "pass", migrations: "pass", redis: "pass" });
  });

  test("every response carries a request ID; errors are problem documents", async ({ request }) => {
    const response = await request.get(`${API_URL}/no-such-route`);

    expect(response.status()).toBe(404);
    expect(response.headers()["content-type"]).toBe("application/problem+json");
    const requestId = response.headers()["x-request-id"];
    expect(requestId).toMatch(/^[0-9a-f]{32}$/);
    expect(await response.json()).toMatchObject({ status: 404, request_id: requestId });
  });

  test("publishes its OpenAPI document", async ({ request }) => {
    const response = await request.get(`${API_URL}/openapi.json`);

    expect(response.status()).toBe(200);
    const document = await response.json();
    expect(document.info.title).toBe("Pulse API");
    expect(Object.keys(document.paths)).toEqual(
      expect.arrayContaining(["/health/live", "/health/ready"]),
    );
  });
});

test.describe("Web", () => {
  test("shows the readiness the API reports, check by check", async ({ page, request }) => {
    const api = await (await request.get(`${API_URL}/health/ready`)).json();

    await page.goto("/");

    await expect(page).toHaveTitle(/Pulse/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Pulse overview");
    await expect(page.getByRole("link", { name: /^Pulse/ })).toBeVisible();
    const status = page.getByRole("region", { name: "System status" });
    await expect(status.getByTestId("overall-status")).toHaveText("Ready");
    await expect(status).toContainText(`API ${api.version}`);
    for (const name of ["database", "migrations", "redis"]) {
      const row = status.getByRole("row", { name: new RegExp(name, "i") });
      await expect(row).toContainText("Passing");
    }
  });

  test("offers to import an event log", async ({ page }) => {
    await page.goto("/");

    const logs = page.getByRole("region", { name: "Event logs" });
    await expect(logs.getByRole("link", { name: "Import event log" })).toBeVisible();
  });

  test("sends baseline security headers", async ({ request }) => {
    const response = await request.get("/");

    expect(response.headers()["x-content-type-options"]).toBe("nosniff");
    expect(response.headers()["x-frame-options"]).toBe("DENY");
    expect(response.headers()["x-powered-by"]).toBeUndefined();
  });
});
