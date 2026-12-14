/** Runs the layout off the main thread, so a large view never freezes the page. */
import { computeLayout } from "./layout-engine";
import type { Direction, LayoutEdge, LayoutNode } from "./layout";

type Request = { id: number; nodes: LayoutNode[]; edges: LayoutEdge[]; direction: Direction };

self.onmessage = async (event: MessageEvent<Request>) => {
  const { id, nodes, edges, direction } = event.data;
  const started = performance.now();
  try {
    const layout = await computeLayout(nodes, edges, direction);
    self.postMessage({ id, layout, ms: performance.now() - started });
  } catch (error) {
    // A failed layout is an answer too: the page says so instead of waiting.
    self.postMessage({ id, error: error instanceof Error ? error.message : String(error) });
  }
};
