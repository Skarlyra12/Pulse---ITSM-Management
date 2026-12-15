import { describe, expect, it } from "vitest";

import complete from "@/test/four-incidents.view.json";

import { activityDetail, activityLabel } from "./explorer";
import {
  type LayoutEdge,
  type LayoutNode,
  NODE_HEIGHT,
  nodeWidth,
  processOrder,
  routeMiddle,
  routePath,
  separate,
} from "./layout";
import { computeLayout } from "./layout-engine";

const nodes: LayoutNode[] = complete.activities.map((a) => ({
  id: a.id,
  label: activityLabel(a),
  detail: activityDetail(a),
  starts: a.starts,
}));
const edges: LayoutEdge[] = complete.transitions.map((t) => ({ id: t.id, source: t.source, target: t.target, occurrences: t.occurrences }));
const idOf = (name: string) => complete.activities.find((a) => a.activity === name)!.id;

describe("layout", () => {
  it("gives the same arrangement for the same view", async () => {
    const first = await computeLayout(nodes, edges);
    for (let run = 0; run < 3; run++) expect(await computeLayout(nodes, edges)).toEqual(first);
    expect(await computeLayout(nodes, edges, "TB")).toEqual(await computeLayout(nodes, edges, "TB"));
  });

  it("places every activity once and routes every transition between two activities", async () => {
    const layout = await computeLayout(nodes, edges);
    expect(layout.nodes.map((n) => n.id)).toEqual(nodes.map((n) => n.id));
    expect(layout.routes.map((r) => r.id).sort()).toEqual(edges.map((e) => e.id).sort());
    for (const route of layout.routes) expect(route.points.length).toBeGreaterThanOrEqual(2);
    for (const node of layout.nodes) expect(node.height).toBe(NODE_HEIGHT);
    // Nothing overlaps: every pair of activities is apart on at least one axis.
    for (const a of layout.nodes) {
      for (const b of layout.nodes) {
        if (a === b) continue;
        const apart = a.x + a.width <= b.x || b.x + b.width <= a.x || a.y + a.height <= b.y || b.y + b.height <= a.y;
        expect(apart).toBe(true);
      }
    }
  });

  it("ranks left to right on wide screens and top to bottom on narrow ones", async () => {
    const wide = await computeLayout(nodes, edges, "LR");
    const narrow = await computeLayout(nodes, edges, "TB");
    const at = (layout: typeof wide, name: string) => layout.nodes.find((n) => n.id === idOf(name))!;
    expect(at(wide, "Open").x).toBeLessThan(at(wide, "Assign").x);
    expect(at(wide, "Assign").x).toBeLessThan(at(wide, "Resolve").x);
    expect(at(narrow, "Open").y).toBeLessThan(at(narrow, "Assign").y);
    expect(at(narrow, "Assign").y).toBeLessThan(at(narrow, "Resolve").y);
  });

  it("leaves self-loops out of the ranking and the routes", async () => {
    const loop: LayoutEdge = { id: "loop", source: idOf("Assign"), target: idOf("Assign"), occurrences: 1 };
    const withLoop = await computeLayout(nodes, [...edges, loop]);
    expect(withLoop.nodes).toEqual((await computeLayout(nodes, edges)).nodes);
    expect(withLoop.routes.find((r) => r.id === "loop")).toBeUndefined();
  });

  it("draws a transition and its reverse apart, so both counts can be read", async () => {
    // The fixture's rework: Assign → Escalate and Escalate → Assign.
    const there = complete.transitions.find((t) => t.source === idOf("Assign") && t.target === idOf("Escalate"))!;
    const back = complete.transitions.find((t) => t.source === idOf("Escalate") && t.target === idOf("Assign"))!;
    for (const direction of ["LR", "TB"] as const) {
      const routes = (await computeLayout(nodes, edges, direction)).routes;
      const a = routeMiddle(routes.find((r) => r.id === there.id)!.points)!;
      const b = routeMiddle(routes.find((r) => r.id === back.id)!.points)!;
      expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThanOrEqual(19.9);
    }
  });

  it("bends two straight, overlapping routes apart and leaves their ends in place", () => {
    const [forward, backward] = separate(
      [
        { x: 0, y: 0 },
        { x: 100, y: 0 },
      ],
      [
        { x: 100, y: 0 },
        { x: 0, y: 0 },
      ],
    );
    expect(forward[0]).toEqual({ x: 0, y: 0 });
    expect(forward.at(-1)).toEqual({ x: 100, y: 0 });
    const gap = Math.hypot(forward[1]!.x - backward[1]!.x, forward[1]!.y - backward[1]!.y);
    expect(gap).toBeCloseTo(20);
  });

  it("sizes nodes from their text within fixed bounds", () => {
    expect(nodeWidth("A", "1 events")).toBe(120);
    expect(nodeWidth("x".repeat(200), "1 events")).toBe(280);
    expect(nodeWidth("Register incident", "100 events · starts 100")).toBeGreaterThan(
      nodeWidth("Close", "100 events"),
    );
  });
});

