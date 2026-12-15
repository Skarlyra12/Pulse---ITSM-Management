import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import complete from "@/test/four-incidents.view.json";

import type { Direction, Layout, LayoutEdge, LayoutNode } from "./layout";
import type { MainThreadBudget } from "./layout-budget";

const nodes: LayoutNode[] = complete.activities.map((a) => ({ id: a.id, label: a.activity, detail: "", starts: a.starts }));
const edges: LayoutEdge[] = complete.transitions.map((t) => ({
  id: t.id,
  source: t.source,
  target: t.target,
  occurrences: t.occurrences,
}));
const ROOMY: MainThreadBudget = { maxActivities: 60, maxTransitions: 200 };
// Smaller than the fixture's 4 activities: the main thread must refuse it.
const TIGHT: MainThreadBudget = { maxActivities: 3, maxTransitions: 200 };

const answer = (width: number): Layout => ({ nodes: [], routes: [], width, height: 10 });

type Behaviour = "error-reply" | "silent" | "crash" | "manual";

/** A stand-in for the layout worker: answers with an error, never answers, crashes, or waits to be told. */
class FakeWorker extends EventTarget {
  static behaviour: Behaviour = "silent";
  static failToStart = false;
  static instances: FakeWorker[] = [];
  terminated = false;
  received: number[] = [];

  constructor() {
    super();
    if (FakeWorker.failToStart) throw new Error("workers are blocked here");
    FakeWorker.instances.push(this);
  }

  postMessage(message: { id: number }) {
    this.received.push(message.id);
    const behaviour = FakeWorker.behaviour;
    queueMicrotask(() => {
      if (behaviour === "error-reply") {
        this.dispatchEvent(new MessageEvent("message", { data: { id: message.id, error: "ELK failed" } }));
      }
      if (behaviour === "crash") this.dispatchEvent(new Event("error", { cancelable: true }));
    });
  }

  reply(id: number, layout: Layout) {
    this.dispatchEvent(new MessageEvent("message", { data: { id, layout, ms: 1 } }));
  }

  terminate() {
    this.terminated = true;
  }
}

/** The engine as the main thread would load it, counted. */
const engine = vi.hoisted(() => ({ calls: 0 }));

async function fresh(options: { realEngine?: boolean } = {}) {
  vi.resetModules(); // the worker is shared per page: each test gets its own module
  vi.doUnmock("./layout-engine");
  if (!options.realEngine) {
    vi.doMock("./layout-engine", () => ({
      computeLayout: (n: LayoutNode[]) => {
        engine.calls += 1;
        return Promise.resolve(answer(n.length));
      },
    }));
  }
  return import("./useLayout");
}

type Input = { nodes: LayoutNode[]; edges: LayoutEdge[] };
type Props = { view: string; input: Input; direction: Direction };

function render(
  useLayout: Awaited<ReturnType<typeof fresh>>["useLayout"],
  budget: MainThreadBudget,
  view = "v",
  input: Input = { nodes, edges },
) {
  return renderHook(
    ({ view, input, direction }: Props) => useLayout(view, input.nodes, input.edges, direction, budget),
    { initialProps: { view, input, direction: "LR" } as Props },
  );
}

beforeEach(() => {
  FakeWorker.instances = [];
  FakeWorker.failToStart = false;
  FakeWorker.behaviour = "silent";
  engine.calls = 0;
  vi.stubGlobal("Worker", FakeWorker);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("useLayout with a worker", () => {
  it("reports a layout the worker could not make", async () => {
    FakeWorker.behaviour = "error-reply";
    const { useLayout } = await fresh();
    const { result } = render(useLayout, ROOMY);
    await waitFor(() => expect(result.current.error).toBe("ELK failed"));
    expect(result.current.layout).toBeNull();
    expect(engine.calls).toBe(0);
  });

  it("gives up on a worker that never answers, replaces it, and ignores its late answer", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const { useLayout, LAYOUT_TIMEOUT_MS } = await fresh();
    const { result } = render(useLayout, ROOMY);
    expect(result.current.error).toBeNull();

    await act(async () => {
      vi.advanceTimersByTime(LAYOUT_TIMEOUT_MS);
    });
    expect(result.current.error).toBe("no answer after 60 s");
    const first = FakeWorker.instances[0]!;
    expect(first.terminated).toBe(true);

    // The answer arrives after all: the page has already said what happened.
    await act(async () => first.reply(first.received[0]!, answer(1)));
    expect(result.current.layout).toBeNull();
    expect(result.current.error).toBe("no answer after 60 s");
    expect(engine.calls).toBe(0); // a timeout is not retried on the main thread
  });

  it("shows only the answer to the current view, whatever order answers come in", async () => {
    FakeWorker.behaviour = "manual";
    const { useLayout } = await fresh();
    const { result, rerender } = render(useLayout, ROOMY, "first");
    const worker = FakeWorker.instances[0]!;
    rerender({ view: "second", input: { nodes: nodes.slice(0, 2), edges: [] }, direction: "LR" });
    expect(worker.received).toHaveLength(2);
    const [stale, current] = worker.received as [number, number];

    await act(async () => worker.reply(current, answer(2)));
    await act(async () => worker.reply(stale, answer(4)));
    expect(result.current.layout?.width).toBe(2);
  });

  it("starts a fresh worker for the layout after a timeout", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const { useLayout, LAYOUT_TIMEOUT_MS } = await fresh();
    const { rerender } = render(useLayout, ROOMY, "first");
    await act(async () => {
      vi.advanceTimersByTime(LAYOUT_TIMEOUT_MS);
    });
    rerender({ view: "second", input: { nodes, edges }, direction: "LR" });
    expect(FakeWorker.instances).toHaveLength(2);
    expect(FakeWorker.instances[1]!.received).toHaveLength(1);
  });
});

