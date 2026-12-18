"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";

import {
  activityDetail,
  activityLabel,
  type ExplorerState,
  type GraphView,
  explorerSearch,
  fetchGraphView,
  type IgnoredParam,
  parseExplorerParams,
  readableThresholds,
  type Selection,
  type Timing,
  type ViewResult,
} from "@/lib/explorer";
import { counted } from "@/lib/format";
import type { Direction } from "@/lib/layout";
import { MAIN_THREAD_LAYOUT_BUDGET, type MainThreadBudget } from "@/lib/layout-budget";
import { type MainThreadRefusal, useLayout } from "@/lib/useLayout";

import ui from "../../app/ui.module.css";
import { ActivitySearch } from "./ActivitySearch";
import { ElementList } from "./ElementList";
import styles from "./explorer.module.css";
import { FilterBar } from "./FilterBar";
import { GraphCanvas } from "./GraphCanvas";
import { Inspector } from "./Inspector";
import { TimeControls, TimeLegend, useTiming, WaitingRanking } from "./TimeMeasure";
import { TooLarge } from "./TooLarge";
import { ViewStatus } from "./ViewStatus";

/** The process explorer: a filtered view of a stored model, drawn or listed (ADR-0026). */
export function Explorer({ modelId, mainThreadBudget }: { modelId: string; mainThreadBudget?: MainThreadBudget }) {
  const pathname = usePathname();
  const params = useSearchParams();
  const { state, ignored } = parseExplorerParams(new URLSearchParams(params.toString()));
  // Null while a threshold from the URL is not a count: nothing is requested then (F-14).
  const thresholds = readableThresholds(state);
  const minActivity = thresholds?.minActivity ?? null;
  const minTransition = thresholds?.minTransition ?? null;
  const key = `${minActivity}:${minTransition}`;
  const [result, setResult] = useState<{ key: string; value: ViewResult } | null>(null);
  const [attempt, setAttempt] = useState(0);

  // The native history API, which Next.js syncs with useSearchParams: the URL changes at
  // once, with no server round trip. Each change starts from the URL as it is now, not as
  // it was at the last render, so a choice made before Next.js has caught up with the
  // previous one cannot undo it.
  const update = (patch: Partial<ExplorerState>) => {
    const { state: now } = parseExplorerParams(new URLSearchParams(window.location.search));
    window.history.replaceState(null, "", `${pathname}${explorerSearch({ ...now, ...patch })}`);
  };

  useEffect(() => {
    if (minActivity === null || minTransition === null) return;
    const controller = new AbortController();
    performance.mark("pulse-view-fetch-start");
    fetchGraphView(modelId, minActivity, minTransition, controller.signal)
      .then((value) => {
        performance.mark("pulse-view-fetch-end");
        performance.measure("pulse-view-fetch", "pulse-view-fetch-start", "pulse-view-fetch-end");
        setResult({ key, value });
      })
      .catch(() => undefined); // aborted: a newer request answers
    return () => controller.abort();
  }, [modelId, key, minActivity, minTransition, attempt]);
  const retry = () => {
    setResult(null);
    setAttempt((n) => n + 1);
  };

  const current = result?.key === key ? result.value : null;
  const view = current?.kind === "view" ? current.view : null;
  const select = (selection: Selection) => update({ selection });
  const time = useTiming(modelId, state.measure === "time", state.analytics, thresholds, view);
  const timing = state.measure === "time" ? time.timing : null;

  return (
    <div className={styles.workspace}>
      <div className={styles.toolbar}>
        <FilterBar
          value={{ minActivity: state.minActivity, minTransition: state.minTransition }}
          onApply={({ minActivity, minTransition }) => update({ minActivity, minTransition })}
        />
        <div className={styles.modes} role="group" aria-label="Show as">
          <button type="button" aria-pressed={state.mode === "graph"} onClick={() => update({ mode: "graph" })}>
            Graph
          </button>
          <button type="button" aria-pressed={state.mode === "list"} onClick={() => update({ mode: "list" })}>
            List
          </button>
        </div>
        <div className={styles.modes} role="group" aria-label="Measure">
          <button
            type="button"
            aria-pressed={state.measure === "frequency"}
            onClick={() => update({ measure: "frequency" })}
          >
            Frequency
          </button>
          <button type="button" aria-pressed={state.measure === "time"} onClick={() => update({ measure: "time" })}>
            Time
          </button>
        </div>
        {view ? <ActivitySearch view={view} onSelect={select} /> : null}
      </div>

      {state.measure === "time" ? (
        <TimeControls
          modelId={modelId}
          results={time.results}
          resultId={time.resultId}
          problem={time.problem}
          loading={time.loading}
          onChoose={(analytics) => update({ analytics })}
        />
      ) : null}
      {timing ? <TimeLegend /> : null}

      {ignored.length > 0 ? (
        <p className={ui.meta} role="status">
          {ignoredMessage(ignored)}
        </p>
      ) : null}

      {thresholds === null ? (
        <p className={ui.meta}>No view is loaded until the thresholds are corrected</p>
      ) : current === null ? (
        <p className={ui.meta} aria-live="polite">
          Loading the view
        </p>
      ) : current.kind === "error" ? (
        <div className={ui.notice} role="alert">
          <p>{current.message}</p>
          <p>
            <button type="button" className={ui.button} onClick={retry}>
              Try again
            </button>
          </p>
        </div>
      ) : current.kind === "too_large" ? (
        <TooLarge
          refusal={current.refusal}
          modelId={modelId}
          onApply={(minActivity, minTransition) => update({ minActivity, minTransition })}
        />
      ) : null}

      {view ? (
        <>
          <ViewStatus view={view} />
          <div className={styles.main}>
            {state.mode === "list" ? (
              <ElementList view={view} selection={state.selection} onSelect={select} timing={timing} />
            ) : view.activities.length === 0 ? (
              <div className={styles.canvas}>
                <p className={styles.canvasNote}>No activity reaches these thresholds</p>
              </div>
            ) : (
              <div className={styles.drawing}>
                {/* A drawn view can hold hundreds of activities: one key press passes them. */}
                <a className={styles.skip} href="#explorer-selection">
                  Skip the graph to the selection
                </a>
                <DrawnGraph
                  view={view}
                  selection={state.selection}
                  mainThreadBudget={mainThreadBudget ?? MAIN_THREAD_LAYOUT_BUDGET}
                  timing={timing}
                  onSelect={select}
                  onShowList={() => update({ mode: "list" })}
                />
              </div>
            )}
            <div id="explorer-selection" tabIndex={-1} className={styles.selection}>
              <Inspector view={view} modelId={modelId} selection={state.selection} onSelect={select} timing={timing} />
            </div>
            {/* One short sentence per selection, not the whole panel read again. */}
            <p className={ui.visuallyHidden} aria-live="polite">
              {announce(view, state.selection)}
            </p>
          </div>
          {timing ? <WaitingRanking resultId={timing.resultId} view={view} onSelect={select} /> : null}
          <p className={ui.meta}>
            A transition means one activity was recorded directly after another in the same case:
            an observed succession, not a cause, a choice or parallel work. Positions in the graph
            are a visual arrangement only.
          </p>
        </>
      ) : null}
    </div>
  );
}