describe("process order", () => {
  const node = (id: string, starts = 0): LayoutNode => ({ id, label: id, detail: "", starts });
  const edge = (source: string, target: string, occurrences: number): LayoutEdge => ({
    id: `${source}${target}`,
    source,
    target,
    occurrences,
  });

  it("meets activities from the starts, and puts rework against the order", () => {
    // Canonical (alphabetical) order would put Assign before Open; the process does not.
    const order = processOrder(
      [node("Assign"), node("Close"), node("Escalate"), node("Open", 4), node("Resolve")],
      [edge("Open", "Assign", 4), edge("Assign", "Escalate", 1), edge("Assign", "Resolve", 3),
       edge("Escalate", "Assign", 1), edge("Resolve", "Close", 4)],
    );
    expect(order.map((n) => n.id)).toEqual(["Open", "Assign", "Escalate", "Resolve", "Close"]);
  });

  it("orders activities at the same distance by the transitions between them", () => {
    // Reassign and Resolve are both two steps from the start; Reassign leads to Resolve.
    const order = processOrder(
      [node("Assign", 9), node("Reassign"), node("Reopen"), node("Resolve")],
      [edge("Assign", "Resolve", 7), edge("Assign", "Reassign", 2), edge("Reassign", "Resolve", 2),
       edge("Resolve", "Reopen", 1), edge("Reopen", "Resolve", 1)],
    );
    expect(order.map((n) => n.id)).toEqual(["Assign", "Reassign", "Resolve", "Reopen"]);
  });

  it("reaches activities no start leads to, from those nothing leads to, then the rest", () => {
    const order = processOrder(
      [node("B"), node("A", 1), node("X"), node("Y"), node("P"), node("Q")],
      [edge("A", "B", 1), edge("X", "Y", 1), edge("P", "Q", 1), edge("Q", "P", 1)],
    );
    expect(order.map((n) => n.id)).toEqual(["A", "B", "X", "Y", "P", "Q"]);
  });

  it("keeps every activity exactly once and is the same for the same input", () => {
    const nodes = complete.activities.map((a) => node(a.id, a.starts));
    const edges = complete.transitions.map((t) => edge(t.source, t.target, t.occurrences));
    const order = processOrder(nodes, edges);
    expect(order.map((n) => n.id).sort()).toEqual(nodes.map((n) => n.id).sort());
    expect(processOrder(nodes, edges)).toEqual(order);
  });
});

describe("routes", () => {
  it("draws a smooth path through every point, starting and ending on them", () => {
    const points = [
      { x: 0, y: 0 },
      { x: 50, y: 10 },
      { x: 100, y: 0 },
    ];
    const path = routePath(points);
    expect(path.startsWith("M 0 0 C")).toBe(true);
    expect(path.endsWith("100 0")).toBe(true);
    expect(path).toContain("50 10");
    expect(routePath([])).toBe("");
  });

  it("labels a route at its middle", () => {
    expect(routeMiddle([{ x: 0, y: 0 }, { x: 4, y: 2 }, { x: 8, y: 0 }])).toEqual({ x: 4, y: 2 });
    expect(routeMiddle([{ x: 0, y: 0 }, { x: 10, y: 4 }])).toEqual({ x: 5, y: 2 });
    expect(routeMiddle([])).toBeNull();
  });
});