describe("useLayout without a working worker (F-13)", () => {
  it("lays out a small view on the main thread when the worker cannot start", async () => {
    FakeWorker.failToStart = true;
    const { useLayout } = await fresh({ realEngine: true });
    const { result } = render(useLayout, ROOMY);
    // The real engine loads ELK: allow for a busy machine running the whole suite.
    await waitFor(() => expect(result.current.layout).not.toBeNull(), { timeout: 10_000 });
    expect(result.current.layout!.nodes).toHaveLength(nodes.length);
    expect(result.current.refused).toBeNull();
  });

  it("lays out a small view on the main thread where there are no workers at all", async () => {
    vi.stubGlobal("Worker", undefined);
    const { useLayout } = await fresh();
    const { result } = render(useLayout, ROOMY);
    await waitFor(() => expect(result.current.layout?.width).toBe(nodes.length));
    expect(engine.calls).toBe(1);
  });

  it("refuses a view over the budget when the worker cannot start, without loading the engine", async () => {
    FakeWorker.failToStart = true;
    const { useLayout } = await fresh();
    const { result } = render(useLayout, TIGHT);
    await waitFor(() => expect(result.current.refused).toEqual({ ...TIGHT, cause: "unavailable" }));
    expect(result.current.layout).toBeNull();
    expect(result.current.error).toBeNull();
    expect(engine.calls).toBe(0);
  });

  it("refuses a view with more transitions than the budget", async () => {
    vi.stubGlobal("Worker", undefined);
    const { useLayout } = await fresh();
    const budget = { maxActivities: 60, maxTransitions: edges.length - 1 };
    const { result } = render(useLayout, budget);
    await waitFor(() => expect(result.current.refused).toEqual({ ...budget, cause: "unavailable" }));
    expect(engine.calls).toBe(0);
  });

  it("lays out on the main thread when the worker crashes, within the budget", async () => {
    FakeWorker.behaviour = "crash";
    const { useLayout } = await fresh({ realEngine: true });
    const { result } = render(useLayout, ROOMY);
    // The real engine loads ELK: allow for a busy machine running the whole suite.
    await waitFor(() => expect(result.current.layout).not.toBeNull(), { timeout: 10_000 });
    expect(result.current.layout!.nodes).toHaveLength(nodes.length);
    expect(FakeWorker.instances[0]!.terminated).toBe(true);
  });

  it("refuses a view over the budget when the worker crashes, and never times out after", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    FakeWorker.behaviour = "crash";
    const { useLayout, LAYOUT_TIMEOUT_MS } = await fresh();
    const { result } = render(useLayout, TIGHT);
    await act(async () => {
      await Promise.resolve();
    });
    expect(result.current.refused).toEqual({ ...TIGHT, cause: "failed" });
    await act(async () => {
      vi.advanceTimersByTime(LAYOUT_TIMEOUT_MS);
    });
    expect(result.current.error).toBeNull();
    expect(result.current.refused).toEqual({ ...TIGHT, cause: "failed" });
    expect(engine.calls).toBe(0);
  });

  it("keeps later views off a crashed worker, and within the budget", async () => {
    FakeWorker.behaviour = "crash";
    const { useLayout } = await fresh();
    const { result, rerender } = render(useLayout, TIGHT, "first", { nodes: nodes.slice(0, 2), edges: [] });
    await waitFor(() => expect(result.current.layout?.width).toBe(2));
    rerender({ view: "second", input: { nodes, edges }, direction: "LR" });
    // The worker is gone: the page has none for the rest of the visit, and says why.
    await waitFor(() => expect(result.current.refused).toEqual({ ...TIGHT, cause: "failed" }));
    expect(FakeWorker.instances).toHaveLength(1); // no new worker is started after a crash
    expect(engine.calls).toBe(1);
  });

  it("turns the fallback off with a budget of zero", async () => {
    FakeWorker.failToStart = true;
    const { useLayout } = await fresh();
    const off = { maxActivities: 0, maxTransitions: 0 };
    const { result } = render(useLayout, off, "v", { nodes: nodes.slice(0, 1), edges: [] });
    await waitFor(() => expect(result.current.refused).toEqual({ ...off, cause: "unavailable" }));
    expect(engine.calls).toBe(0);
  });
});