/** Why the graph is not drawn when no worker can arrange it, and what the reader can do. */
function refusalMessage(refused: MainThreadRefusal, view: GraphView): string {
  const what =
    refused.cause === "unavailable"
      ? "This browser could not start the background worker that arranges graphs."
      : "The background worker that arranges graphs stopped working.";
  const size = `${counted(view.activities.length, "activity", "activities")} and ${counted(view.transitions.length, "transition")}`;
  if (refused.maxActivities === 0 || refused.maxTransitions === 0) {
    return `${what} Arranging graphs on the page itself is turned off here, so the page never freezes. The list shows the same view of ${size}.`;
  }
  return (
    `${what} Without it, the page arranges at most ${counted(refused.maxActivities, "activity", "activities")} and ` +
    `${counted(refused.maxTransitions, "transition")} itself, so that it never freezes; this view has ${size}. ` +
    "The list shows the same view, or raise the thresholds."
  );
}

/** What a link carried that the explorer could not use, and what it did instead. */
function ignoredMessage(ignored: IgnoredParam[]): string {
  const quote = (text: string) => `“${text.length > 48 ? `${text.slice(0, 48)}…` : text}”`;
  return ignored
    .map((param) =>
      param.name === "selected"
        ? `This link's selection ${quote(param.value)} is not an activity or transition reference, so nothing is selected.`
        : param.name === "mode"
          ? `This link's display mode ${quote(param.value)} is not graph or list, so the graph is shown.`
          : param.name === "measure"
            ? `This link's measure ${quote(param.value)} is not frequency or time, so frequencies are shown.`
            : `This link's analytics result ${quote(param.value)} is not a result reference, so the newest result is used.`,
    )
    .join(" ");
}

