import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import activities from "@/test/variants/activities.json";
import grouping from "@/test/variants/grouping.json";
import filtered from "@/test/variants/ranking-filtered.json";
import ranking from "@/test/variants/ranking.json";

import VariantsPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

const ok = (data: unknown) => ({ kind: "ok", data });
const down = { kind: "unreachable" };

/** Answers each endpoint the page asks for; a missing key answers "unreachable". */
function serve(answers: { grouping?: unknown; activities?: unknown }) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.includes("/activities")) {
      if (!answers.activities) return down;
      return path.includes("cursor=") ? ok({ items: [], next_cursor: null }) : answers.activities;
    }
    if (path.includes("/datasets/")) return ok({ name: "Sample", version: 1 });
    return answers.grouping ?? down;
  }) as typeof apiGet);
}

async function renderPage(query: Record<string, string> = {}) {
  render(await VariantsPage({ params: Promise.resolve({ id: "g" }), searchParams: Promise.resolve(query) }));
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const link = (name: string) => screen.getByRole("link", { name }).getAttribute("href");

describe("the variants page", () => {
  it("states its rule and every exclusion, each linked to its cases", async () => {
    serve({ grouping: ok(grouping), activities: ok(activities) });
    vi.mocked(callApi).mockResolvedValue({ ...ranking, next_cursor: null });
    await renderPage();
    expect(screen.getByText("A step is a completed activity, in the order of the source file")).toBeTruthy();
    // 1+1+1+1+6+1+1 = 12 events that are not steps, and 9 - 7 = 2 cases without one.
    expect(link("12 events in 7 cases")).toBe("/variants/g/cases?with_other_events=true");
    expect(screen.getByText(/6 start/)).toBeTruthy();
    expect(link("2 cases")).toBe("/variants/g/cases?without_steps=true");
    expect(screen.getByText("Never completed: Pack")).toBeTruthy();
    // No order-dependent case: that line is hidden (AC-11).
    expect(screen.queryByText(/at the same instant/)).toBeNull();
  });

  it("puts each fact under its own name, linked to its cases", async () => {
    serve({ grouping: ok(grouping), activities: ok(activities) });
    vi.mocked(callApi).mockResolvedValue({ ...ranking, next_cursor: null });
    await renderPage();
    const fact = (name: string) => screen.getByText(name, { selector: "dt" }).nextElementSibling!;
    expect(fact("Variants").textContent).toBe("4");
    expect(fact("Cases with a completed activity").textContent).toBe("7");
    expect(fact("Cases with a completed activity").querySelector("a")!.getAttribute("href")).toBe(
      "/variants/g/cases?without_steps=false",
    );
    expect(fact("Cases in all").textContent).toBe("9");
    expect(fact("Cases in all").querySelector("a")!.getAttribute("href")).toBe("/variants/g/cases");
  });

  it("announces the ranking in a live region that outlives a filter", async () => {
    serve({ grouping: ok(grouping), activities: ok(activities) });
    vi.mocked(callApi).mockResolvedValue({ ...ranking, next_cursor: null });
    const props = (query: Record<string, string>) => ({
      params: Promise.resolve({ id: "g" }),
      searchParams: Promise.resolve(query),
    });
    const view = render(await VariantsPage(props({})));
    const region = screen.getByRole("status");
    await waitFor(() => expect(region.textContent).toBe("Selected cases: 7"));

    vi.mocked(callApi).mockResolvedValue({ ...filtered, next_cursor: null });
    view.rerender(await VariantsPage(props({ ends_with: "Close" })));
    await waitFor(() => expect(region.textContent).toBe("Selected cases: 3, borderline: 1"));
    expect(screen.getByRole("status")).toBe(region);

    vi.mocked(callApi).mockRejectedValue(new ApiProblem(503, "Query timeout", undefined, "about:blank", "r"));
    view.rerender(await VariantsPage(props({ ends_with: "Ship" })));
    await waitFor(() => expect(region.textContent).toBe("The ranking could not be loaded: Query timeout"));
  });

  it("moves the focus to the ranking when the filter is cleared", async () => {
    serve({ grouping: ok(grouping), activities: ok(activities) });
    vi.mocked(callApi).mockResolvedValue({ ...filtered, next_cursor: null });
    await renderPage({ ends_with: "Close" });
    await userEvent.click(await screen.findByRole("button", { name: "Clear the filter" }));
    expect(document.activeElement).toBe(screen.getByRole("heading", { name: "Ranking" }));
  });

  it("loads nothing for an unreadable address and does not repeat the value", async () => {
    serve({ grouping: ok(grouping), activities: ok(activities) });
    await renderPage({ from: "tomorrow" });
    const ranking = within(screen.getByRole("region", { name: "Ranking" }));
    expect(ranking.getByRole("alert").textContent).toContain("Correct From");
    expect(screen.getByLabelText("From").getAttribute("aria-invalid")).toBe("true");
    expect(document.body.textContent).not.toContain("tomorrow");
    expect(callApi).not.toHaveBeenCalled();
  });

  it("shows nothing but a message while the grouping cannot be loaded", async () => {
    serve({});
    await renderPage();
    expect(screen.getByText("The variants cannot be shown while the API is unavailable")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("reports activities that did not load, not an empty list of them", async () => {
    serve({ grouping: ok(grouping) });
    vi.mocked(callApi).mockResolvedValue({ ...ranking, next_cursor: null });
    await renderPage();
    expect(screen.getByText("1 activity never completed; their names could not be loaded")).toBeTruthy();
    expect(screen.getAllByText(/The activities could not be loaded/)).toHaveLength(2);
  });
});
