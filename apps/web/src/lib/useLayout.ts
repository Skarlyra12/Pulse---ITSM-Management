"use client";

import { useEffect, useState } from "react";

import type { Direction, Layout, LayoutEdge, LayoutNode } from "./layout";
import { fitsMainThread, MAIN_THREAD_LAYOUT_BUDGET, type MainThreadBudget } from "./layout-budget";

/**
 * Why a view was not arranged on the main thread: no worker could start, or the worker
 * failed. The view was over the budget, which is included.
 */
export type MainThreadRefusal = MainThreadBudget & { cause: "unavailable" | "failed" };

type State = { key: string | null; layout: Layout | null; error: string | null; refused: MainThreadRefusal | null };
type Reply = { id: number; layout: Layout; ms: number } | { id: number; error: string };

/** A layout that has not answered by then is reported, and its worker replaced. */
export const LAYOUT_TIMEOUT_MS = 60_000;

// One worker for the page, so ELK starts once however often views change. `undefined`: not
// started yet; `null`: none can run here, so layouts run on the main thread.
let shared: Worker | null | undefined;
// Whether this page's worker failed, as opposed to never starting: the reader is told which.
let failed = false;
let nextId = 0;

function layoutWorker(): Worker | null {
  if (shared !== undefined) return shared;
  try {
    const worker = new Worker(new URL("./layout.worker.ts", import.meta.url), { type: "module" });
    // A worker that fails, now or later, is dropped: every layout after it runs here.
    worker.addEventListener("error", () => {
      worker.terminate();
      if (shared === worker) {
        shared = null;
        failed = true;
      }
    });
    shared = worker;
  } catch {
    shared = null;
  }
  return shared;
}

function retire(worker: Worker) {
  worker.terminate();
  if (shared === worker) shared = undefined; // the next layout starts a fresh one
}

/**
 * Layout in a Web Worker. Where no worker can start, or the worker fails, the same engine
 * runs here instead, loaded only then, and only for a view within the main-thread budget:
 * a larger one is refused (`refused` holds the budget and the cause) rather than freezing the page
 * (F-13). A layout that fails, cannot be read or takes longer than LAYOUT_TIMEOUT_MS says
 * so: the view never waits on a worker that will not answer. Each result is stored with
 * the input it answers, so a late reply never shows.
 */
export function useLayout(
  view: string,
  nodes: LayoutNode[],
  edges: LayoutEdge[],
  direction: Direction,
  budget: MainThreadBudget = MAIN_THREAD_LAYOUT_BUDGET,
) {
  const key = `${view}:${direction}`;
  const [state, setState] = useState<State>({ key: null, layout: null, error: null, refused: null });
  const { maxActivities, maxTransitions } = budget;

  useEffect(() => {
    const id = ++nextId;
    let settled = false;
    // Set once the request is posted; the main-thread path has none.
    let timer: ReturnType<typeof setTimeout> | undefined = undefined;
    const finish = (layout: Layout | null, error: string | null, refused: MainThreadRefusal | null = null) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      performance.mark(`pulse-layout-end-${id}`);
      setState({ key, layout, error, refused });
    };
    const onMainThread = (cause: MainThreadRefusal["cause"]) => {
      const limit = { maxActivities, maxTransitions };
      if (!fitsMainThread(limit, nodes.length, edges.length)) {
        finish(null, null, { ...limit, cause });
        return;
      }
      void import("./layout-engine")
        .then(({ computeLayout }) => computeLayout(nodes, edges, direction))
        .then(
          (layout) => finish(layout, null),
          (error: unknown) => finish(null, error instanceof Error ? error.message : String(error)),
        );
    };

    performance.mark(`pulse-layout-start-${id}`);
    const target = layoutWorker();
    if (!target) {
      onMainThread(failed ? "failed" : "unavailable");
      return () => {
        settled = true;
      };
    }
    const onMessage = (event: MessageEvent<Reply>) => {
      if (event.data.id !== id) return;
      if ("error" in event.data) finish(null, event.data.error);
      else finish(event.data.layout, null);
    };
    const onMessageError = () => finish(null, "its answer could not be read");
    const onError = (event: Event) => {
      event.preventDefault();
      clearTimeout(timer); // the main thread answers now, or refuses
      onMainThread("failed"); // the worker drops itself through its own listener
    };
    target.addEventListener("message", onMessage);
    target.addEventListener("messageerror", onMessageError);
    target.addEventListener("error", onError);
    timer = setTimeout(() => {
      retire(target);
      finish(null, `no answer after ${LAYOUT_TIMEOUT_MS / 1000} s`);
    }, LAYOUT_TIMEOUT_MS);
    target.postMessage({ id, nodes, edges, direction });
    return () => {
      settled = true;
      clearTimeout(timer);
      target.removeEventListener("message", onMessage);
      target.removeEventListener("messageerror", onMessageError);
      target.removeEventListener("error", onError);
    };
  }, [key, nodes, edges, direction, maxActivities, maxTransitions]);

  const current = state.key === key;
  return {
    layout: current ? state.layout : null,
    error: current ? state.error : null,
    refused: current ? state.refused : null,
  };
}
