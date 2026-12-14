/**
 * Graph geometry shared by the layout engine (layout-engine.ts, in a worker) and the
 * drawing: the layout's shape, node sizes, and how routes become paths (ADR-0024).
 *
 * Positions and routes are a visual arrangement only, never process data: nothing here is
 * stored, and nothing about the process is inferred from where a node lands.
 */

/** `starts`: cases the activity begins (where the process order starts from). */
export type LayoutNode = { id: string; label: string; detail: string; starts: number };
/** `occurrences`: how often the transition was observed (the order follows the strongest). */
export type LayoutEdge = { id: string; source: string; target: string; occurrences: number };
export type Point = { x: number; y: number };
export type Positioned = { id: string; x: number; y: number; width: number; height: number };
/** An edge route from the source node's border to the target node's, in drawing order. */
export type Route = { id: string; points: Point[] };
export type Layout = { nodes: Positioned[]; routes: Route[]; width: number; height: number };
/** Left to right on wide canvases; top to bottom on narrow ones, where ranks would not fit. */
export type Direction = "LR" | "TB";

/** Two label lines and the figure line. */
export const NODE_HEIGHT = 64;
// Deterministic width estimates, no font measurement: the label is 14px semibold sans,
// the figure line 12px monospace (0.6em a glyph). Labels longer than the cap wrap to two
// lines and are then cut with an ellipsis; the full name is in the accessible name.
const LABEL_CHAR = 8.2;
const DETAIL_CHAR = 7.3;
const CHROME = 28; // padding and border
const MIN_WIDTH = 120;
const MAX_WIDTH = 280;

export function nodeWidth(label: string, detail: string): number {
  const content = Math.max(label.length * LABEL_CHAR, detail.length * DETAIL_CHAR);
  return Math.round(Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, content + CHROME)));
}

export const round = (value: number) => Math.round(value * 10) / 10;
/** The least distance between the middles of a transition and its reverse. */
const REVERSE_GAP = 20;

