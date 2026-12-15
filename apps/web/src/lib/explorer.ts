/**
 * Explorer state that lives in the URL, so every view and selection can be shared and
 * reloaded: thresholds, the selected activity or transition, and graph or list mode.
 */
import type { ActivityMetric, Distribution, Overlay, Schemas } from "@/lib/api";
import { count, counted } from "@/lib/format";

export type GraphView = Schemas["GraphViewResponse"];
export type ViewTooLarge = Schemas["GraphViewTooLarge"];
export type ViewActivity = Schemas["ViewActivity"];
export type ViewTransition = Schemas["ViewTransition"];

export type Selection = { kind: "activity" | "transition"; id: string } | null;
export type Mode = "graph" | "list";
/** What the graph shows on its transitions: how often, or how long between the events. */
export type Measure = "frequency" | "time";

/**
 * A threshold read from a URL: a count, or the text found where a count should be. Text
 * that is not a count is kept as found, so it can be shown and corrected, and no view is
 * requested in its place (F-14).
 */
export type UrlThreshold = number | { unreadable: string };

export type ExplorerState = {
  minActivity: UrlThreshold;
  minTransition: UrlThreshold;
  selection: Selection;
  mode: Mode;
  measure: Measure;
  /** The analytics result whose times are shown; null: the newest of the model. */
  analytics: string | null;
};

