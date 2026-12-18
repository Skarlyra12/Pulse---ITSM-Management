import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Direction, Layout, LayoutEdge, LayoutNode } from "./layout";

// The worker's side of the contract in ADR-0024: it answers every request it lays out with
// the request's id, answers a failed layout with an error, and skips superseded requests.

const nodes: LayoutNode[] = [
  { id: "a", label: "A", detail: "", starts: 1 },
  { id: "b", label: "B", detail: "", starts: 0 },
];
const edges: LayoutEdge[] = [{ id: "a>b", source: "a", target: "b", occurrences: 1 }];
const direction: Direction = "LR";

const answer = (width: number): Layout => ({ nodes: [], routes: [], width, height: 10 });

const engine = vi.hoisted(() => ({ computeLayout: vi.fn() }));

type Handler = (event: MessageEvent) => void;

let post: ReturnType<typeof vi.fn>;

/** Loads a fresh worker module (its "latest seen id" is module state) with ELK replaced. */
async function load() {
  vi.resetModules();
  vi.doMock("./layout-engine", () => ({ computeLayout: engine.computeLayout }));
  await import("./layout.worker");
}

/** The page posts a request to the worker. */
function send(id: number) {
  const handler = self.onmessage as unknown as Handler;
  handler(new MessageEvent("message", { data: { id, nodes, edges, direction } }));
}

/** Runs the queued work (the worker's setTimeout) and the promises that follow it. */
async function drain() {
  await vi.runAllTimersAsync();
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  engine.computeLayout.mockReset();
  engine.computeLayout.mockImplementation(async (n: LayoutNode[]) => answer(n.length));
  post = vi.fn();
  vi.spyOn(self, "postMessage").mockImplementation(post as unknown as typeof self.postMessage);
});

afterEach(() => {
  vi.useRealTimers();
  vi.doUnmock("./layout-engine");
});

describe("layout worker", () => {
  it("answers with the request's id, the engine's layout and a duration", async () => {
    const layout = answer(7);
    engine.computeLayout.mockResolvedValue(layout);
    await load();

    send(4);
    await drain();

    expect(engine.computeLayout).toHaveBeenCalledWith(nodes, edges, direction);
    expect(post).toHaveBeenCalledTimes(1);
    const reply = post.mock.calls[0]![0] as { id: number; layout: Layout; ms: unknown };
    expect(reply.id).toBe(4);
    expect(reply.layout).toBe(layout);
    expect(typeof reply.ms).toBe("number");
    expect(reply.ms).toBeGreaterThanOrEqual(0);
  });

  it("answers a layout that fails with an Error by its message", async () => {
    engine.computeLayout.mockRejectedValue(new Error("ELK failed"));
    await load();

    send(2);
    await drain();

    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith({ id: 2, error: "ELK failed" });
  });

  it("answers a failure that is not an Error by its string form", async () => {
    engine.computeLayout.mockRejectedValue("plain failure");
    await load();

    send(3);
    await drain();

    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith({ id: 3, error: "plain failure" });
  });

  it("answers an engine that throws synchronously instead of waiting", async () => {
    engine.computeLayout.mockImplementation(() => {
      throw new TypeError("bad input");
    });
    await load();

    send(6);
    await drain();

    expect(post).toHaveBeenCalledWith({ id: 6, error: "bad input" });
  });

  it("defers the layout to a macrotask: not by microtask, and by no more than a zero delay", async () => {
    await load();

    send(1);
    // Microtasks (queueMicrotask, an awaited resolved promise) would have run by now.
    for (let i = 0; i < 5; i++) await Promise.resolve();
    expect(engine.computeLayout).not.toHaveBeenCalled();

    // A zero-delay timer is due; a longer delay (e.g. 50 ms) is not.
    vi.advanceTimersByTime(0);
    expect(engine.computeLayout).toHaveBeenCalledTimes(1);
  });

  it("lays out only the newest of the requests that arrive before the queued work runs", async () => {
    await load();

    send(1);
    send(2);
    send(3);
    expect(engine.computeLayout).not.toHaveBeenCalled(); // nothing runs until the queue does
    await drain();

    expect(engine.computeLayout).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0]![0]).toMatchObject({ id: 3 });
  });

  it("neither lays out nor answers a request older than the newest seen, arriving later", async () => {
    await load();

    send(5);
    await drain();
    expect(engine.computeLayout).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledTimes(1);

    send(3);
    await drain();

    expect(engine.computeLayout).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledTimes(1);
    expect(post.mock.calls[0]![0]).toMatchObject({ id: 5 });
  });
});
