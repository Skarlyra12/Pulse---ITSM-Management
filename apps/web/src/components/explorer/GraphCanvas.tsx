"use client";

import "@xyflow/react/dist/base.css";

import {
  BaseEdge,
  Controls,
  type Edge,
  EdgeLabelRenderer,
  type EdgeProps,
  getBezierPath,
  Handle,
  MarkerType,
  MiniMap,
  type Node,
  type NodeProps,
  type OnEdgesChange,
  type OnNodesChange,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
} from "@xyflow/react";
import { useEffect, useMemo, useRef, useState } from "react";

import { activityDetail, activityLabel, type GraphView, type Selection, type Timing } from "@/lib/explorer";
import { count, counted, duration, shortDuration } from "@/lib/format";
import {
  type Direction,
  type Layout,
  NODE_HEIGHT,
  type Point,
  type Positioned,
  routeMiddle,
  routePath,
} from "@/lib/layout";

import styles from "./explorer.module.css";

type ActivityData = {
  label: string;
  detail: string;
  dimmed: boolean;
  direction: Direction;
};
type ActivityNode = Node<ActivityData, "activity">;
type TransitionData = {
  label: string;
  width: number;
  showLabel: boolean;
  dimmed: boolean;
  /** The layout's route, border to border; empty for a self-loop. */
  points: Point[];
  /** A self-loop's anchor: its node's upper-right corner. */
  corner: Point | null;
};
type TransitionEdge = Edge<TransitionData, "transition">;

const LABEL_ALL_EDGES_UP_TO = 120;
const INK = "#1b1a17";
const MUTED = "#8a867c";
const FIT = { padding: "24px" } as const; // React Flow reads a bare number as pixels
// Arrowheads in user space: the same size on every edge, whatever its stroke width.
const ARROW = { type: MarkerType.ArrowClosed, width: 28, height: 28, markerUnits: "userSpaceOnUse" } as const;

function ActivityNodeCard({ data, selected }: NodeProps<ActivityNode>) {
  return (
    <div className={styles.node} data-selected={selected} data-dimmed={data.dimmed}>
      <Handle
        type="target"
        position={data.direction === "TB" ? Position.Top : Position.Left}
        className={styles.handle}
        isConnectable={false}
      />
      <span className={styles.nodeLabel}>{data.label}</span>
      <span className={styles.nodeDetail}>{data.detail}</span>
      <Handle
        type="source"
        position={data.direction === "TB" ? Position.Bottom : Position.Right}
        className={styles.handle}
        isConnectable={false}
      />
    </div>
  );
}

function TransitionEdgeView(props: EdgeProps<TransitionEdge>) {
  const { id, source, target, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition } = props;
  const data = props.data;
  const points = data?.points ?? [];
  let path: string;
  let labelX: number;
  let labelY: number;
  const middle = routeMiddle(points);
  const corner = data?.corner ?? null;
  if (source === target && corner) {
    // A self-loop: a small loop on the node's upper-right corner, out of the top edge and
    // back into the right edge, clear of the edges that pass the node.
    const { x, y } = corner;
    path = `M ${x - 20} ${y} C ${x - 20} ${y - 36}, ${x + 36} ${y + 16}, ${x} ${y + 16}`;
    labelX = x + 8;
    labelY = y - 14;
  } else if (middle) {
    path = routePath(points);
    labelX = middle.x;
    labelY = middle.y;
  } else {
    [path, labelX, labelY] = getBezierPath({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition });
  }
  const stroke = props.selected ? INK : MUTED;
  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        markerEnd={props.markerEnd}
        interactionWidth={14}
        style={{
          stroke,
          strokeWidth: (data?.width ?? 1) + (props.selected ? 1 : 0),
          opacity: data?.dimmed ? 0.3 : 1,
        }}
      />
      {data?.showLabel || props.selected ? (
        <EdgeLabelRenderer>
          <div
            className={styles.edgeLabel}
            data-selected={props.selected}
            style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
          >
            {data?.label}
          </div>
        </EdgeLabelRenderer>
      ) : null}
    </>
  );
}

const nodeTypes = { activity: ActivityNodeCard };
const edgeTypes = { transition: TransitionEdgeView };

type Props = {
  view: GraphView;
  layout: Layout;
  direction: Direction;
  selection: Selection;
  onSelect: (selection: Selection) => void;
  /** Times to show on the transitions instead of counts (the time measure). */
  timing?: Timing | null;
};

