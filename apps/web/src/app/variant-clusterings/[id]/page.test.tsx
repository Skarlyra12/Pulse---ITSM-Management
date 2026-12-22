import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { apiGet } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import members from "@/test/variants/cluster-members.json";
import leftOut from "@/test/variants/clustering-left-out.json";
import clustering from "@/test/variants/clustering.json";
import clusters from "@/test/variants/clusters.json";
import grouping from "@/test/variants/grouping.json";

import ClusteringPage from "./page";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }), notFound: vi.fn() }));
vi.mock("@/lib/api", () => ({ apiGet: vi.fn() }));
vi.mock("@/lib/client", async (original) => ({ ...(await original<object>()), callApi: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.resetAllMocks();
});

const problem = new ApiProblem(503, "Query timeout", undefined, "about:blank", "r");

async function renderPage(answers: Record<string, unknown>) {
  vi.mocked(apiGet).mockImplementation((async (path: string) => {
    const key = path.includes("/clusters?") ? "head" : path.includes("/variant-groupings/") ? "grouping" : "clustering";
    return answers[key] === undefined ? { kind: "unreachable" } : { kind: "ok", data: answers[key] };
  }) as typeof apiGet);
  render(await ClusteringPage({ params: Promise.resolve({ id: "c" }), searchParams: Promise.resolve({}) }));
}

const all = { clustering, grouping, head: clusters };

describe("a load that failed", () => {
  it("shows nothing but a message while the clustering cannot be loaded", async () => {
    await renderPage({});
    expect(screen.getByText("The similar variants cannot be shown while the API is unavailable")).toBeTruthy();
    expect(screen.queryByRole("heading")).toBeNull();
  });

  it("says that it cannot tell whether the recorded order is certain", async () => {
    vi.mocked(callApi).mockResolvedValue({ ...clusters, next_cursor: null });
    await renderPage({ clustering, head: clusters });
    expect(screen.getByText("Whether the recorded order of any case is uncertain could not be loaded")).toBeTruthy();
    // Unknown is not proven: each of the three trace lines keeps its label.
    expect(await screen.findAllByText("Recorded as")).toHaveLength(3);
  });

  it("never shows groups that did not load as none", async () => {
    vi.mocked(callApi).mockRejectedValue(problem);
    await renderPage({ clustering, grouping });
    expect(await screen.findByText("The groups could not be loaded: Query timeout")).toBeTruthy();
    expect(screen.queryByText("No groups")).toBeNull();
    expect(screen.queryByText(/groups? at 1 step/)).toBeNull();
    // The guarantee and the scope do not depend on the list.
    expect(screen.getByText(/can be up to 2 steps apart/)).toBeTruthy();
    expect(screen.getByRole("list", { name: "Variants that take part" })).toBeTruthy();
  });

  it("says which list of left out variants did not load", async () => {
    vi.mocked(callApi).mockRejectedValue(problem);
    await renderPage({ ...all, clustering: leftOut });
    expect(await screen.findAllByText("These variants could not be loaded: Query timeout")).toHaveLength(2);
    expect(screen.queryByText("No variants")).toBeNull();
  });

  it("reports members and a difference that did not load, and tries again", async () => {
    vi.mocked(callApi).mockImplementation((async (path: string) => {
      if (path.includes("/clusters?")) return { ...clusters, next_cursor: null };
      throw problem;
    }) as typeof callApi);
    await renderPage(all);
    const button = await screen.findByRole("button", { name: "Show the 4 variants in the group of variant 2" });
    await userEvent.click(button);
    expect(
      await screen.findByText("The variants of the group of variant 2 could not be loaded: Query timeout"),
    ).toBeTruthy();
    expect(screen.queryByText("No variants")).toBeNull();

    vi.mocked(callApi).mockImplementation((async (path: string) => {
      if (path.includes("/members")) return { ...members, next_cursor: null };
      throw problem;
    }) as typeof callApi);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("The difference of variant 1 could not be loaded: Query timeout")).toBeTruthy();
    for (const number of [1, 3, 4]) {
      expect(await screen.findByRole("button", { name: `Try again for variant ${number}` })).toBeTruthy();
    }
  });
});
