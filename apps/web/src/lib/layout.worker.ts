/** Runs the layout off the main thread, so a large view never freezes the page. */
import { computeLayout } from "./layout-engine";
import type { Direction, LayoutEdge, LayoutNode } from "./layout";

type Request = { id: number; nodes: LayoutNode[]; edges: LayoutEdge[]; direction: Direction };

// The page shows one view at a time: a request superseded while it waited is skipped, so a
// burst of filter changes lays out only the last view, not every one before it.
let latest = 0;

self.onmessage = (event: MessageEvent<Request>) => {
  latest = Math.max(latest, event.data.id);
  // Let requests already queued behind this one arrive first.
  setTimeout(() => void run(event.data), 0);
};

async function run({ id, nodes, edges, direction }: Request) {
  if (id < latest) return;
  const started = performance.now();
  try {
    const layout = await computeLayout(nodes, edges, direction);
    self.postMessage({ id, layout, ms: performance.now() - started });
  } catch (error) {
    // A failed layout is an answer too: the page says so instead of waiting.
    self.postMessage({ id, error: error instanceof Error ? error.message : String(error) });
  }
}
