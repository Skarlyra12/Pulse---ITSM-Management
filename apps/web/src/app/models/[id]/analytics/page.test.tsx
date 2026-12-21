import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";

import ModelAnalyticsPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));

const model = { events: 10, cases: 2, checksum: "a".repeat(64) };
const summary = (version: string) => ({
  id: `result-${version}`,
  algorithm: "performance",
  algorithm_version: version,
  created_at: "2026-12-18T10:00:00Z",
  checksum: "b".repeat(64),
  config: { completion: { end_activities: ["Close"], start_activities: [] }, lifecycle: { resources: "disambiguate" } },
});
const ok = (data: unknown) => ({ kind: "ok", data });
const down = { kind: "unreachable" };

/** Answers each endpoint the page asks for; a missing key answers "unreachable". */
function serve(answers: { results?: unknown; ends?: unknown; starts?: unknown }) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.includes("boundary=end")) return answers.ends ?? down;
    if (path.includes("boundary=start")) return answers.starts ?? down;
    if (path.endsWith("/analytics")) return answers.results ?? down;
    return ok(model);
  }) as typeof apiGet);
}

async function renderPage() {
  render(await ModelAnalyticsPage({ params: Promise.resolve({ id: "model-1" }) }));
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const page = (items: { activity: string; starts: number; ends: number }[]) => ok({ items, next_cursor: null });

describe("the model analytics page", () => {
  it("shows each result's algorithm and version, so two engine versions can be told apart", async () => {
    serve({ results: ok([summary("1.1.0"), { ...summary("1.0.0"), id: "old" }]), ends: page([]), starts: page([]) });
    await renderPage();
    const table = screen.getByRole("table");
    expect(within(table).getByRole("columnheader", { name: "Engine" })).toBeTruthy();
    expect(within(table).getByText("performance 1.1.0")).toBeTruthy();
    expect(within(table).getByText("performance 1.0.0")).toBeTruthy();
  });

  it("says no activity ends or starts a case only when those lists loaded empty", async () => {
    serve({ results: ok([]), ends: page([]), starts: page([]) });
    await renderPage();
    expect(screen.getByText("No activity ends a case in this model")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Compute analytics" }).hasAttribute("disabled")).toBe(false);
  });

  it("reports a failed end list as a failure, not as an empty list, and blocks the request", async () => {
    serve({ results: ok([]), ends: down, starts: page([{ activity: "Open", starts: 2, ends: 0 }]) });
    await renderPage();
    expect(screen.queryByText("No activity ends a case in this model")).toBeNull();
    expect(screen.getByText(/The activities that end a case could not be loaded/)).toBeTruthy();
    const submit = screen.getByRole("button", { name: "Compute analytics" });
    expect(submit.hasAttribute("disabled")).toBe(true);
    expect(submit.getAttribute("aria-describedby")).toBe("request-blocked");
    expect(screen.getByText(/Computing is unavailable until the end activities load/)).toBeTruthy();
  });

  it("does not raise the activities notice when only the results list failed", async () => {
    serve({ ends: page([{ activity: "Close", starts: 0, ends: 2 }]), starts: page([{ activity: "Open", starts: 2, ends: 0 }]) });
    await renderPage();
    expect(screen.getByText(/The results could not be loaded/)).toBeTruthy();
    expect(screen.queryByText(/could not be loaded; reload the page/)).toBeNull();
    expect(screen.queryByText(/Computing is unavailable/)).toBeNull();
    expect(screen.getByRole("button", { name: "Compute analytics" }).hasAttribute("disabled")).toBe(false);
  });
});
