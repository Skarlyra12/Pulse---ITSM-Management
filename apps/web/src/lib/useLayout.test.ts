import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import complete from "@/test/four-incidents.view.json";

import type { LayoutEdge, LayoutNode } from "./layout";

const nodes: LayoutNode[] = complete.activities.map((a) => ({ id: a.id, label: a.activity, detail: "", starts: a.starts }));
const edges: LayoutEdge[] = complete.transitions.map((t) => ({
  id: t.id,
  source: t.source,
  target: t.target,
  occurrences: t.occurrences,
}));

/** A stand-in for the layout worker: answers with an error, never answers, or crashes. */
class FakeWorker extends EventTarget {
  static behaviour: "error-reply" | "silent" | "crash" = "silent";
  static instances: FakeWorker[] = [];
  terminated = false;

  constructor() {
    super();
    FakeWorker.instances.push(this);
  }

  postMessage(message: { id: number }) {
    const behaviour = FakeWorker.behaviour;
    queueMicrotask(() => {
      if (behaviour === "error-reply") {
        this.dispatchEvent(new MessageEvent("message", { data: { id: message.id, error: "ELK failed" } }));
      }
      if (behaviour === "crash") this.dispatchEvent(new Event("error", { cancelable: true }));
    });
  }

  terminate() {
    this.terminated = true;
  }
}

async function freshHook() {
  vi.resetModules(); // the worker is shared per page: each test gets its own module
  return (await import("./useLayout")).useLayout;
}

beforeEach(() => {
  FakeWorker.instances = [];
  vi.stubGlobal("Worker", FakeWorker);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("useLayout with a worker", () => {
  it("reports a layout the worker could not make", async () => {
    FakeWorker.behaviour = "error-reply";
    const useLayout = await freshHook();
    const { result } = renderHook(() => useLayout("v", nodes, edges, "LR"));
    await waitFor(() => expect(result.current.error).toBe("ELK failed"));
    expect(result.current.layout).toBeNull();
  });

  it("gives up on a worker that never answers, and replaces it", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    FakeWorker.behaviour = "silent";
    const { useLayout, LAYOUT_TIMEOUT_MS } = await (async () => {
      vi.resetModules();
      return import("./useLayout");
    })();
    const { result } = renderHook(() => useLayout("v", nodes, edges, "LR"));
    expect(result.current.error).toBeNull();

    await act(async () => {
      vi.advanceTimersByTime(LAYOUT_TIMEOUT_MS);
    });

    expect(result.current.error).toBe("no answer after 60 s");
    expect(FakeWorker.instances[0]!.terminated).toBe(true);
  });

  it("lays out on the main thread when the worker crashes", async () => {
    FakeWorker.behaviour = "crash";
    const useLayout = await freshHook();
    const { result } = renderHook(() => useLayout("v", nodes, edges, "LR"));
    await waitFor(() => expect(result.current.layout).not.toBeNull());
    expect(result.current.layout!.nodes).toHaveLength(nodes.length);
    expect(FakeWorker.instances[0]!.terminated).toBe(true);
  });
});