/** The drawn graph. Read-only: nodes cannot be moved or connected; the model is evidence. */
export function GraphCanvas(props: Props) {
  return (
    <ReactFlowProvider>
      <Canvas {...props} />
    </ReactFlowProvider>
  );
}

function Canvas({ view, layout, direction, selection, onSelect, timing = null }: Props) {
  const flow = useReactFlow();
  const { nodes, edges } = useMemo(
    () => toFlow(view, layout, selection, direction, timing),
    [view, layout, selection, direction, timing],
  );
  // Bring an activity selected elsewhere (search, list, inspector, a shared link) into
  // view, once per selection. A pick made on the canvas itself leaves the viewport where
  // the person put it.
  const pickedHere = useRef<string | null>(null);
  const pick = (next: Selection) => {
    pickedHere.current = next?.id ?? null;
    onSelect(next);
  };
  // A link that selects a drawn activity opens on it, once React Flow is ready; fitting the
  // whole graph would otherwise run after the centring and undo it. Other views open fitted.
  const [opening] = useState(() => {
    const id = selection?.kind === "activity" ? selection.id : null;
    return layout.nodes.some((n) => n.id === id) ? id : null;
  });
  const centred = useRef<string | null>(opening);
  const centreOn = (id: string | null, animate: boolean) => {
    const node = layout.nodes.find((n) => n.id === id);
    if (!node) return;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    void flow.setCenter(node.x + node.width / 2, node.y + node.height / 2, {
      zoom: Math.max(animate ? flow.getZoom() : 0, 0.9),
      duration: still || !animate ? 0 : 200,
    });
  };
  useEffect(() => {
    const id = selection?.kind === "activity" ? selection.id : null;
    // A canvas pick counts only for the change it caused: picking the selected activity
    // again changes nothing, and must not stop a later pick of it elsewhere from centring.
    const here = id !== null && id === pickedHere.current;
    pickedHere.current = null;
    if (id === centred.current) return;
    centred.current = id;
    if (!here) centreOn(id, true);
    // centreOn reads only the layout and the flow, both listed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [flow, layout, selection]);

  const onNodesChange: OnNodesChange<ActivityNode> = (changes) => {
    // Keyboard selection (Tab, then Enter or Space) arrives as select changes.
    const picked = changes.getByType("select").find((c) => c.selected);
    if (picked) pick({ kind: "activity", id: picked.id });
  };

  const onEdgesChange: OnEdgesChange<TransitionEdge> = (changes) => {
    const picked = changes.getByType("select").find((c) => c.selected);
    if (picked) pick({ kind: "transition", id: picked.id });
  };

  return (
    <div
      className={styles.canvas}
      onKeyDown={(event) => {
        if (event.key === "Escape") pick(null);
      }}
    >
      <ReactFlow<ActivityNode, TransitionEdge>
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onNodeClick={(_, node) => pick({ kind: "activity", id: node.id })}
        onEdgeClick={(_, edge) => pick({ kind: "transition", id: edge.id })}
        onPaneClick={() => pick(null)}
        nodesDraggable={false}
        nodesConnectable={false}
        nodesFocusable
        edgesFocusable={false}
        elementsSelectable
        fitView={opening === null}
        fitViewOptions={FIT}
        onInit={() => centreOn(opening, false)}
        minZoom={0.02}
        maxZoom={2.5}
        ariaLabelConfig={{
          "controls.ariaLabel": "Zoom and fit controls",
          "minimap.ariaLabel": "Overview of the whole graph",
        }}
        aria-label="Process graph: activities and the transitions observed between them"
      >
        <Controls showInteractive={false} position="top-left" fitViewOptions={FIT} />
        <MiniMap
          pannable
          zoomable
          position="bottom-right"
          nodeColor="#d8d3c7"
          bgColor="#fbfaf6"
          maskColor="rgba(235,231,221,0.6)"
        />
        <RenderMark viewId={view.view_id} />
      </ReactFlow>
    </div>
  );
}

/**
 * Marks the first frame painted after a view is drawn (read by the rendering benchmark): the
 * second animation frame after the commit runs once the first has been painted.
 */
function RenderMark({ viewId }: { viewId: string }) {
  useEffect(() => {
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => performance.mark("pulse-render-end", { detail: { viewId } }));
    });
    return () => cancelAnimationFrame(frame);
  }, [viewId]);
  return null;
}

const cornerOf = (node: Positioned | undefined): Point | null =>
  node ? { x: node.x + node.width, y: node.y } : null;

