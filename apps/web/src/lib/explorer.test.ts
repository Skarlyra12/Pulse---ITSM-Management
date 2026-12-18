import { afterEach, describe, expect, it, vi } from "vitest";

import complete from "@/test/four-incidents.view.json";

import {
  activityDetail,
  activityLabel,
  type ExplorerState,
  explorerSearch,
  fetchGraphView,
  graphPath,
  parseExplorerParams,
  readableThresholds,
} from "./explorer";

const ACTIVITY = "3f0c8a2e-0d6b-5d0e-9a51-2b7c4e6f8a10";
const MODEL = complete.model_id;
const DEFAULTS: ExplorerState = {
  minActivity: 1,
  minTransition: 1,
  selection: null,
  mode: "graph",
  measure: "frequency",
  analytics: null,
};

const parse = (search: string) => parseExplorerParams(new URLSearchParams(search));

describe("explorer URL state", () => {
  it("defaults to the complete graph with nothing selected", () => {
    expect(parse("")).toEqual({ state: DEFAULTS, ignored: [] });
  });

  it("reads thresholds, a selection and the list mode", () => {
    expect(parse(`min_activity=3&min_transition=12&selected=t.${ACTIVITY}&mode=list`)).toEqual({
      state: {
        minActivity: 3,
        minTransition: 12,
        selection: { kind: "transition", id: ACTIVITY },
        mode: "list",
        measure: "frequency",
        analytics: null,
      },
      ignored: [],
    });
  });

  it.each(["0", "-2", "1.5", "abc", "0x10", "1e3", " 5", "05", "+5", "5_000", "", "2147483648", "9999999999999999"])(
    "keeps the unreadable threshold %j as found, and reads no thresholds (F-14)",
    (value) => {
      const { state, ignored } = parse(`min_activity=${encodeURIComponent(value)}&min_transition=4`);
      expect(state.minActivity).toEqual({ unreadable: value });
      expect(state.minTransition).toBe(4);
      expect(readableThresholds(state)).toBeNull(); // nothing is requested in its place
      expect(ignored).toEqual([]);
    },
  );

  it("reads the largest threshold the API accepts", () => {
    expect(readableThresholds(parse("min_activity=2147483647").state)).toEqual({
      minActivity: 2_147_483_647,
      minTransition: 1,
    });
  });

  it.each([
    `x.${ACTIVITY}`,
    "a.not-a-uuid",
    `a.${ACTIVITY.toUpperCase()}`,
    `a.${ACTIVITY}.extra`,
    "a.",
    ACTIVITY,
    "",
  ])("ignores the malformed selection %j, and says so", (selected) => {
    const { state, ignored } = parse(`selected=${encodeURIComponent(selected)}`);
    expect(state.selection).toBeNull();
    expect(ignored).toEqual([{ name: "selected", value: selected }]);
    expect(readableThresholds(state)).toEqual({ minActivity: 1, minTransition: 1 });
  });

  it("ignores an unknown mode, and says so; graph is the default spelled out", () => {
    expect(parse("mode=table")).toEqual({ state: DEFAULTS, ignored: [{ name: "mode", value: "table" }] });
    expect(parse("mode=graph")).toEqual({ state: DEFAULTS, ignored: [] });
  });

  it("writes only what differs from the complete view, and reads back the same state", () => {
    expect(explorerSearch(DEFAULTS)).toBe("");
    const state: ExplorerState = {
      minActivity: 2,
      minTransition: 1,
      selection: { kind: "activity", id: ACTIVITY },
      mode: "list",
      measure: "time",
      analytics: ACTIVITY,
    };
    const search = explorerSearch(state);
    expect(search).toBe(`?min_activity=2&selected=a.${ACTIVITY}&mode=list&measure=time&analytics=${ACTIVITY}`);
    expect(parse(search.slice(1))).toEqual({ state, ignored: [] });
  });

  it("reads the time measure and an analytics result, and ignores what it cannot read", () => {
    expect(parse(`measure=time&analytics=${ACTIVITY}`).state).toMatchObject({ measure: "time", analytics: ACTIVITY });
    expect(parse("measure=speed&analytics=latest")).toEqual({
      state: DEFAULTS,
      ignored: [
        { name: "measure", value: "speed" },
        { name: "analytics", value: "latest" },
      ],
    });
    expect(parse("measure=frequency")).toEqual({ state: DEFAULTS, ignored: [] });
  });

  it("keeps an unreadable threshold in the URL until it is corrected", () => {
    const { state } = parse("min_activity=abc&mode=table&selected=nope");
    // Switching to the list keeps the threshold as found and drops what was ignored.
    expect(explorerSearch({ ...state, mode: "list" })).toBe("?min_activity=abc&mode=list");
    expect(explorerSearch({ ...state, minActivity: 3 })).toBe("?min_activity=3");
  });

  it("asks the API for absolute thresholds", () => {
    expect(graphPath(ACTIVITY, 4, 9)).toBe(
      `/api/v1/models/${ACTIVITY}/graph?min_activity_occurrences=4&min_transition_occurrences=9`,
    );
  });
});

describe("activity text", () => {
  const [assign, , open, resolve] = complete.activities;

  it("names an activity with its lifecycle when the model keeps one", () => {
    expect(activityLabel({ activity: "Assign", lifecycle: null })).toBe("Assign");
    expect(activityLabel({ activity: "Assign", lifecycle: "start" })).toBe("Assign · start");
  });

  it("shows starts and ends only where a case begins or ends", () => {
    expect(activityDetail(assign!)).toBe("5 events");
    expect(activityDetail(open!)).toBe("4 events · starts 4");
    expect(activityDetail(resolve!)).toBe("4 events · ends 4");
  });
});

describe("fetching a view", () => {
  const respond = (status: number, body: unknown) =>
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } })),
    );
  afterEach(() => vi.unstubAllGlobals());

  it("returns the view, through the same-origin path", async () => {
    respond(200, complete);
    await expect(fetchGraphView(MODEL, 1, 1)).resolves.toEqual({ kind: "view", view: complete });
    expect(vi.mocked(fetch).mock.calls[0]![0]).toBe(graphPath(MODEL, 1, 1));
  });

  it("returns an oversized view as a refusal, not an error", async () => {
    const refusal = { type: "urn:pulse:problem:graph-view-too-large", title: "Too large", status: 422 };
    respond(422, refusal);
    await expect(fetchGraphView(MODEL, 1, 1)).resolves.toEqual({ kind: "too_large", refusal });
  });

  it("turns other problems into a message", async () => {
    respond(404, { type: "urn:pulse:problem:not-found", title: "Not found", detail: "No such model", status: 404 });
    await expect(fetchGraphView(MODEL, 1, 1)).resolves.toEqual({ kind: "error", message: "Not found: No such model" });
  });

  it("reports an API that does not answer, and lets an abort through", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))));
    await expect(fetchGraphView(MODEL, 1, 1)).resolves.toEqual({
      kind: "error",
      message: "The view could not be loaded; the API did not answer",
    });
    vi.stubGlobal("fetch", vi.fn(async () => Promise.reject(new DOMException("aborted", "AbortError"))));
    await expect(fetchGraphView(MODEL, 1, 1)).rejects.toThrow("aborted");
  });
});
