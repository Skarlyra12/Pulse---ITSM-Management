/** Loads that fail on the comparison pages: each is said, and nothing reads as empty. */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import cases from "@/test/variants/comparison-cases.json";
import comparison from "@/test/variants/comparison.json";
import grouping from "@/test/variants/grouping.json";

import CasesPage from "./cases/page";
import ComparisonPage from "./page";

const notFound = vi.fn(() => {
  throw new Error("not found");
});
vi.mock("next/navigation", () => ({ notFound: () => notFound() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.mocked(apiGet).mockReset();
  vi.mocked(callApi).mockReset();
});

const ok = (data: unknown) => ({ kind: "ok" as const, data });
const problem = new ApiProblem(503, "Query timeout", undefined, "about:blank", "r");
const props = (query: Record<string, string> = {}) => ({
  params: Promise.resolve({ id: comparison.id }),
  searchParams: Promise.resolve(query),
});

function serve(answers: { comparison?: unknown; grouping?: unknown }) {
  vi.mocked(apiGet).mockImplementation((async (path: string) =>
    (path.includes("/variant-comparisons/") ? answers.comparison : answers.grouping) ?? {
      kind: "unreachable",
    }) as typeof apiGet);
}

describe("the comparison page", () => {
  it("shows only a message while the comparison cannot be loaded", async () => {
    serve({});
    render(await ComparisonPage(props()));
    expect(screen.getByText("The comparison cannot be shown while the API is unavailable")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    expect(callApi).not.toHaveBeenCalled();
  });

  it("is not found after its dataset was deleted", async () => {
    serve({ comparison: { kind: "not_found" } });
    await expect(ComparisonPage(props())).rejects.toThrow("not found");
  });

  it("keeps the answer when the rows did not load", async () => {
    serve({ comparison: ok(comparison) });
    vi.mocked(callApi).mockRejectedValue(problem);
    render(await ComparisonPage(props()));
    expect(document.body.textContent).toContain("1 variant occurs in both.");
    expect(await screen.findByRole("button", { name: "Try again" })).toBeTruthy();
    expect(screen.queryByText("No variants")).toBeNull();
  });

  it("loads no rows for an unreadable class and does not repeat the value", async () => {
    serve({ comparison: ok(comparison) });
    render(await ComparisonPage(props({ change: "brand_new" })));
    expect(screen.getByRole("alert").textContent).toContain("Correct change");
    expect(document.body.textContent).not.toContain("brand_new");
    expect(callApi).not.toHaveBeenCalled();
  });
});

describe("the cases of a side", () => {
  it("opens the recorded cases, without a variant column when one variant is chosen", async () => {
    serve({ comparison: ok(comparison), grouping: ok(grouping) });
    vi.mocked(callApi).mockResolvedValue({ ...cases, next_cursor: null });
    render(await CasesPage(props({ side: "b", variant: "2" })));
    expect(await screen.findByRole("link", { name: "Events of case A3" })).toBeTruthy();
    expect(screen.queryByRole("columnheader", { name: "Variant" })).toBeNull();
    expect(screen.getByText("Cases selected by B")).toBeTruthy();
    expect(vi.mocked(callApi).mock.calls[0]![0]).toContain("/cases?side=b&variant=2&limit=100");
  });

  it("says when the grouping or the list did not load", async () => {
    serve({ comparison: ok(comparison) });
    render(await CasesPage(props({ side: "a" })));
    expect(screen.getByText("The cases cannot be shown while the API is unavailable")).toBeTruthy();
    cleanup();

    serve({ comparison: ok(comparison), grouping: ok(grouping) });
    vi.mocked(callApi).mockRejectedValue(problem);
    render(await CasesPage(props({ side: "a" })));
    expect((await screen.findByRole("alert")).textContent).toContain("The cases could not be loaded");
    expect(screen.queryByText("No cases")).toBeNull();
  });

  it("loads nothing without a readable side", async () => {
    serve({ comparison: ok(comparison), grouping: ok(grouping) });
    render(await CasesPage(props({ side: "c" })));
    expect(screen.getByRole("alert").textContent).toContain("Correct side");
    expect(callApi).not.toHaveBeenCalled();
  });
});
