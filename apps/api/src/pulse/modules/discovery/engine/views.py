"""Graph views: filtered, bounded views over an immutable process model (ADR-0023).

A view never changes the model. It selects nodes and edges to show, keeps their original
identities and counts, and says exactly what it left out:

* a node is visible when its occurrences reach ``min_activity_occurrences``;
* an edge is visible when its occurrences reach ``min_transition_occurrences`` *and*
  both its ends are visible. A hidden edge is hidden either because it is below the
  threshold or because an end is hidden; the two are counted apart;
* every visible node also reports how many of its incoming and outgoing transitions are
  hidden, so a missing edge on screen is never mistaken for one that never occurred.

Thresholds are absolute counts of occurrences (events for activities, adjacent pairs for
transitions), never percentages. Global totals always come from the model, never from
the visible subgraph. A view larger than its rendering budget is refused with a
suggested filter, never truncated.
"""

import uuid
from dataclasses import dataclass

from pulse.modules.discovery.engine.model import (
    ActivityNode,
    ProcessGraph,
    TransitionEdge,
    canonical_json,
)

VIEW_CONTRACT_VERSION = 1
VIEW_NAMESPACE = uuid.UUID("0b8b2d7e-6a35-4c84-9f1d-3e5a2c7d9b10")


@dataclass(frozen=True)
class ViewFilter:
    min_activity_occurrences: int = 1
    min_transition_occurrences: int = 1

    def __post_init__(self) -> None:
        if self.min_activity_occurrences < 1 or self.min_transition_occurrences < 1:
            msg = "thresholds are counts of at least 1"
            raise ValueError(msg)

    def normalized(self) -> dict[str, int]:
        return {
            "min_activity_occurrences": self.min_activity_occurrences,
            "min_transition_occurrences": self.min_transition_occurrences,
        }

    @property
    def is_complete(self) -> bool:
        """The filter that shows the whole model."""
        return self == ViewFilter()


@dataclass(frozen=True)
class Budget:
    """The most a view may show. Configurable hypotheses, set from measurements."""

    max_activities: int
    max_transitions: int


@dataclass(frozen=True)
class VisibleNode:
    node: ActivityNode
    hidden_incoming: int  # incoming transitions of this node that the view hides
    hidden_outgoing: int


@dataclass(frozen=True)
class GraphView:
    view_id: uuid.UUID
    filter: ViewFilter
    budget: Budget  # the budget the view was checked against
    nodes: tuple[VisibleNode, ...]  # in the model's canonical order
    edges: tuple[TransitionEdge, ...]
    total_nodes: int
    total_edges: int
    hidden_edges_below_threshold: int
    hidden_edges_with_hidden_activity: int

    @property
    def hidden_nodes(self) -> int:
        return self.total_nodes - len(self.nodes)

    @property
    def hidden_edges(self) -> int:
        return self.total_edges - len(self.edges)

    @property
    def complete(self) -> bool:
        return self.hidden_nodes == 0 and self.hidden_edges == 0


class ViewTooLargeError(Exception):
    def __init__(
        self,
        visible_nodes: int,
        visible_edges: int,
        budget: Budget,
        suggestion: ViewFilter,
        suggested_nodes: int,
        suggested_edges: int,
    ) -> None:
        super().__init__(
            f"the view would show {visible_nodes} activities and {visible_edges} transitions;"
            f" the budget is {budget.max_activities} and {budget.max_transitions}"
        )
        self.visible_nodes = visible_nodes
        self.visible_edges = visible_edges
        self.budget = budget
        self.suggestion = suggestion
        # What the suggestion shows. When more activities tie at the cut-off than the budget
        # allows, the least strict filter that fits shows none: the caller must say so.
        self.suggested_nodes = suggested_nodes
        self.suggested_edges = suggested_edges


