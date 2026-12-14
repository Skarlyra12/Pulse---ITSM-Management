/**
 * Explorer state that lives in the URL, so every view and selection can be shared and
 * reloaded: thresholds, the selected activity or transition, and graph or list mode.
 */
import type { Schemas } from "@/lib/api";
import { count, counted } from "@/lib/format";

export type GraphView = Schemas["GraphViewResponse"];
export type ViewTooLarge = Schemas["GraphViewTooLarge"];
export type ViewActivity = Schemas["ViewActivity"];
export type ViewTransition = Schemas["ViewTransition"];

export type Selection = { kind: "activity" | "transition"; id: string } | null;
export type Mode = "graph" | "list";

export type ExplorerState = {
  minActivity: number;
  minTransition: number;
  selection: Selection;
  mode: Mode;
};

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

function threshold(value: string | null): number {
  return parseThreshold(value) ?? 1;
}

/** Unknown or malformed parameters fall back to the complete view, never to an error. */
export function parseExplorerParams(params: URLSearchParams): ExplorerState {
  const match = SELECTED.exec(params.get("selected") ?? "");
  const selection: Selection =
    match?.[1] && match[2] ? { kind: match[1] === "a" ? "activity" : "transition", id: match[2] } : null;
  return {
    minActivity: threshold(params.get("min_activity")),
    minTransition: threshold(params.get("min_transition")),
    selection,
    mode: params.get("mode") === "list" ? "list" : "graph",
  };
}

/** Only non-default values appear, so the complete view has a clean URL. */
export function explorerSearch(state: ExplorerState): string {
  const params = new URLSearchParams();
  if (state.minActivity > 1) params.set("min_activity", String(state.minActivity));
  if (state.minTransition > 1) params.set("min_transition", String(state.minTransition));
  if (state.selection) {
    params.set("selected", `${state.selection.kind === "activity" ? "a" : "t"}.${state.selection.id}`);
  }
  if (state.mode === "list") params.set("mode", "list");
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
