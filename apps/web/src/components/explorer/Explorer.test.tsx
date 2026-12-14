import { cleanup, render, renderHook, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { activityDetail, activityLabel, type GraphView } from "@/lib/explorer";
import { computeLayout } from "@/lib/layout-engine";
import { useLayout } from "@/lib/useLayout";
import completeJson from "@/test/four-incidents.view.json";

import { Explorer } from "./Explorer";

const complete = completeJson as GraphView;
const MODEL = complete.model_id;
const PATH = `/models/${MODEL}/explore`;
const id = (name: string) => complete.activities.find((a) => a.activity === name)!.id;

const navigation = vi.hoisted(() => ({ search: new URLSearchParams() }));
vi.mock("next/navigation", () => ({
  usePathname: () => `/models/${MODEL_FOR_MOCK}/explore`,
  useSearchParams: () => navigation.search,
}));
const replaced = () => vi.mocked(window.history.replaceState).mock.calls.at(-1)?.[2];
const MODEL_FOR_MOCK = completeJson.model_id;

function answer(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } })),
  );
}

beforeEach(() => {
  navigation.search = new URLSearchParams();
  vi.spyOn(window.history, "replaceState");
  // jsdom has no layout engine; React Flow only needs these to exist.
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  );
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: false,
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }));
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Explorer", () => {
  it("asks for the view in the URL and says whether it is complete", async () => {
    navigation.search = new URLSearchParams("mode=list");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    expect(screen.getByText("Loading the view")).toBeTruthy();
    expect((await screen.findByRole("status")).textContent).toContain("Complete model");
    expect(vi.mocked(fetch).mock.calls[0]![0]).toBe(
      `/api/v1/models/${MODEL}/graph?min_activity_occurrences=1&min_transition_occurrences=1`,
    );
  });

  it("keeps every choice in the URL: selection, thresholds and mode", async () => {
    navigation.search = new URLSearchParams("mode=list");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    const tables = await screen.findAllByRole("table");
    await userEvent.click(within(tables[0]!).getByRole("button", { name: "Assign" }));
    expect(replaced()).toBe(`${PATH}?selected=a.${id("Assign")}&mode=list`);

    const field = screen.getByLabelText("Hide transitions observed fewer times than");
    await userEvent.clear(field);
    await userEvent.type(field, "2");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(replaced()).toBe(`${PATH}?min_transition=2&mode=list`);

    await userEvent.click(screen.getByRole("button", { name: "Graph" }));
    expect(replaced()).toBe(PATH);
  });

  it("draws the graph with an accessible name for every activity", async () => {
    // Edges need measured handles, which jsdom cannot give: the end-to-end tests cover them.
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    for (const name of ["Open: 4 events in 4 cases, starts 4 cases", "Assign: 5 events in 4 cases"]) {
      expect(await screen.findByRole("group", { name })).toBeTruthy();
    }
  });

  it("offers the server's filter when a view is too large to draw, and keeps the selection", async () => {
    navigation.search = new URLSearchParams(`selected=a.${id("Open")}`);
    answer(422, {
      type: "urn:pulse:problem:graph-view-too-large",
      title: "Graph view too large",
      status: 422,
      visible_activities: 4,
      visible_transitions: 5,
      max_activities: 2,
      max_transitions: 1500,
      suggested_filter: { min_activity_occurrences: 5, min_transition_occurrences: 1 },
      suggested_visible_activities: 1,
      suggested_visible_transitions: 0,
    });
    render(<Explorer modelId={MODEL} />);
    await userEvent.click(await screen.findByRole("button", { name: /at least 5 events/ }));
    expect(replaced()).toBe(`${PATH}?min_activity=5&selected=a.${id("Open")}`);
    expect(screen.queryByRole("status")).toBeNull();
  });

  it("shows the API's problem when the view cannot be loaded, and tries again on request", async () => {
    answer(404, { type: "urn:pulse:problem:not-found", title: "Not found", detail: "No such model", status: 404 });
    render(<Explorer modelId={MODEL} />);
    expect((await screen.findByRole("alert")).textContent).toContain("Not found: No such model");
    answer(200, complete);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect((await screen.findByRole("status")).textContent).toContain("Complete model");
  });

  it("announces a selection in one sentence", async () => {
    navigation.search = new URLSearchParams(`mode=list&selected=a.${id("Assign")}`);
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    await screen.findByRole("status");
    const live = document.querySelector('[aria-live="polite"]');
    expect(live?.textContent).toBe("Selected Assign: 5 events in 4 cases");
  });

});

describe("useLayout", () => {
  it("lays out on the main thread where no worker can start, with the same result", async () => {
    // jsdom has no Worker: the hook falls back to the engine, loaded on demand.
    const nodes = complete.activities.map((a) => ({ id: a.id, label: activityLabel(a), detail: activityDetail(a), starts: a.starts }));
    const edges = complete.transitions.map((t) => ({ id: t.id, source: t.source, target: t.target, occurrences: t.occurrences }));
    const { result } = renderHook(() => useLayout(complete.view_id, nodes, edges, "LR"));
    await waitFor(() => expect(result.current.layout).not.toBeNull());
    expect(result.current.layout).toEqual(await computeLayout(nodes, edges, "LR"));
  });
});
