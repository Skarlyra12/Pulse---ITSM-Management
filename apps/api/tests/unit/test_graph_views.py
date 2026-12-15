"""Graph views over a model: filter semantics, budgets and identity (ADR-0023)."""

import csv
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pulse.modules.discovery.engine import INPUT_SCHEMA, DiscoveryConfig, ProcessGraph, discover
from pulse.modules.discovery.engine.views import (
    Budget,
    ViewFilter,
    ViewTooLargeError,
    build_view,
    suggest_filter,
    view_id,
)

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "dfg-fixtures"
MODEL = uuid.UUID("11111111-1111-5111-8111-111111111111")
ROOMY = Budget(10_000, 10_000)


def _fixture(name: str) -> ProcessGraph:
    with (FIXTURES / name / "events.csv").open(newline="") as handle:
        rows = [
            (
                r["case_id"],
                r["activity"],
                r["lifecycle"] or None,
                datetime.fromisoformat(r["timestamp"]),
                i,
            )
            for i, r in enumerate(csv.DictReader(handle), start=1)
        ]
    return discover(
        pl.DataFrame(rows, schema=list(INPUT_SCHEMA.items()), orient="row"), DiscoveryConfig()
    )


def _names(graph: ProcessGraph) -> dict[uuid.UUID, str]:
    return {node.id: node.activity for node in graph.nodes}


# --- hand-checked on the brief's example -------------------------------------------------
# Assign 5, Open 4, Resolve 4, Escalate 2; Open->Assign 4, Assign->Resolve 3,
# Assign->Escalate 2, Escalate->Resolve 1, Escalate->Assign 1.


def test_the_default_filter_shows_the_whole_model() -> None:
    graph = _fixture("four-incidents")
    view = build_view(MODEL, graph, ViewFilter(), ROOMY)

    assert view.complete
    assert (len(view.nodes), len(view.edges), view.hidden_nodes, view.hidden_edges) == (4, 5, 0, 0)
    assert all(v.hidden_incoming == v.hidden_outgoing == 0 for v in view.nodes)


def test_an_activity_threshold_hides_its_transitions_and_says_why() -> None:
    graph = _fixture("four-incidents")
    names = _names(graph)
    view = build_view(MODEL, graph, ViewFilter(min_activity_occurrences=3), ROOMY)

    assert [names[v.node.id] for v in view.nodes] == ["Assign", "Open", "Resolve"]
    assert sorted((names[e.source], names[e.target]) for e in view.edges) == [
        ("Assign", "Resolve"), ("Open", "Assign")
    ]  # fmt: skip
    assert (view.hidden_edges_below_threshold, view.hidden_edges_with_hidden_activity) == (0, 3)
    hidden = {names[v.node.id]: (v.hidden_incoming, v.hidden_outgoing) for v in view.nodes}
    assert hidden == {"Assign": (1, 1), "Open": (0, 0), "Resolve": (1, 0)}
    # Counts stay the model's, never recomputed from what is visible.
    assert {names[v.node.id]: v.node.occurrences for v in view.nodes} == {
        "Assign": 5, "Open": 4, "Resolve": 4
    }  # fmt: skip


def test_a_transition_threshold_hides_rare_transitions_only() -> None:
    graph = _fixture("four-incidents")
    view = build_view(MODEL, graph, ViewFilter(min_transition_occurrences=3), ROOMY)

    assert len(view.nodes) == 4
    assert sorted(e.occurrences for e in view.edges) == [3, 4]
    assert (view.hidden_edges_below_threshold, view.hidden_edges_with_hidden_activity) == (3, 0)
    assert not view.complete


def test_an_oversized_view_is_refused_with_a_filter_that_fits() -> None:
    graph = _fixture("four-incidents")
    budget = Budget(max_activities=2, max_transitions=10)

    with pytest.raises(ViewTooLargeError) as refused:
        build_view(MODEL, graph, ViewFilter(), budget)

    # Open and Resolve tie at 4: both go, leaving Assign alone rather than exceeding 2.
    assert (refused.value.visible_nodes, refused.value.visible_edges) == (4, 5)
    assert refused.value.suggestion == ViewFilter(min_activity_occurrences=5)
    assert len(build_view(MODEL, graph, refused.value.suggestion, budget).nodes) == 1
    # The refusal says what its suggestion shows.
    assert (refused.value.suggested_nodes, refused.value.suggested_edges) == (1, 0)


