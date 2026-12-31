/** What a failed server read writes to the log of the web server. */
import { inspect } from "node:util";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "./api";

const PATH = "/api/v1/organization-results/r/cases";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("a failed read", () => {
  it.each([
    ["the API answers 503", () => Promise.resolve(new Response(null, { status: 503 }))],
    ["the API cannot be reached", () => Promise.reject(new TypeError("fetch failed"))],
  ])("logs the path without its query when %s", async (_, respond) => {
    vi.stubGlobal("fetch", vi.fn(respond));
    const log = vi.spyOn(console, "error").mockImplementation(() => {});
    await expect(apiGet(`${PATH}?case_id=INC-1`)).resolves.toEqual({ kind: "unreachable" });
    expect(log).toHaveBeenCalledTimes(1);
    const line = inspect(log.mock.calls[0], { depth: null });
    expect(line).toContain(PATH);
    expect(line).not.toContain("INC-1");
    expect(line).not.toContain("case_id");
  });
});