/** A parameter the explorer could not use. It is ignored, and the page says so. */
export type IgnoredParam = { name: "selected" | "mode" | "measure" | "analytics"; value: string };

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** `a.<uuid>` for an activity, `t.<uuid>` for a transition: the whole value, nothing else. */
const SELECTED = /^([at])\.([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/;

/** The largest threshold the API accepts. */
export const MAX_THRESHOLD = 2 ** 31 - 1;

/**
 * A threshold as typed or found in a URL: plain decimal digits from 1 to MAX_THRESHOLD
 * ("0x10", "1e3", " 5", "007" and "2.0" are not thresholds). Null otherwise.
 */
export function parseThreshold(text: string | null): number | null {
  if (text === null || !/^[1-9][0-9]{0,9}$/.test(text)) return null;
  const value = Number(text);
  return value <= MAX_THRESHOLD ? value : null;
}

function threshold(value: string | null): UrlThreshold {
  if (value === null) return 1;
  return parseThreshold(value) ?? { unreadable: value };
}

/**
 * The state a URL describes. A threshold that cannot be read is kept as found and loads
 * nothing; a selection or mode that cannot be read is ignored and reported. Neither ever
 * stands in for the complete view without saying so (F-14).
 */
export function parseExplorerParams(params: URLSearchParams): { state: ExplorerState; ignored: IgnoredParam[] } {
  const ignored: IgnoredParam[] = [];
  const selected = params.get("selected");
  const match = SELECTED.exec(selected ?? "");
  const selection: Selection =
    match?.[1] && match[2] ? { kind: match[1] === "a" ? "activity" : "transition", id: match[2] } : null;
  if (selected !== null && selection === null) ignored.push({ name: "selected", value: selected });
  const mode = params.get("mode");
  if (mode !== null && mode !== "graph" && mode !== "list") ignored.push({ name: "mode", value: mode });
  const measure = params.get("measure");
  if (measure !== null && measure !== "frequency" && measure !== "time") {
    ignored.push({ name: "measure", value: measure });
  }
  const analytics = params.get("analytics");
  if (analytics !== null && !UUID.test(analytics)) ignored.push({ name: "analytics", value: analytics });
  return {
    state: {
      minActivity: threshold(params.get("min_activity")),
      minTransition: threshold(params.get("min_transition")),
      selection,
      mode: mode === "list" ? "list" : "graph",
      measure: measure === "time" ? "time" : "frequency",
      analytics: analytics !== null && UUID.test(analytics) ? analytics : null,
    },
    ignored,
  };
}

/** Both thresholds as counts, or null while either is text that is not one. */
export function readableThresholds(state: Pick<ExplorerState, "minActivity" | "minTransition">) {
  const { minActivity, minTransition } = state;
  return typeof minActivity === "number" && typeof minTransition === "number" ? { minActivity, minTransition } : null;
}

/** As typed in the URL or the form: a count, or the unreadable text itself. */
export function thresholdText(value: UrlThreshold): string {
  return typeof value === "number" ? String(value) : value.unreadable;
}

/** Only non-default values appear, so the complete view has a clean URL. */
export function explorerSearch(state: ExplorerState): string {
  const params = new URLSearchParams();
  // Unreadable thresholds stay in the URL until corrected: another control never turns them
  // into a request for the complete view.
  if (state.minActivity !== 1) params.set("min_activity", thresholdText(state.minActivity));
  if (state.minTransition !== 1) params.set("min_transition", thresholdText(state.minTransition));
  if (state.selection) {
    params.set("selected", `${state.selection.kind === "activity" ? "a" : "t"}.${state.selection.id}`);
  }
  if (state.mode === "list") params.set("mode", "list");
  if (state.measure === "time") params.set("measure", "time");
  if (state.analytics) params.set("analytics", state.analytics);
  const search = params.toString();
  return search ? `?${search}` : "";
}

export type ViewResult =
  | { kind: "view"; view: GraphView }
  | { kind: "too_large"; refusal: ViewTooLarge }
  | { kind: "error"; message: string };

export function graphPath(modelId: string, minActivity: number, minTransition: number): string {
  const params = new URLSearchParams({
    min_activity_occurrences: String(minActivity),
    min_transition_occurrences: String(minTransition),
  });
  return `/api/v1/models/${modelId}/graph?${params}`;
}

/** Through the same-origin proxy (ADR-0016). An oversized view is a result, not an error. */
export async function fetchGraphView(
  modelId: string,
  minActivity: number,
  minTransition: number,
  signal?: AbortSignal,
): Promise<ViewResult> {
  try {
    const response = await fetch(graphPath(modelId, minActivity, minTransition), {
      headers: { accept: "application/json" },
      cache: "no-store",
      signal,
    });
    const body: unknown = await response.json().catch(() => null);
    if (response.ok) {
      const view = body as Partial<GraphView> | null;
      if (Array.isArray(view?.activities) && Array.isArray(view?.transitions) && view.counts) {
        return { kind: "view", view: view as GraphView };
      }
      return { kind: "error", message: "The view could not be loaded: the answer was not a view" };
    }
    const problem = (body ?? {}) as Record<string, unknown>;
    if (problem.type === "urn:pulse:problem:graph-view-too-large") {
      return { kind: "too_large", refusal: problem as unknown as ViewTooLarge };
    }
    const detail = typeof problem.detail === "string" ? problem.detail : undefined;
    const title = typeof problem.title === "string" ? problem.title : "The view could not be loaded";
    return { kind: "error", message: detail ? `${title}: ${detail}` : title };
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    return { kind: "error", message: "The view could not be loaded; the API did not answer" };
  }
}

export function activityLabel(activity: { activity: string; lifecycle?: string | null }): string {
  return activity.lifecycle ? `${activity.activity} · ${activity.lifecycle}` : activity.activity;
}

/** The figure line of a drawn activity; the layout sizes nodes from this same text. */
export function activityDetail(activity: Pick<ViewActivity, "occurrences" | "starts" | "ends">): string {
  const parts = [counted(activity.occurrences, "event")];
  if (activity.starts > 0) parts.push(`starts ${count(activity.starts)}`);
  if (activity.ends > 0) parts.push(`ends ${count(activity.ends)}`);
  return parts.join(" · ");
}

/**
 * The times an analytics result gives the elements of one view (ADR-0032): by node ID the
 * metrics of its activity, by edge ID the elapsed time of its transition.
 */
export type Timing = {
  resultId: string;
  viewId: string;
  activities: Map<string, ActivityMetric>;
  transitions: Map<string, Distribution>;
};

export function timingOf(overlay: Overlay): Timing {
  return {
    resultId: overlay.result_id,
    viewId: overlay.view_id,
    activities: new Map(overlay.activities.map((a) => [a.node.id, a.metrics])),
    transitions: new Map(overlay.transitions.map((t) => [t.edge_id, t.elapsed])),
  };
}

export function overlayPath(resultId: string, minActivity: number, minTransition: number): string {
  const params = new URLSearchParams({
    min_activity_occurrences: String(minActivity),
    min_transition_occurrences: String(minTransition),
  });
  return `/api/v1/analytics/${resultId}/overlay?${params}`;
}
