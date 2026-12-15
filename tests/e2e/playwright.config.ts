import { defineConfig, devices } from "@playwright/test";

/**
 * End-to-end tests run against an already running stack (`docker compose up --build --wait`).
 * They exercise the real path: browser → web (Next.js) → API (FastAPI) → PostgreSQL / Redis.
 */
export const WEB_URL = process.env.PULSE_E2E_WEB_URL ?? "http://127.0.0.1:3000";
export const API_URL = process.env.PULSE_E2E_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  testDir: "./specs",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: WEB_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // PULSE_E2E_VIDEO=on records every test (the interaction recordings of a review).
    video: process.env.PULSE_E2E_VIDEO === "on" ? "on" : "off",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