/** The route with a middle point to bend when it is a straight segment. */
function bendable(points: Point[]): Point[] {
  const [a, b] = points;
  if (points.length !== 2 || !a || !b) return points;
  return [a, { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, b];
}

function shiftInterior(points: Point[], dx: number, dy: number): Point[] {
  return points.map((p, i) => (i === 0 || i === points.length - 1 ? p : { x: p.x + dx, y: p.y + dy }));
}

/**
 * A transition observed both ways would share one line with its reverse: the two routes
 * are pushed apart, along the line between their middles (or across the first route when
 * the middles coincide), until the middles, where the counts sit, are REVERSE_GAP apart.
 */
export function separate(forwardRoute: Point[], backwardRoute: Point[]): [Point[], Point[]] {
  const forward = bendable(forwardRoute);
  const backward = bendable(backwardRoute);
  const a = routeMiddle(forward);
  const b = routeMiddle(backward);
  const first = forward[0];
  const last = forward[forward.length - 1];
  if (!a || !b || !first || !last || forward.length < 3 || backward.length < 3) {
    return [forwardRoute, backwardRoute];
  }
  let ux = a.x - b.x;
  let uy = a.y - b.y;
  let gap = Math.hypot(ux, uy);
  if (gap >= REVERSE_GAP) return [forwardRoute, backwardRoute];
  if (gap < 0.5) {
    const chord = Math.hypot(last.x - first.x, last.y - first.y) || 1;
    [ux, uy, gap] = [-(last.y - first.y) / chord, (last.x - first.x) / chord, 0];
  } else {
    [ux, uy] = [ux / gap, uy / gap];
  }
  const half = (REVERSE_GAP - gap) / 2;
  return [shiftInterior(forward, ux * half, uy * half), shiftInterior(backward, -ux * half, -uy * half)];
}

/** A smooth path through the route's points (uniform Catmull-Rom, as cubic Béziers). */
export function routePath(points: Point[]): string {
  const first = points[0];
  if (!first) return "";
  const at = (i: number): Point => points[Math.max(0, Math.min(points.length - 1, i))] ?? first;
  let path = `M ${first.x} ${first.y}`;
  for (let i = 0; i < points.length - 1; i++) {
    const [p0, p1, p2, p3] = [at(i - 1), at(i), at(i + 1), at(i + 2)];
    const c1 = { x: round(p1.x + (p2.x - p0.x) / 6), y: round(p1.y + (p2.y - p0.y) / 6) };
    const c2 = { x: round(p2.x - (p3.x - p1.x) / 6), y: round(p2.y - (p3.y - p1.y) / 6) };
    path += ` C ${c1.x} ${c1.y}, ${c2.x} ${c2.y}, ${p2.x} ${p2.y}`;
  }
  return path;
}

/** Where an edge's count sits: the route's middle point (between two ranks). */
export function routeMiddle(points: Point[]): Point | null {
  if (points.length % 2 === 1) return points[(points.length - 1) / 2] ?? null;
  const a = points[points.length / 2 - 1];
  const b = points[points.length / 2];
  return a && b ? { x: round((a.x + b.x) / 2), y: round((a.y + b.y) / 2) } : null;
}

/**
 * The order in which a reader meets the activities; the layout draws an edge against it
 * as a return to an earlier activity (rework).
 *
 * 1. Levels: breadth-first distance from the observed start activities; then from the
 *    activities nothing leads to; then from whatever is left, in canonical order.
 * 2. Within a level, a weighted Eades-Lin-Smyth order on the transitions inside it: sinks
 *    last, sources first, otherwise the activity whose observed outgoing transitions most
 *    outweigh its incoming ones. Frequent successions point forward; rare returns back.
 *
 * Ties keep the canonical order of `nodes`, so the same view always gives the same order.
 */
export function processOrder(nodes: LayoutNode[], edges: LayoutEdge[]): LayoutNode[] {
  const index = new Map(nodes.map((node, i) => [node.id, i]));
  const outgoing = new Map<string, LayoutEdge[]>(nodes.map((node) => [node.id, []]));
  const incoming = new Map<string, LayoutEdge[]>(nodes.map((node) => [node.id, []]));
  for (const edge of edges) {
    if (edge.source === edge.target || !index.has(edge.source) || !index.has(edge.target)) continue;
    outgoing.get(edge.source)!.push(edge);
    incoming.get(edge.target)!.push(edge);
  }

  const level = new Map<string, number>();
  let deepest = -1;
  const spread = (roots: string[]) => {
    const queue = roots.filter((id) => !level.has(id));
    for (const id of queue) level.set(id, deepest + 1);
    for (let i = 0; i < queue.length; i++) {
      const id = queue[i]!;
      deepest = Math.max(deepest, level.get(id)!);
      for (const edge of outgoing.get(id)!) {
        if (level.has(edge.target)) continue;
        level.set(edge.target, level.get(id)! + 1);
        queue.push(edge.target);
      }
    }
  };
  spread(nodes.filter((node) => node.starts > 0).map((node) => node.id));
  spread(nodes.filter((node) => incoming.get(node.id)!.length === 0).map((node) => node.id));
  for (const node of nodes) spread([node.id]);

  const levels = new Map<number, LayoutNode[]>();
  for (const node of nodes) levels.set(level.get(node.id)!, [...(levels.get(level.get(node.id)!) ?? []), node]);
  const ordered: LayoutNode[] = [];
  for (const depth of [...levels.keys()].sort((a, b) => a - b)) {
    const members = levels.get(depth)!;
    const remaining = new Set(members.map((node) => node.id));
    const weight = (list: LayoutEdge[], end: "source" | "target") =>
      list.reduce((sum, edge) => (remaining.has(edge[end]) ? sum + edge.occurrences : sum), 0);
    const head: LayoutNode[] = [];
    const tail: LayoutNode[] = [];
    while (remaining.size > 0) {
      for (let changed = true; changed; ) {
        // Sinks found together keep their canonical order, ahead of later (deeper) sinks.
        const sinks = members.filter((node) => remaining.has(node.id) && weight(outgoing.get(node.id)!, "target") === 0);
        for (const node of sinks) remaining.delete(node.id);
        tail.unshift(...sinks);
        changed = sinks.length > 0;
        for (const node of members) {
          if (remaining.has(node.id) && weight(incoming.get(node.id)!, "source") === 0) {
            head.push(node);
            remaining.delete(node.id);
            changed = true;
          }
        }
      }
      let best: LayoutNode | null = null;
      let bestScore = -Infinity;
      for (const node of members) {
        if (!remaining.has(node.id)) continue;
        const score = weight(outgoing.get(node.id)!, "target") - weight(incoming.get(node.id)!, "source");
        if (score > bestScore) [best, bestScore] = [node, score];
      }
      if (best) {
        head.push(best);
        remaining.delete(best.id);
      }
    }
    ordered.push(...head, ...tail);
  }
  return ordered;
}
