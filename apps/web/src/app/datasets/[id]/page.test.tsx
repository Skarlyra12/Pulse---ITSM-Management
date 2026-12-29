import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet, getPresentation, type Presentation } from "@/lib/api";
import { callApi } from "@/lib/client";
import groupings from "@/test/variants/grouping-list.json";

import DatasetPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn(), getPresentation: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok", data });

async function renderPage(
  variants: unknown,
  query: Record<string, string | string[]> = {},
  resourceNames: Presentation["resource_names"] = "recorded",
) {
  vi.mocked(getPresentation).mockResolvedValue({ resource_names: resourceNames });
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.includes("/variants")) return variants;
    if (path.endsWith("/models")) return ok([]);
    return ok({
      id: "d",
      name: "Sample",
      version: 1,
      event_count: 23,
      case_count: 9,
      activity_count: 3,
      source: { filename: "e.csv", format: "csv", bytes: 1, sha256: "a".repeat(64) },
    });
  }) as typeof apiGet);
  vi.mocked(callApi).mockResolvedValue({ items: [], next_cursor: null });
  render(await DatasetPage({ params: Promise.resolve({ id: "d" }), searchParams: Promise.resolve(query) }));
}

const section = () => within(screen.getByRole("region", { name: "Variants" }));

describe("the section Variants of a dataset", () => {
  it("lists each grouping with its variants and cases, each linked", async () => {
    await renderPage(ok(groupings));
    const id = groupings.items[0]!.id;
    expect(section().getByRole("link", { name: "4 variants" }).getAttribute("href")).toBe(`/variants/${id}`);
    expect(section().getByRole("link", { name: "9" }).getAttribute("href")).toBe(`/variants/${id}/cases`);
    expect(section().getByRole("button", { name: "Find variants" })).toBeTruthy();
  });

  it("says that none is computed only when the list loaded empty", async () => {
    await renderPage(ok({ items: [], next_cursor: null }));
    expect(section().getByText("No variants computed yet")).toBeTruthy();
  });

  it("reports a list that did not load", async () => {
    await renderPage({ kind: "unreachable" });
    expect(section().getByText("Variants cannot be listed while the API is unavailable")).toBeTruthy();
    expect(section().queryByText("No variants computed yet")).toBeNull();
  });

  it("asks for the events of the case in the address, and of none when it is unreadable", async () => {
    await renderPage(ok(groupings), { case: "A 1" });
    expect((screen.getByRole("textbox", { name: "Case ID" }) as HTMLInputElement).value).toBe("A 1");
    expect(vi.mocked(callApi).mock.calls[0]![0]).toContain("case_id=A+1");
    cleanup();
    vi.mocked(callApi).mockClear();
    await renderPage(ok(groupings), { case: ["a", "b"] });
    expect(screen.getByRole("alert").textContent).toBe("This address cannot be read. Correct case");
    expect(callApi).not.toHaveBeenCalled();
  });
});

describe("the section Events of a dataset", () => {
  const events = () => within(screen.getByRole("region", { name: "Events" }));

  it("says that resources are pseudonyms when the API says so", async () => {
    await renderPage(ok(groupings), {}, "pseudonymised");
    expect(await events().findByText(/Pseudonyms are not anonymity/)).toBeTruthy();
  });

  it("says nothing about pseudonyms when names are shown as recorded", async () => {
    await renderPage(ok(groupings));
    await act(async () => {});
    expect(getPresentation).toHaveBeenCalled();
    expect(events().queryByText(/pseudonym/i)).toBeNull();
  });
});
