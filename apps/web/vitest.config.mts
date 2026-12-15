import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

/** Component and library tests (jsdom). End-to-end tests live in tests/e2e. */
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: {
    environment: "jsdom",
    include: ["src/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    coverage: {
      provider: "v8",
      // Phase 03's explorer; the pages and the API client are covered end to end.
      include: ["src/lib/explorer.ts", "src/lib/layout*.ts", "src/lib/useLayout.ts", "src/components/explorer/**"],
      exclude: ["**/*.test.*", "src/test/**"],
      reporter: ["text-summary", "text"],
    },
  },
});
