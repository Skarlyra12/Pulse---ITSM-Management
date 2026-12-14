/**
 * The layout engine (ADR-0024): ELK's layered algorithm, run in a Web Worker
 * (layout.worker.ts) and, only where no worker can start, on the main thread through a
 * dynamic import. It is kept out of the page's own bundle.
 *
 * Layered and directed: left to right, or top to bottom on narrow screens. Several start
 * and end activities, rework, disconnected parts and long names are ELK's ordinary input;
 * self-loops are left out and drawn as loops over their node. The same view gives the same
 * arrangement: the API's canonical order, a fixed random seed and a pinned ELK version.
 */
import ELK, { type ElkNode } from "elkjs/lib/elk.bundled.js";

import {
  type Direction,
  type Layout,
  type LayoutEdge,
  type LayoutNode,
  NODE_HEIGHT,
  nodeWidth,
  type Point,
  processOrder,
  round,
  separate,
} from "./layout";

const elk = new ELK();

const OPTIONS: Record<string, string> = {
  "elk.algorithm": "layered",
  "elk.edgeRouting": "POLYLINE",
  "elk.randomSeed": "1",
  // Cycles are broken by the process order (processOrder): the edge that returns to an
  // earlier activity, rework, is the one drawn backwards, as a reader expects. It also
  // keeps the layers few: depth-first or greedy breaking stretch a staged process into
  // dozens of layers (measured in ADR-0024).
  "elk.layered.cycleBreaking.strategy": "MODEL_ORDER",
  "elk.spacing.nodeNode": "24",
  "elk.spacing.edgeNode": "12",
  "elk.spacing.edgeEdge": "8",
  "elk.layered.spacing.nodeNodeBetweenLayers": "56",
  "elk.layered.spacing.edgeNodeBetweenLayers": "16",
  "elk.padding": "[top=16,left=16,bottom=16,right=16]",
};

export async function computeLayout(nodes: LayoutNode[], edges: LayoutEdge[], direction: Direction = "LR"): Promise<Layout> {
  const drawn = edges.filter((edge) => edge.source !== edge.target);
  const graph: ElkNode = {
    id: "view",
    layoutOptions: { ...OPTIONS, "elk.direction": direction === "TB" ? "DOWN" : "RIGHT" },
    children: processOrder(nodes, drawn).map((node) => ({
      id: node.id,
      width: nodeWidth(node.label, node.detail),
      height: NODE_HEIGHT,
    })),
    edges: drawn.map((edge) => ({ id: edge.id, sources: [edge.source], targets: [edge.target] })),
  };
  const result = await elk.layout(graph);

  const placed = new Map((result.children ?? []).map((child) => [child.id, child]));
  const positioned = nodes.map((node) => {
    const child = placed.get(node.id);
    return {
      id: node.id,
      x: round(child?.x ?? 0),
      y: round(child?.y ?? 0),
      width: child?.width ?? nodeWidth(node.label, node.detail),
      height: child?.height ?? NODE_HEIGHT,
    };
  });

  // Each route runs border to border, bending around the activities in between.
  const raw = new Map<string, Point[]>(
    (result.edges ?? []).map((edge) => [
      edge.id,
      (edge.sections ?? []).flatMap((section) => [section.startPoint, ...(section.bendPoints ?? []), section.endPoint]),
    ]),
  );
  const byPair = new Map(drawn.map((edge) => [`${edge.source}>${edge.target}`, edge.id]));
  for (const edge of drawn) {
    const reverse = byPair.get(`${edge.target}>${edge.source}`);
    if (reverse === undefined || edge.id > reverse) continue; // each pair once, in id order
    const [forward, backward] = separate(raw.get(edge.id) ?? [], raw.get(reverse) ?? []);
    raw.set(edge.id, forward);
    raw.set(reverse, backward);
  }
  return {
    nodes: positioned,
    routes: drawn.map((edge) => ({
      id: edge.id,
      points: (raw.get(edge.id) ?? []).map((p) => ({ x: round(p.x), y: round(p.y) })),
    })),
    width: Math.round(result.width ?? 0),
    height: Math.round(result.height ?? 0),
  };
}
