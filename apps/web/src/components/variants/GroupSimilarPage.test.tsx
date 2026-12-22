/** What the variants page offers for "Similar variants", for each state of the stored results. */
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import VariantsPage from "@/app/variants/[id]/page";
import { apiGet } from "@/lib/api";
import { callApi } from "@/lib/client";
import activities from "@/test/variants/activities.json";
import list from "@/test/variants/clustering-list.json";
import clustering from "@/test/variants/clustering.json";
import grouping from "@/test/variants/grouping.json";
import ranking from "@/test/variants/ranking.json";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const ok = (data: unknown) => ({ kind: "ok", data });
const down = { kind: "unreachable" };

/** `listed` answers the list of clusterings, `newest` the request for the first of them. */
async function renderPage(listed: unknown, newest: unknown = down) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    if (path.includes("/clusterings?")) return listed;
    if (path.includes("/variant-clusterings/")) return newest;
    if (path.includes("/activities")) return ok({ ...activities, next_cursor: null });
    if (path.includes("/datasets/")) return ok({ name: "Sample", version: 1 });
    return ok(grouping);
  }) as typeof apiGet);
  vi.mocked(callApi).mockResolvedValue({ ...ranking, next_cursor: null });
  render(await VariantsPage({ params: Promise.resolve({ id: "g" }), searchParams: Promise.resolve({}) }));
}

const address = `/variant-clusterings/${list.items[0]!.id}`;
const button = () => screen.queryByRole("button", { name: "Group similar variants" });
const link = (name: string) => screen.queryByRole("link", { name })?.getAttribute("href") ?? null;
const NOT_LISTED = "Whether these variants are already grouped could not be loaded";
const NOT_CHECKED = "Whether this version of the code made this result could not be loaded";

describe("the way from the variants to similar variants", () => {
  it("links a current clustering and offers no button", async () => {
    await renderPage(ok(list), ok(clustering));
    expect(link("Similar variants")).toBe(address);
    expect(button()).toBeNull();
    expect(screen.queryByText(NOT_LISTED)).toBeNull();
    expect(screen.queryByText(NOT_CHECKED)).toBeNull();
  });

  it("offers the button beside a clustering of an earlier version", async () => {
    await renderPage(ok(list), ok({ ...clustering, current: false }));
    expect(button()).toBeTruthy();
    expect(link("Similar variants from an earlier version")).toBe(address);
    expect(link("Similar variants")).toBeNull();
  });

  it("offers only the button when there is none yet", async () => {
    await renderPage(ok({ items: [], next_cursor: null }));
    expect(button()).toBeTruthy();
    expect(link("Similar variants")).toBeNull();
    expect(screen.queryByText(NOT_LISTED)).toBeNull();
    expect(screen.queryByText(NOT_CHECKED)).toBeNull();
  });

  it("says that it does not know when the list did not load", async () => {
    await renderPage(down);
    expect(screen.getByText(NOT_LISTED)).toBeTruthy();
    expect(button()).toBeTruthy();
    expect(link("Similar variants")).toBeNull();
  });

  it("links the listed clustering when only its own request failed", async () => {
    await renderPage(ok(list), down);
    expect(link("Similar variants")).toBe(address);
    expect(screen.getByText(NOT_CHECKED)).toBeTruthy();
    expect(screen.queryByText(NOT_LISTED)).toBeNull();
    expect(button()).toBeNull();
  });
});
