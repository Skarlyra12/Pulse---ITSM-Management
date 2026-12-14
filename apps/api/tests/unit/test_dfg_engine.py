"""The discovery engine against hand-calculated fixtures, its invariants and an
independent reference implementation (ADR-0018)."""

import csv
import json
import os
import random
import subprocess
import sys
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pulse.modules.discovery.engine import (
    INPUT_SCHEMA,
    DiscoveryConfig,
    GraphLimitExceededError,
    Limits,
    ProcessGraph,
    Projection,
    discover,
    node_id,
    violations,
)
from pulse.modules.discovery.engine.reference import ReferenceEvent, ReferenceResult, reference_dfg
from pulse.synthetic.generating_models import GENERATING_MODELS
from pulse.synthetic.generator import generate

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "dfg-fixtures"
FIXTURE_NAMES = sorted(path.name for path in FIXTURES.iterdir() if path.is_dir())
DEFAULT = DiscoveryConfig()

Event = tuple[str, str, str | None, datetime, int]


# --- helpers ------------------------------------------------------------------------------


def _frame(events: list[Event]) -> pl.DataFrame:
    return pl.DataFrame(events, schema=list(INPUT_SCHEMA.items()), orient="row")


def _reference(events: list[Event], projection: Projection) -> ReferenceResult:
    return reference_dfg(
        (ReferenceEvent(*event) for event in events),
        keep_lifecycle=projection is Projection.ACTIVITY_LIFECYCLE,
    )


def _fixture_events(name: str) -> list[Event]:
    with (FIXTURES / name / "events.csv").open(newline="") as handle:
        return [
            (
                row["case_id"],
                row["activity"],
                row["lifecycle"] or None,
                datetime.fromisoformat(row["timestamp"]),
                sequence,
            )
            for sequence, row in enumerate(csv.DictReader(handle), start=1)
        ]


def _expectations() -> list[tuple[str, str]]:
    cases = []
    for name in FIXTURE_NAMES:
        expected = json.loads((FIXTURES / name / "expected.json").read_text())["expected"]
        cases += [(name, projection) for projection in expected]
    return cases


def _as_counts(graph: ProcessGraph) -> dict[str, Any]:
    """The engine's graph in a plain, identity-free form, comparable with the others."""
    keys = {node.id: (node.activity, node.lifecycle) for node in graph.nodes}
    return {
        "events": graph.events,
        "cases": graph.cases,
        "nodes": {
            keys[node.id]: (node.occurrences, node.cases, node.starts, node.ends)
            for node in graph.nodes
        },
        "edges": {
            (keys[edge.source], keys[edge.target]): (edge.occurrences, edge.cases)
            for edge in graph.edges
        },
    }


def _reference_counts(result: ReferenceResult) -> dict[str, Any]:
    return {
        "events": result.events,
        "cases": result.cases,
        "nodes": result.nodes,
        "edges": result.edges,
    }


def _expected_counts(name: str, projection: str) -> dict[str, Any]:
    expected = json.loads((FIXTURES / name / "expected.json").read_text())["expected"][projection]
    return {
        "events": expected["events"],
        "cases": expected["cases"],
        "nodes": {
            (n["activity"], n["lifecycle"]): (n["occurrences"], n["cases"], n["starts"], n["ends"])
            for n in expected["nodes"]
        },
        "edges": {
            (tuple(e["source"]), tuple(e["target"])): (e["occurrences"], e["cases"])
            for e in expected["edges"]
        },
    }


# --- hand-calculated fixtures -------------------------------------------------------------


@pytest.mark.parametrize(("name", "projection"), _expectations())
def test_the_engine_reproduces_the_hand_calculated_graph(name: str, projection: str) -> None:
    graph = discover(_frame(_fixture_events(name)), DiscoveryConfig(Projection(projection)))

    assert _as_counts(graph) == _expected_counts(name, projection)
    assert violations(graph) == []


@pytest.mark.parametrize(("name", "projection"), _expectations())
def test_the_reference_reproduces_the_hand_calculated_graph(name: str, projection: str) -> None:
    result = _reference(_fixture_events(name), Projection(projection))

    assert _reference_counts(result) == _expected_counts(name, projection)


def test_the_briefs_example_has_four_activities_five_edges_and_eleven_transitions() -> None:
    graph = discover(_frame(_fixture_events("four-incidents")), DEFAULT)

    assert (graph.events, graph.cases, len(graph.nodes), len(graph.edges)) == (15, 4, 4, 5)
    assert sum(edge.occurrences for edge in graph.edges) == 11
    assert [node.activity for node in graph.start_nodes] == ["Open"]
    assert [node.activity for node in graph.end_nodes] == ["Resolve"]


def test_no_transition_crosses_a_case_boundary() -> None:
    t = datetime(2026, 1, 1, tzinfo=UTC)
    graph = discover(_frame([("c1", "A", None, t, 1), ("c2", "B", None, t, 2)]), DEFAULT)

    assert graph.edges == ()
    assert violations(graph) == []


