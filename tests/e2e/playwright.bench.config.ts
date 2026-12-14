import { defineConfig, devices } from "@playwright/test";

import { WEB_URL } from "./playwright.config";

/**
 * The rendering benchmark (benchmarks/rendering.bench.ts): one worker, no retries, against
 * an already running production stack. Not part of `make e2e`.
 */
export default defineConfig({
  testDir: "./benchmarks",
  testMatch: "*.bench.ts",
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: WEB_URL,
    ...devices["Desktop Chrome"],
    viewport: { width: 1440, height: 900 },
    // Exact heap figures from performance.memory (Chromium rounds them otherwise).
    launchOptions: { args: ["--enable-precise-memory-info"] },
  },
});
