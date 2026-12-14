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
  parseExplorerParams,
  type Selection,
  type ViewResult,
} from "@/lib/explorer";
import { counted } from "@/lib/format";
import type { Direction } from "@/lib/layout";
import { useLayout } from "@/lib/useLayout";

import ui from "../../app/ui.module.css";
import { ActivitySearch } from "./ActivitySearch";
import { ElementList } from "./ElementList";
import styles from "./explorer.module.css";
import { FilterBar } from "./FilterBar";
import { GraphCanvas } from "./GraphCanvas";
import { Inspector } from "./Inspector";
import { TooLarge } from "./TooLarge";
import { ViewStatus } from "./ViewStatus";

/** The process explorer: a filtered view of a stored model, drawn or listed (ADR-0026). */
export function Explorer({ modelId }: { modelId: string }) {
  const pathname = usePathname();
  const params = useSearchParams();
  const state = parseExplorerParams(new URLSearchParams(params.toString()));
  const key = `${state.minActivity}:${state.minTransition}`;
  const [result, setResult] = useState<{ key: string; value: ViewResult } | null>(null);
  const [attempt, setAttempt] = useState(0);

  // The native history API, which Next.js syncs with useSearchParams: the URL changes at
  // once, with no server round trip, so quick successive choices cannot overtake each other.
  const update = (patch: Partial<ExplorerState>) =>
    window.history.replaceState(null, "", `${pathname}${explorerSearch({ ...state, ...patch })}`);

  useEffect(() => {
    const controller = new AbortController();
    performance.mark("pulse-view-fetch-start");
    fetchGraphView(modelId, state.minActivity, state.minTransition, controller.signal)
      .then((value) => {
        performance.mark("pulse-view-fetch-end");
        performance.measure("pulse-view-fetch", "pulse-view-fetch-start", "pulse-view-fetch-end");
        setResult({ key, value });
      })
      .catch(() => undefined); // aborted: a newer request answers
    return () => controller.abort();
  }, [modelId, key, state.minActivity, state.minTransition, attempt]);
  const retry = () => {
    setResult(null);
    setAttempt((n) => n + 1);
  };

  const current = result?.key === key ? result.value : null;
  const view = current?.kind === "view" ? current.view : null;
  const select = (selection: Selection) => update({ selection });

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
        {view ? <ActivitySearch view={view} onSelect={select} /> : null}
      </div>

      {current === null ? (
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
              <ElementList view={view} selection={state.selection} onSelect={select} />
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
                  onSelect={select}
                  onShowList={() => update({ mode: "list" })}
                />
              </div>
            )}
            <div id="explorer-selection" tabIndex={-1} className={styles.selection}>
              <Inspector view={view} modelId={modelId} selection={state.selection} onSelect={select} />
            </div>
            {/* One short sentence per selection, not the whole panel read again. */}
            <p className={ui.visuallyHidden} aria-live="polite">
              {announce(view, state.selection)}
            </p>
          </div>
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
  onSelect,
  onShowList,
}: {
  view: GraphView;
  selection: Selection;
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
  const { layout, error } = useLayout(view.view_id, input.nodes, input.edges, direction);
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
    <GraphCanvas view={view} layout={layout} direction={direction} selection={selection} onSelect={onSelect} />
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
