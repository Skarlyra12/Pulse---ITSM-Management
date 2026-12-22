import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import cases from "@/test/variants/cases.json";
import grouping from "@/test/variants/grouping.json";

import VariantCasesPage from "./page";

vi.mock("next/navigation", () => ({ notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

async function renderPage(query: Record<string, string> = {}) {
  render(await VariantCasesPage({ params: Promise.resolve({ id: "g" }), searchParams: Promise.resolve(query) }));
}

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const serve = () => vi.mocked(apiGet).mockResolvedValue({ kind: "ok", data: grouping });

describe("the cases page", () => {
  it("asks the API for what the address says, and says it in words", async () => {
    serve();
    vi.mocked(callApi).mockResolvedValue({ ...cases, next_cursor: null });
    await renderPage({ variant: "3", outcome: "selected", ends_with: "Close" });
    expect(screen.getByText("Cases of variant 3")).toBeTruthy();
    expect(screen.getByText("Filter: last step Close")).toBeTruthy();
    expect(await screen.findByRole("table")).toBeTruthy();
    expect(vi.mocked(callApi).mock.calls[0]![0]).toBe(
      "/api/v1/variant-groupings/g/cases?ends_with=Close&variant=3&outcome=selected&limit=100",
    );
    expect(screen.getByRole("link", { name: "Back to the variants" }).getAttribute("href")).toBe(
      "/variants/g?ends_with=Close",
    );
  });

  it("links each case's variant, keeping the filter", async () => {
    serve();
    vi.mocked(callApi).mockResolvedValue({ ...cases, next_cursor: null });
    await renderPage({ ends_with: "Ship" });
    expect(await screen.findByRole("columnheader", { name: "Variant" })).toBeTruthy();
    // The variants of the cases L1, L3, L4 and L5.
    const hrefs = screen
      .getAllByRole("link")
      .map((link) => link.getAttribute("href")!)
      .filter((href) => href.startsWith("/variants/g/variants/"));
    expect(hrefs).toEqual([3, 4, 1, 2].map((number) => `/variants/g/variants/${number}?ends_with=Ship`));
  });

  it.each([
    [{ variant: "first" }, "variant"],
    [{ outcome: "selected" }, "outcome"],
    [{ without_steps: "yes" }, "without steps"],
  ])("loads nothing for an unreadable address %#", async (query, control) => {
    serve();
    await renderPage(query as Record<string, string>);
    expect(screen.getByRole("alert").textContent).toContain(`Correct ${control}`);
    expect(callApi).not.toHaveBeenCalled();
  });

  it("reports a list that did not load, never an empty list", async () => {
    serve();
    vi.mocked(callApi).mockRejectedValue(
      new ApiProblem(422, "Activity not in the grouping", "1 name", "urn:pulse:problem:unknown-activity", "r"),
    );
    await renderPage({ ends_with: "Nope" });
    expect((await screen.findByRole("alert")).textContent).toContain("The cases could not be loaded");
    expect(screen.queryByText("No cases")).toBeNull();
  });

  it("shows nothing but a message while the grouping cannot be loaded", async () => {
    vi.mocked(apiGet).mockResolvedValue({ kind: "unreachable" });
    await renderPage();
    expect(screen.getByText("The cases cannot be shown while the API is unavailable")).toBeTruthy();
    expect(callApi).not.toHaveBeenCalled();
  });
});