def test_the_empty_log_gives_the_empty_graph() -> None:
    graph = discover(_frame([]), DEFAULT)

    assert (graph.events, graph.cases, graph.nodes, graph.edges) == (0, 0, (), ())
    assert violations(graph) == []


def test_missing_columns_are_refused() -> None:
    with pytest.raises(ValueError, match="source_sequence"):
        discover(pl.DataFrame({"case_id": ["c"], "activity": ["A"]}), DEFAULT)


# --- identity and canonical form ----------------------------------------------------------


def test_the_checksum_of_the_briefs_example_is_pinned() -> None:
    """A changed value means results changed: bump ALGORITHM_VERSION if intended."""
    graph = discover(_frame(_fixture_events("four-incidents")), DEFAULT)

    assert graph.checksum() == "9e401b0643a7002f40854bc9841b7161714b84df4a44ffa1c705e617b845fe49"


def test_identities_do_not_depend_on_pythons_hash_seed() -> None:
    script = (
        "from pulse.modules.discovery.engine import node_id, Projection;"
        "print(node_id(Projection.ACTIVITY_LIFECYCLE, 'Open', None))"
    )
    seen = {
        subprocess.run(  # noqa: S603
            [sys.executable, "-c", script],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for seed in ("0", "1", "4242")
    }

    assert seen == {str(node_id(Projection.ACTIVITY_LIFECYCLE, "Open", None))}


def test_the_projection_is_part_of_every_identity() -> None:
    assert node_id(Projection.ACTIVITY, "A", None) != node_id(
        Projection.ACTIVITY_LIFECYCLE, "A", None
    )
    events = _frame(_fixture_events("four-incidents"))
    assert (
        discover(events, DiscoveryConfig(Projection.ACTIVITY)).checksum()
        != discover(events, DEFAULT).checksum()
    )


def test_the_canonical_form_holds_no_execution_metadata() -> None:
    canonical = discover(_frame(_fixture_events("four-incidents")), DEFAULT).canonical()

    assert set(canonical) == {
        "schema_version",
        "algorithm",
        "algorithm_version",
        "config",
        "events",
        "cases",
        "nodes",
        "edges",
    }


# --- limits -------------------------------------------------------------------------------


def test_too_many_activities_is_an_error_not_a_smaller_graph() -> None:
    with pytest.raises(GraphLimitExceededError) as raised:
        discover(_frame(_fixture_events("boundaries")), DEFAULT, Limits(6, 100))

    assert (raised.value.kind, raised.value.limit, raised.value.actual) == ("activities", 6, 7)


def test_too_many_transitions_is_an_error_not_a_smaller_graph() -> None:
    with pytest.raises(GraphLimitExceededError) as raised:
        discover(_frame(_fixture_events("four-incidents")), DEFAULT, Limits(100, 4))

    assert (raised.value.kind, raised.value.actual) == ("transitions", 5)


# --- properties on random logs ------------------------------------------------------------

ACTIVITIES = st.sampled_from(["A", "B", "C", "Ä", "a", "Z z", "é"])
LIFECYCLES = st.sampled_from([None, "start", "complete"])


@st.composite
def event_logs(draw: st.DrawFn) -> list[Event]:
    """Random logs with ties, repeats, single-event cases and shuffled source order."""
    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    events: list[tuple[str, str, str | None, datetime]] = []
    for case in range(draw(st.integers(0, 8))):
        for _ in range(draw(st.integers(1, 8))):
            minute = draw(st.integers(0, 5))  # few distinct instants: many ties
            events.append(
                (f"case-{case}", draw(ACTIVITIES), draw(LIFECYCLES), t0 + timedelta(minutes=minute))
            )
    order = draw(st.permutations(range(len(events))))
    return [(*events[index], sequence) for sequence, index in enumerate(order, start=1)]


@given(event_logs(), st.sampled_from(list(Projection)))
@settings(max_examples=300, deadline=None)
def test_the_engine_agrees_with_the_reference(events: list[Event], projection: Projection) -> None:
    graph = discover(_frame(events), DiscoveryConfig(projection))

    assert _as_counts(graph) == _reference_counts(_reference(events, projection))


@given(event_logs(), st.sampled_from(list(Projection)))
@settings(max_examples=300, deadline=None)
def test_every_graph_satisfies_the_invariants(events: list[Event], projection: Projection) -> None:
    assert violations(discover(_frame(events), DiscoveryConfig(projection))) == []


@given(event_logs(), st.randoms(use_true_random=False))
@settings(max_examples=150, deadline=None)
def test_row_order_never_changes_the_result(events: list[Event], rng: random.Random) -> None:
    shuffled = list(events)
    rng.shuffle(shuffled)  # same events, same source sequences, different row order

    assert (
        discover(_frame(shuffled), DEFAULT).canonical_bytes()
        == discover(_frame(events), DEFAULT).canonical_bytes()
    )


# --- generated logs: generating-model truth vs observed truth -----------------------------


def _generated(scenario: str, cases: int, seed: int) -> list[Event]:
    return [
        (e.case_id, e.activity, e.lifecycle, e.timestamp, sequence)
        for sequence, e in enumerate(generate(scenario, cases, seed).events, start=1)
    ]


@pytest.mark.parametrize("scenario", sorted(GENERATING_MODELS))
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_observed_graphs_stay_within_what_the_generating_model_permits(
    scenario: str, seed: int
) -> None:
    model = GENERATING_MODELS[scenario]
    graph = discover(_frame(_generated(scenario, 300, seed)), DEFAULT)
    keys = {node.id: (node.activity, node.lifecycle) for node in graph.nodes}

    observed = {(keys[edge.source], keys[edge.target]) for edge in graph.edges}
    assert observed <= model.transitions
    assert {keys[node.id] for node in graph.start_nodes} <= model.starts
    assert {keys[node.id] for node in graph.end_nodes} <= model.ends
    # Containment, never equality: a finite log need not show every permitted pair.


def test_a_high_cardinality_log_matches_the_reference_and_the_invariants() -> None:
    events = _generated("high-cardinality", 1_500, seed=11)
    graph = discover(_frame(events), DEFAULT)

    assert len(graph.nodes) > 1_500
    assert violations(graph) == []
    assert _as_counts(graph) == _reference_counts(_reference(events, Projection.ACTIVITY_LIFECYCLE))


# --- the invariant checker can fail -------------------------------------------------------


def _corrupt(change: str) -> ProcessGraph:
    """The brief's example graph with one deliberate defect."""
    graph = discover(_frame(_fixture_events("four-incidents")), DEFAULT)
    nodes, edges = list(graph.nodes), list(graph.edges)
    first, edge = nodes[0], edges[0]
    match change:
        case "duplicate node":
            nodes.append(first)
        case "node total":
            nodes[0] = replace(first, occurrences=first.occurrences + 1)
        case "edge total":
            edges[0] = replace(edge, occurrences=edge.occurrences + 1)
        case "starts total":
            nodes[0] = replace(first, starts=first.starts + 1)
        case "ends total":
            nodes[0] = replace(first, ends=first.ends + 1)
        case "duplicate edge":
            edges.append(edge)
        case "starts over cases":
            nodes[0] = replace(first, starts=first.cases + 1)
        case "dangling edge":
            edges[0] = replace(edge, source=uuid.uuid4())
        case "edge cases":
            edges[0] = replace(edge, cases=0)
        case "node cases":
            nodes[0] = replace(first, cases=first.occurrences + 1)
        case "graph totals":
            return replace(graph, events=graph.events + 1)
    return replace(graph, nodes=tuple(nodes), edges=tuple(edges))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("duplicate node", "node identities are not unique"),
        ("node total", "node occurrences do not sum to the number of events"),
        ("edge total", "edge occurrences do not sum to events minus cases"),
        ("starts total", "observed starts do not sum to the number of cases"),
        ("ends total", "observed ends do not sum to the number of cases"),
        ("duplicate edge", "edge identities are not unique"),
        ("starts over cases", "has more starts or ends than cases"),
        ("dangling edge", "references a missing node"),
        ("edge cases", "has invalid counts"),
        ("node cases", "has invalid counts"),
        ("graph totals", "node occurrences do not sum to the number of events"),
    ],
)
def test_each_invariant_detects_its_violation(change: str, message: str) -> None:
    found = violations(_corrupt(change))

    assert any(message in problem for problem in found), found


def test_a_node_whose_flow_does_not_balance_is_reported() -> None:
    graph = discover(_frame(_fixture_events("four-incidents")), DEFAULT)
    assign = next(node for node in graph.nodes if node.activity == "Assign")
    # Move one occurrence from Assign to Escalate: totals still sum, flows do not.
    nodes = tuple(
        replace(node, occurrences=node.occurrences - 1)
        if node is assign
        else replace(node, occurrences=node.occurrences + 1)
        if node.activity == "Escalate"
        else node
        for node in graph.nodes
    )

    found = violations(replace(graph, nodes=nodes))

    assert any("incoming transitions plus starts" in problem for problem in found)
    assert any("outgoing transitions plus ends" in problem for problem in found)
    assert not any("do not sum" in problem for problem in found)


def test_a_graph_carries_the_versions_that_produced_it() -> None:
    """A stored model rebuilt under newer code must still reproduce its own checksum."""
    graph = discover(_frame(_fixture_events("four-incidents")), DEFAULT)
    older = replace(graph, algorithm_version="0.9.0")

    assert older.canonical()["algorithm_version"] == "0.9.0"
    assert older.checksum() != graph.checksum()
    assert replace(older, algorithm_version=graph.algorithm_version).checksum() == graph.checksum()