export function toFlow(
  view: GraphView,
  layout: Layout,
  selection: Selection,
  direction: Direction = "LR",
  timing: Timing | null = null,
): { nodes: ActivityNode[]; edges: TransitionEdge[] } {
  const placed = new Map(layout.nodes.map((n) => [n.id, n]));
  const routes = new Map(layout.routes.map((r) => [r.id, r.points]));
  const selectedActivity = selection?.kind === "activity" ? selection.id : null;
  const selectedTransition = selection?.kind === "transition" ? selection.id : null;
  const transition = view.transitions.find((t) => t.id === selectedTransition);
  const focus = new Set<string>();
  if (selectedActivity) {
    focus.add(selectedActivity);
    for (const t of view.transitions) {
      if (t.source === selectedActivity) focus.add(t.target);
      if (t.target === selectedActivity) focus.add(t.source);
    }
  } else if (transition) {
    focus.add(transition.source).add(transition.target);
  }
  const highlighting = focus.size > 0;
  const names = new Map(view.activities.map((a) => [a.id, activityLabel(a)]));
  const most = Math.max(1, ...view.transitions.map((t) => t.occurrences));
  // Under the time measure, weight follows the median on a log scale: durations span
  // seconds to months. The label always states the value; weight only repeats it.
  const seconds = (us: number) => Math.log1p(us / 1_000_000);
  const longest = Math.max(
    seconds(1_000_000),
    ...view.transitions.map((t) => seconds(timing?.transitions.get(t.id)?.median_us ?? 0)),
  );

  // Keyboard order follows the drawing: rank by rank, then across each rank. Transitions are
  // reached from the inspector and the list instead, so a large view is not 1,500 tab stops.
  const reading = (a: { id: string }): [number, number] => {
    const p = placed.get(a.id);
    return direction === "TB" ? [p?.y ?? 0, p?.x ?? 0] : [p?.x ?? 0, p?.y ?? 0];
  };
  const ordered = [...view.activities].sort((a, b) => {
    const [a1, a2] = reading(a);
    const [b1, b2] = reading(b);
    return a1 - b1 || a2 - b2;
  });

  const nodes: ActivityNode[] = ordered.map((a) => {
    const position = placed.get(a.id) ?? { x: 0, y: 0, width: 160, height: NODE_HEIGHT };
    const boundary = [
      a.starts > 0 && `starts ${counted(a.starts, "case")}`,
      a.ends > 0 && `ends ${counted(a.ends, "case")}`,
    ].filter(Boolean);
    return {
      id: a.id,
      type: "activity",
      position: { x: position.x, y: position.y },
      width: position.width,
      height: position.height,
      selected: a.id === selectedActivity,
      ariaLabel: `${activityLabel(a)}: ${counted(a.occurrences, "event")} in ${counted(a.cases, "case")}${boundary.length ? `, ${boundary.join(", ")}` : ""}`,
      data: {
        label: activityLabel(a),
        detail: activityDetail(a),
        dimmed: highlighting && !focus.has(a.id),
        direction,
      },
    };
  });
  const labelAll = view.transitions.length <= LABEL_ALL_EDGES_UP_TO;
  const edges: TransitionEdge[] = view.transitions.map((t) => {
    const incident = selectedActivity !== null && (t.source === selectedActivity || t.target === selectedActivity);
    const isSelected = t.id === selectedTransition;
    const elapsed = timing?.transitions.get(t.id);
    const between = `${names.get(t.source)} to ${names.get(t.target)}`;
    return {
      id: t.id,
      type: "transition",
      source: t.source,
      target: t.target,
      selected: isSelected,
      markerEnd: { ...ARROW, color: isSelected ? INK : MUTED },
      ariaLabel: timing
        ? elapsed
          ? `${between}: median ${duration(elapsed.median_us)} between the two events, over ${counted(elapsed.count, "pair")}`
          : `${between}: no time measured`
        : `${between}: observed ${counted(t.occurrences, "time")} in ${counted(t.cases, "case")}`,
      data: {
        label: timing ? (elapsed ? shortDuration(elapsed.median_us) : "-") : count(t.occurrences),
        width: timing
          ? 1 + (3 * seconds(elapsed?.median_us ?? 0)) / longest
          : 1 + (3 * Math.log(t.occurrences)) / Math.log(Math.max(2, most)),
        showLabel: labelAll || incident,
        dimmed: highlighting && !(incident || isSelected),
        points: routes.get(t.id) ?? [],
        corner: t.source === t.target ? cornerOf(placed.get(t.source)) : null,
      },
    };
  });
  return { nodes, edges };
}
