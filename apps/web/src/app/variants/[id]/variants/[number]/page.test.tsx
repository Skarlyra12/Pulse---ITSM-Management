import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { callApi } from "@/lib/client";
import cases from "@/test/variants/cases.json";
import grouping from "@/test/variants/grouping.json";
import variant from "@/test/variants/variant.json";

import VariantPage from "./page";

vi.mock("next/navigation", () => ({ notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

async function renderPage(query: Record<string, string> = {}) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => ({
    kind: "ok",
    data: path.includes("/variants/") ? variant : grouping,
  })) as typeof apiGet);
  vi.mocked(callApi).mockImplementation((async (path: string) =>
    path.includes("/steps")
      ? { items: variant.first_steps.map((activity, i) => ({ number: i + 1, activity })), next_cursor: null }
      : { ...cases, next_cursor: null }) as typeof callApi);
  render(await VariantPage({ params: Promise.resolve({ id: "g", number: "3" }), searchParams: Promise.resolve(query) }));
}

const fact = (name: string) => screen.getByText(name, { selector: "dt" }).nextElementSibling!;

describe("the page of one variant", () => {
  it("shows rank, cases, share and steps, and links to its cases", async () => {
    await renderPage();
    // Number 3: 2 of 7 cases with a completed activity is 28.6%; three variants tie at rank 1.
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Variant 3");
    expect(fact("Rank").textContent).toBe("=1");
    expect(fact("Cases").textContent).toBe("2");
    expect(fact("Cases").querySelector("a")!.getAttribute("href")).toBe("/variants/g/cases?variant=3");
    expect(fact("Share of 7").textContent).toBe("28.6%");
    expect(fact("Steps").textContent).toBe("2");
    expect(await screen.findByRole("list", { name: "Steps of variant 3" })).toBeTruthy();
    expect(await screen.findByRole("link", { name: "Events of case L1" })).toBeTruthy();
    expect(vi.mocked(callApi).mock.calls.map((call) => call[0])).toContain(
      "/api/v1/variant-groupings/g/cases?variant=3&limit=100",
    );
  });

  it("lists its cases without a column that would repeat the variant", async () => {
    await renderPage();
    await screen.findByRole("link", { name: "Events of case L1" });
    expect(screen.queryByRole("columnheader", { name: "Variant" })).toBeNull();
    expect(screen.getByRole("columnheader", { name: "Case" })).toBeTruthy();
    const hrefs = screen.getAllByRole("link").map((link) => link.getAttribute("href")!);
    expect(hrefs.filter((href) => href.startsWith("/variants/g/variants/"))).toEqual([]);
  });

  it("heads each section like the older pages do", async () => {
    await renderPage();
    for (const heading of screen.getAllByRole("heading", { level: 2 })) {
      expect(heading.parentElement!.className).toContain("sectionHead");
    }
  });

  it("says nothing of a recorded order or of repetitions when there are none", async () => {
    await renderPage();
    expect(screen.getByRole("heading", { name: "Steps" })).toBeTruthy();
    expect(screen.queryByText(/Recorded as/)).toBeNull();
    expect(screen.queryByText(/order-dependent case/)).toBeNull();
    expect(screen.queryByRole("heading", { name: "Activities that repeat" })).toBeNull();
  });

  it("keeps the reader's filter on the way back", async () => {
    await renderPage({ ends_with: "Ship" });
    expect(screen.getByRole("link", { name: "Back to the variants" }).getAttribute("href")).toBe(
      "/variants/g?ends_with=Ship",
    );
  });
});