/** What a screen reader hears when the selection changes. */
function announce(view: GraphView, selection: Selection): string {
  if (!selection) return "";
  const activity = selection.kind === "activity" ? view.activities.find((a) => a.id === selection.id) : null;
  if (activity) {
    return `Selected ${activityLabel(activity)}: ${counted(activity.occurrences, "event")} in ${counted(activity.cases, "case")}`;
  }
  const transition = selection.kind === "transition" ? view.transitions.find((t) => t.id === selection.id) : null;
  if (transition) {
    const name = (id: string) => {
      const found = view.activities.find((a) => a.id === id);
      return found ? activityLabel(found) : "a hidden activity";
    };
    return `Selected ${name(transition.source)} to ${name(transition.target)}: observed ${counted(transition.occurrences, "time")} in ${counted(transition.cases, "case")}`;
  }
  return "The selection is hidden by the filter";
}

function DrawnGraph({
  view,
  selection,
  mainThreadBudget,
  timing,
  onSelect,
  onShowList,
}: {
  view: GraphView;
  selection: Selection;
  mainThreadBudget: MainThreadBudget;
  timing: Timing | null;
  onSelect: (selection: Selection) => void;
  onShowList: () => void;
}) {
  const input = useMemo(
    () => ({
      nodes: view.activities.map((a) => ({
        id: a.id,
        label: activityLabel(a),
        detail: activityDetail(a),
        starts: a.starts,
      })),
      edges: view.transitions.map((t) => ({ id: t.id, source: t.source, target: t.target, occurrences: t.occurrences })),
    }),
    [view],
  );
  const direction = useDirection();
  const { layout, error, refused } = useLayout(view.view_id, input.nodes, input.edges, direction, mainThreadBudget);
  if (refused) {
    // No working worker, and too large to arrange here without freezing the page (F-13).
    return (
      <div className={styles.canvas} role="status">
        <div className={styles.canvasNote}>
          <p>{refusalMessage(refused, view)}</p>
          <button type="button" className={ui.button} onClick={onShowList}>
            Show the list
          </button>
        </div>
      </div>
    );
  }
  if (error) {
    return (
      <div className={styles.canvas} role="alert">
        <div className={styles.canvasNote}>
          <p>The graph could not be arranged ({error}). The list shows the same view.</p>
          <button type="button" className={ui.button} onClick={onShowList}>
            Show the list
          </button>
        </div>
      </div>
    );
  }
  if (!layout) {
    return (
      <div className={styles.canvas} aria-busy="true">
        <p className={styles.canvasNote}>
          Arranging {counted(view.activities.length, "activity", "activities")} and{" "}
          {counted(view.transitions.length, "transition")}
        </p>
      </div>
    );
  }
  return (
    <GraphCanvas
      view={view}
      layout={layout}
      direction={direction}
      selection={selection}
      onSelect={onSelect}
      timing={timing}
    />
  );
}

const NARROW = "(max-width: 600px)";

/** Ranks run top to bottom on a phone, where a left-to-right graph would not fit. */
function useDirection(): Direction {
  const narrow = useSyncExternalStore(
    (onChange) => {
      const query = window.matchMedia(NARROW);
      query.addEventListener("change", onChange);
      return () => query.removeEventListener("change", onChange);
    },
    () => window.matchMedia(NARROW).matches,
    () => false,
  );
  return narrow ? "TB" : "LR";
}
