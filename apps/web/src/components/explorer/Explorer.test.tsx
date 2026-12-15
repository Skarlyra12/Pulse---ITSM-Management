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

// The page's URL, as both the browser and the mocked Next.js hooks see it. Later changes
// reach only the browser's URL: as when Next.js has not yet synced useSearchParams.
const realReplace = window.history.replaceState.bind(window.history);
function visit(search: string) {
  navigation.search = new URLSearchParams(search);
  realReplace(null, "", search ? `${PATH}?${search}` : PATH);
}

function answer(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } })),
  );
}

beforeEach(() => {
  visit("");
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
    visit("mode=list");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    expect(screen.getByText("Loading the view")).toBeTruthy();
    expect((await screen.findByRole("status")).textContent).toContain("Complete model");
    expect(vi.mocked(fetch).mock.calls[0]![0]).toBe(
      `/api/v1/models/${MODEL}/graph?min_activity_occurrences=1&min_transition_occurrences=1`,
    );
  });

  it("keeps every choice in the URL: selection, thresholds and mode", async () => {
    visit("mode=list");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    const tables = await screen.findAllByRole("table");
    await userEvent.click(within(tables[0]!).getByRole("button", { name: "Assign" }));
    expect(replaced()).toBe(`${PATH}?selected=a.${id("Assign")}&mode=list`);

    const field = screen.getByLabelText("Hide transitions observed fewer times than");
    await userEvent.clear(field);
    await userEvent.type(field, "2");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    // Before the page re-renders with the selection, the next choice keeps it.
    expect(replaced()).toBe(`${PATH}?min_transition=2&selected=a.${id("Assign")}&mode=list`);

    await userEvent.click(screen.getByRole("button", { name: "Graph" }));
    expect(replaced()).toBe(`${PATH}?min_transition=2&selected=a.${id("Assign")}`);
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
    visit(`selected=a.${id("Open")}`);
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
    visit(`mode=list&selected=a.${id("Assign")}`);
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    await screen.findByRole("status");
    const live = document.querySelector('[aria-live="polite"]');
    expect(live?.textContent).toBe("Selected Assign: 5 events in 4 cases");
  });

  it("loads nothing for a link whose threshold is not a count, and says how to correct it (F-14)", async () => {
    visit("min_activity=abc&min_transition=4");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    const alert = screen.getByRole("alert");
    expect(alert.textContent).toBe(
      "This link's activity threshold “abc” is not a whole number from 1 to 2,147,483,647, so no view was loaded. Correct it and apply, or show the complete model",
    );
    const activity = screen.getByLabelText<HTMLInputElement>("Hide activities with fewer events than");
    const transition = screen.getByLabelText<HTMLInputElement>("Hide transitions observed fewer times than");
    expect(activity.value).toBe("abc");
    expect(activity.getAttribute("aria-invalid")).toBe("true");
    expect(activity.getAttribute("aria-describedby")).toBe(alert.id);
    expect(transition.value).toBe("4");
    expect(transition.getAttribute("aria-invalid")).toBeNull();
    expect(screen.getByText("No view is loaded until the thresholds are corrected")).toBeTruthy();
    expect(screen.queryByText("Loading the view")).toBeNull();

    // Another control keeps the threshold as found: it never loads the complete view instead.
    await userEvent.click(screen.getByRole("button", { name: "List" }));
    expect(replaced()).toBe(`${PATH}?min_activity=abc&min_transition=4&mode=list`);
    expect(fetch).not.toHaveBeenCalled();

    await userEvent.clear(activity);
    await userEvent.type(activity, "3");
    await userEvent.click(screen.getByRole("button", { name: "Apply" }));
    expect(replaced()).toBe(`${PATH}?min_activity=3&min_transition=4&mode=list`);
  });

  it("names both unreadable thresholds, and loads the complete model only when asked", async () => {
    visit("min_activity=05&min_transition=");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    expect(screen.getByRole("alert").textContent).toContain(
      "activity threshold “05” and transition threshold “” are not whole numbers from 1 to 2,147,483,647",
    );
    await userEvent.click(screen.getByRole("button", { name: "Show the complete model" }));
    expect(replaced()).toBe(PATH);
    expect(fetch).not.toHaveBeenCalled();
  });

  it("ignores a selection or mode it cannot read, says so, and loads the view", async () => {
    visit("selected=nope&mode=table");
    answer(200, complete);
    render(<Explorer modelId={MODEL} />);
    expect(screen.getByText(/This link's selection “nope” is not an activity or transition reference/).textContent).toContain(
      "This link's display mode “table” is not graph or list, so the graph is shown.",
    );
    expect(await screen.findByRole("group", { name: "Assign: 5 events in 4 cases" })).toBeTruthy();
    expect(vi.mocked(fetch)).toHaveBeenCalledTimes(1);
  });

  it("offers the list when no worker can arrange a view over the main-thread budget (F-13)", async () => {
    answer(200, complete);
    render(<Explorer modelId={MODEL} mainThreadBudget={{ maxActivities: 3, maxTransitions: 200 }} />);
    expect((await screen.findByText(/could not start the background worker/)).textContent).toBe(
      "This browser could not start the background worker that arranges graphs. Without it, the page arranges at most 3 activities and 200 transitions itself, so that it never freezes; this view has 4 activities and 5 transitions. The list shows the same view, or raise the thresholds.",
    );
    expect(screen.queryByRole("group", { name: "Assign: 5 events in 4 cases" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Show the list" }));
    expect(replaced()).toBe(`${PATH}?mode=list`);
  });

  it("says when arranging on the page is turned off", async () => {
    answer(200, complete);
    render(<Explorer modelId={MODEL} mainThreadBudget={{ maxActivities: 0, maxTransitions: 0 }} />);
    expect((await screen.findByText(/turned off here/)).textContent).toBe(
      "This browser could not start the background worker that arranges graphs. Arranging graphs on the page itself is turned off here, so the page never freezes. The list shows the same view of 4 activities and 5 transitions.",
    );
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