def test_a_refusal_says_when_every_filter_that_fits_shows_nothing() -> None:
    # A and D tie at 4, the most frequent: with room for one activity, any threshold that
    # keeps one keeps both, so the least strict filter that fits shows none.
    graph = _fixture("alternative-paths")

    with pytest.raises(ViewTooLargeError) as refused:
        build_view(MODEL, graph, ViewFilter(), Budget(max_activities=1, max_transitions=10))

    assert refused.value.suggestion == ViewFilter(min_activity_occurrences=5)
    assert (refused.value.suggested_nodes, refused.value.suggested_edges) == (0, 0)


def test_thresholds_are_counts_of_at_least_one() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        ViewFilter(min_activity_occurrences=0)


def test_view_identity_follows_model_and_filter_only() -> None:
    assert view_id(MODEL, ViewFilter()) == view_id(MODEL, ViewFilter(1, 1))
    assert view_id(MODEL, ViewFilter(2, 1)) != view_id(MODEL, ViewFilter(1, 2))
    assert view_id(MODEL, ViewFilter()) != view_id(uuid.uuid4(), ViewFilter())


# --- properties on random graphs ----------------------------------------------------------


@st.composite
def graphs(draw: st.DrawFn) -> ProcessGraph:
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    rows: list[tuple[str, str, None, datetime, int]] = []
    for case in range(draw(st.integers(1, 12))):
        for step in range(draw(st.integers(1, 10))):
            rows.append(
                (
                    f"c{case}",
                    draw(st.sampled_from("ABCDEFG")),
                    None,
                    t0 + timedelta(minutes=step),
                    len(rows) + 1,
                )
            )
    return discover(
        pl.DataFrame(rows, schema=list(INPUT_SCHEMA.items()), orient="row"), DiscoveryConfig()
    )


filters = st.builds(ViewFilter, st.integers(1, 12), st.integers(1, 12))
budgets = st.builds(Budget, st.integers(1, 8), st.integers(1, 30))


@given(graphs(), filters)
@settings(max_examples=300, deadline=None)
def test_every_view_is_a_consistent_subgraph_with_the_models_counts(
    graph: ProcessGraph, view_filter: ViewFilter
) -> None:
    view = build_view(MODEL, graph, view_filter, ROOMY)
    shown = {v.node.id for v in view.nodes}
    model_nodes = {n.id: n for n in graph.nodes}
    model_edges = {e.id: e for e in graph.edges}

    assert all(e.source in shown and e.target in shown for e in view.edges)
    assert all(model_nodes[v.node.id] == v.node for v in view.nodes)
    assert all(model_edges[e.id] == e for e in view.edges)
    assert len(view.nodes) + view.hidden_nodes == len(graph.nodes)
    assert len(
        view.edges
    ) + view.hidden_edges_below_threshold + view.hidden_edges_with_hidden_activity == len(
        graph.edges
    )
    hidden_ends = sum(v.hidden_incoming + v.hidden_outgoing for v in view.nodes)
    assert hidden_ends <= 2 * view.hidden_edges


@given(graphs(), filters, filters)
@settings(max_examples=200, deadline=None)
def test_stricter_filters_never_show_more(
    graph: ProcessGraph, a: ViewFilter, b: ViewFilter
) -> None:
    stricter = ViewFilter(
        max(a.min_activity_occurrences, b.min_activity_occurrences),
        max(a.min_transition_occurrences, b.min_transition_occurrences),
    )
    loose, strict = build_view(MODEL, graph, a, ROOMY), build_view(MODEL, graph, stricter, ROOMY)

    assert {v.node.id for v in strict.nodes} <= {v.node.id for v in loose.nodes}
    assert {e.id for e in strict.edges} <= {e.id for e in loose.edges}


@given(graphs(), filters, budgets)
@settings(max_examples=300, deadline=None)
def test_the_suggested_filter_fits_and_is_the_least_strict_that_does(
    graph: ProcessGraph, current: ViewFilter, budget: Budget
) -> None:
    suggestion = suggest_filter(graph, current, budget)
    view = build_view(MODEL, graph, suggestion, budget)  # never raises

    assert len(view.nodes) <= budget.max_activities
    assert len(view.edges) <= budget.max_transitions
    assert suggestion.min_activity_occurrences >= current.min_activity_occurrences
    assert suggestion.min_transition_occurrences >= current.min_transition_occurrences
    if suggestion.min_activity_occurrences > current.min_activity_occurrences:
        looser = sum(n.occurrences >= suggestion.min_activity_occurrences - 1 for n in graph.nodes)
        assert looser > budget.max_activities  # one step looser would not fit
    if suggestion.min_transition_occurrences > current.min_transition_occurrences:
        shown = {v.node.id for v in view.nodes}
        looser_edges = sum(
            e.occurrences >= suggestion.min_transition_occurrences - 1
            for e in graph.edges
            if e.source in shown and e.target in shown
        )
        assert looser_edges > budget.max_transitions  # the same, for transitions