def view_id(model_id: uuid.UUID, view_filter: ViewFilter) -> uuid.UUID:
    """The same model and filter always name the same view."""
    key = ["view", VIEW_CONTRACT_VERSION, str(model_id), view_filter.normalized()]
    return uuid.uuid5(VIEW_NAMESPACE, canonical_json(key).decode())


def _visible(
    graph: ProcessGraph, view_filter: ViewFilter
) -> tuple[list[ActivityNode], list[TransitionEdge], int, int]:
    nodes = [n for n in graph.nodes if n.occurrences >= view_filter.min_activity_occurrences]
    shown = {n.id for n in nodes}
    edges: list[TransitionEdge] = []
    below = with_hidden_end = 0
    for edge in graph.edges:
        if edge.occurrences < view_filter.min_transition_occurrences:
            below += 1
        elif edge.source not in shown or edge.target not in shown:
            with_hidden_end += 1
        else:
            edges.append(edge)
    return nodes, edges, below, with_hidden_end


def build_view(
    model_id: uuid.UUID, graph: ProcessGraph, view_filter: ViewFilter, budget: Budget
) -> GraphView:
    nodes, edges, below, with_hidden_end = _visible(graph, view_filter)
    if len(nodes) > budget.max_activities or len(edges) > budget.max_transitions:
        suggestion = suggest_filter(graph, view_filter, budget)
        suggested_nodes, suggested_edges, _, _ = _visible(graph, suggestion)
        raise ViewTooLargeError(
            len(nodes),
            len(edges),
            budget,
            suggestion,
            len(suggested_nodes),
            len(suggested_edges),
        )
    shown_edges = {edge.id for edge in edges}
    hidden_in: dict[uuid.UUID, int] = {}
    hidden_out: dict[uuid.UUID, int] = {}
    for edge in graph.edges:
        if edge.id not in shown_edges:
            hidden_in[edge.target] = hidden_in.get(edge.target, 0) + 1
            hidden_out[edge.source] = hidden_out.get(edge.source, 0) + 1
    return GraphView(
        view_id=view_id(model_id, view_filter),
        filter=view_filter,
        budget=budget,
        nodes=tuple(VisibleNode(n, hidden_in.get(n.id, 0), hidden_out.get(n.id, 0)) for n in nodes),
        edges=tuple(edges),
        total_nodes=len(graph.nodes),
        total_edges=len(graph.edges),
        hidden_edges_below_threshold=below,
        hidden_edges_with_hidden_activity=with_hidden_end,
    )


def _threshold(counts: list[int], limit: int, floor: int) -> int:
    """The smallest threshold >= floor that keeps at most ``limit`` of ``counts``."""
    ordered = sorted(counts)  # ascending
    if len([c for c in ordered if c >= floor]) <= limit:
        return floor
    # Keeping exactly the values >= t; the (limit + 1)-th largest must fall below t.
    cutoff = ordered[len(ordered) - limit - 1] + 1
    return max(floor, cutoff)


def suggest_filter(graph: ProcessGraph, current: ViewFilter, budget: Budget) -> ViewFilter:
    """The least strict filter at or above ``current`` that fits the budget.

    Activities first, then transitions among the activities that remain visible. Ties at
    a cut-off are all hidden or all shown, so the suggestion can show fewer elements than
    the budget allows; it never shows more.
    """
    activity = _threshold(
        [n.occurrences for n in graph.nodes],
        budget.max_activities,
        current.min_activity_occurrences,
    )
    shown = {n.id for n in graph.nodes if n.occurrences >= activity}
    candidates = [e.occurrences for e in graph.edges if e.source in shown and e.target in shown]
    transition = _threshold(candidates, budget.max_transitions, current.min_transition_occurrences)
    return ViewFilter(activity, transition)


__all__ = [
    "VIEW_CONTRACT_VERSION",
    "Budget",
    "GraphView",
    "ViewFilter",
    "ViewTooLargeError",
    "VisibleNode",
    "build_view",
    "suggest_filter",
    "view_id",
]
