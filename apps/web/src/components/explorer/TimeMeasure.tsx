"use client";

import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

import type { AnalyticsResultSummary, Bottlenecks, Overlay } from "@/lib/api";
import { ApiProblem, callApi } from "@/lib/client";
import { activityLabel, type GraphView, overlayPath, type Selection, type Timing, timingOf } from "@/lib/explorer";
import { counted, duration, instant } from "@/lib/format";

import ui from "../../app/ui.module.css";
import styles from "./explorer.module.css";

type Loaded<T> = { key: string; value: T } | { key: string; error: string } | null;

function useLoaded<T>(path: string | null): { value: T | null; error: string | null; loading: boolean } {
  const [loaded, setLoaded] = useState<Loaded<T>>(null);
  useEffect(() => {
    if (path === null) return;
    let cancelled = false;
    callApi<T>(path)
      .then((value) => !cancelled && setLoaded({ key: path, value }))
      .catch((problem: unknown) => {
        if (!cancelled) {
          setLoaded({ key: path, error: problem instanceof ApiProblem ? problem.message : "Could not be loaded" });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [path]);
  const current = path !== null && loaded?.key === path ? loaded : null;
  return {
    value: current && "value" in current ? current.value : null,
    error: current && "error" in current ? current.error : null,
    loading: path !== null && current === null,
  };
}

/**
 * The time measure: which analytics result, the times of the current view's elements, and
 * what they mean. Times come from a stored result, scoped to this view (ADR-0032).
 */
export function useTiming(
  modelId: string,
  enabled: boolean,
  chosen: string | null,
  thresholds: { minActivity: number; minTransition: number } | null,
  view: GraphView | null,
) {
  const results = useLoaded<AnalyticsResultSummary[]>(enabled ? `/api/v1/models/${modelId}/analytics` : null);
  const resultId = chosen ?? results.value?.[0]?.id ?? null;
  const overlay = useLoaded<Overlay>(
    enabled && resultId && thresholds ? overlayPath(resultId, thresholds.minActivity, thresholds.minTransition) : null,
  );
  const foreign = overlay.value !== null && overlay.value.model_id !== modelId;
  const problem = foreign ? "This analytics result belongs to another model" : (results.error ?? overlay.error);
  const viewId = view?.view_id ?? null;
  // One Timing per overlay and view: the drawing is rebuilt only when the times change.
  const timing = useMemo<Timing | null>(
    () => (overlay.value && !foreign && overlay.value.view_id === viewId ? timingOf(overlay.value) : null),
    [overlay.value, foreign, viewId],
  );
  const ready = timing ? `${timing.resultId}:${timing.viewId}` : null;
  useEffect(() => {
    // Read by the rendering benchmark: when the times of a view are on screen.
    if (ready) performance.mark("pulse-timing-ready", { detail: { ready } });
  }, [ready]);
  return {
    results: results.value,
    resultId,
    timing,
    problem,
    loading: results.loading || overlay.loading,
  };
}

export function TimeControls({
  modelId,
  results,
  resultId,
  problem,
  loading,
  onChoose,
}: {
  modelId: string;
  results: AnalyticsResultSummary[] | null;
  resultId: string | null;
  problem: string | null;
  loading: boolean;
  onChoose: (resultId: string) => void;
}) {
  const selectId = useId();
  if (results && results.length === 0) {
    return (
      <div className={ui.notice} role="status">
        <p>No performance analytics for this model yet: times need a computed result</p>
        <p>
          <Link href={`/models/${modelId}/analytics`}>Compute performance analytics</Link>
        </p>
      </div>
    );
  }
  return (
    <div className={styles.measure}>
      {results ? (
        <div className={ui.field}>
          <label className={ui.label} htmlFor={selectId}>
            Times from
          </label>
          <select
            id={selectId}
            className={ui.select}
            value={resultId ?? ""}
            onChange={(event) => onChoose(event.target.value)}
          >
            {results.map((result) => (
              <option key={result.id} value={result.id}>
                Analytics of {instant(result.created_at)}
              </option>
            ))}
            {resultId && !results.some((r) => r.id === resultId) ? (
              <option value={resultId}>The result in the link</option>
            ) : null}
          </select>
        </div>
      ) : null}
      {resultId ? <Link href={`/analytics/${resultId}`}>The result in full</Link> : null}
      {loading ? (
        <p className={ui.meta} role="status">
          Loading the times
        </p>
      ) : null}
      {problem ? (
        <div className={ui.notice} role="alert">
          <p>{problem}</p>
        </div>
      ) : null}
    </div>
  );
}

export function TimeLegend() {
  return (
    <p className={styles.legend}>
      Under each transition: the median time from its first event to the next event of the same case. Heavier
      lines mark longer medians, and the label always gives the value. This is elapsed time between observations:
      not the time an activity took, and not a cause.
    </p>
  );
}

/** The transitions where cases waited longest, by median, with five pairs or more. */
export function WaitingRanking({
  resultId,
  view,
  onSelect,
}: {
  resultId: string;
  view: GraphView;
  onSelect: (selection: Selection) => void;
}) {
  const ranking = useLoaded<Bottlenecks>(`/api/v1/analytics/${resultId}/bottlenecks?limit=5`);
  const shown = new Set(view.transitions.map((t) => t.id));
  if (!ranking.value) return null;
  return (
    <section className={styles.ranking} aria-labelledby="waiting-ranking">
      <h2 id="waiting-ranking">Longest median time between events</h2>
      <p className={styles.legend}>
        Transitions with {ranking.value.min_samples} pairs or more, by the median time between their events
      </p>
      <ol>
        {ranking.value.items.map((item) => (
          <li key={item.transition.edge_id}>
            <button type="button" onClick={() => onSelect({ kind: "transition", id: item.transition.edge_id })}>
              {activityLabel(item.transition.source)} → {activityLabel(item.transition.target)}
            </button>
            : {duration(item.transition.elapsed.median_us)} over {counted(item.transition.elapsed.count, "pair")}
            {item.tied ? " (tied)" : ""}
            {shown.has(item.transition.edge_id) ? "" : " · hidden by the filter"}
          </li>
        ))}
      </ol>
      <p className={styles.legend}>
        {ranking.value.interpretation}{" "}
        <Link href={`/analytics/${resultId}`}>Change the ranking</Link>
      </p>
    </section>
  );
}
