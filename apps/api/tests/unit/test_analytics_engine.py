"""The analytics engine against hand-calculated fixtures, the statistics rules, and the
independent reference implementation (ADR-0028 to ADR-0031)."""

import csv
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from pulse.modules.analytics.engine import (
    AnalyticsConfig,
    AnalyticsResult,
    CompletionPolicy,
    LifecyclePolicy,
    ModelEdge,
    ModelInput,
    ModelNode,
    Projection,
    ResourcePolicy,
    analyse,
    violations,
)
from pulse.modules.discovery.engine import DiscoveryConfig, discover
from pulse.modules.discovery.engine import Projection as DiscoveryProjection

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "analytics-fixtures"
NAMESPACE = uuid.UUID("0d5c1c7e-3b8a-4a7e-9a52-6c2b8f1e4d30")


def load(path: Path) -> pl.DataFrame:
    """A fixture's events as the engine reads them; the source sequence is the row number."""
    with path.open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    return pl.DataFrame(
        {
            "case_id": [row["case_id"] for row in rows],
            "activity": [row["activity"] for row in rows],
            "lifecycle": [row.get("lifecycle") or None for row in rows],
            "timestamp": [datetime.fromisoformat(row["timestamp"]).astimezone(UTC) for row in rows],
            "source_sequence": list(range(1, len(rows) + 1)),
            "event_id": [str(uuid.uuid5(NAMESPACE, str(n))) for n in range(1, len(rows) + 1)],
            "resource": [row.get("resource") or None for row in rows],
        },
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
            "event_id": pl.String,
            "resource": pl.String,
        },
    )


def model_of(events: pl.DataFrame, projection: str) -> ModelInput:
    """The model discovery produces for these events, as the pipeline hands it over."""
    graph = discover(
        events.select("case_id", "activity", "lifecycle", "timestamp", "source_sequence"),
        DiscoveryConfig(DiscoveryProjection(projection)),
    )
    return ModelInput(
        id=uuid.uuid4(),
        checksum=graph.checksum(),
        algorithm="dfg",
        algorithm_version=graph.algorithm_version,
        schema_version=graph.schema_version,
        projection=Projection(projection),
        events=graph.events,
        cases=graph.cases,
        nodes=tuple(ModelNode(n.id, n.activity, n.lifecycle, i) for i, n in enumerate(graph.nodes)),
        edges=tuple(
            ModelEdge(e.id, e.source, e.target, i, e.occurrences) for i, e in enumerate(graph.edges)
        ),
    )


def config_of(value: dict[str, Any]) -> AnalyticsConfig:
    return AnalyticsConfig(
        CompletionPolicy(tuple(value["end_activities"]), tuple(value["start_activities"])),
        LifecyclePolicy(ResourcePolicy(value["resources"])),
    )


def assert_subset(expected: Any, actual: Any, where: str) -> None:
    """Every key the fixture states has exactly the stated value."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key, value in expected.items():
            assert key in actual, f"{where}.{key} missing"
            assert_subset(value, actual[key], f"{where}.{key}")
    else:
        assert actual == expected, f"{where}: expected {expected!r}, computed {actual!r}"


def run_fixture(name: str) -> list[tuple[dict[str, Any], AnalyticsResult, ModelInput]]:
    expected = json.loads((FIXTURES / name / "expected.json").read_text())
    events = load(FIXTURES / name / "events.csv")
    model = model_of(events, expected["projection"])
    runs = []
    for run in expected["runs"]:
        result = analyse(events, model, config_of(run["config"]))
        assert violations(result, model) == []
        runs.append((run, result, model))
    return runs


@pytest.mark.parametrize("name", sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()))
def test_the_engine_reproduces_the_hand_calculated_fixture(name: str) -> None:
    for run, result, model in run_fixture(name):
        canonical = result.canonical()
        where = f"{name}[{run['config']}]"
        for key in ("summary", "case_throughput", "observed_span"):
            if key in run:
                assert_subset(run[key], canonical[key], f"{where}.{key}")
        if "transitions" in run:
            label = {str(node.id): [node.activity, node.lifecycle] for node in model.nodes}
            computed = {
                (tuple(label[m["source"]]), tuple(label[m["target"]])): m["elapsed"]
                for m in canonical["transitions"]
            }
            assert len(computed) == len(run["transitions"]), f"{where}: transitions"
            for transition in run["transitions"]:
                edge = (tuple(transition["source"]), tuple(transition["target"]))
                assert computed[edge] == transition["elapsed"], f"{where}: {edge}"
        if "activities" in run:
            by_name = {metric["activity"]: metric for metric in canonical["activities"]}
            assert_subset(run["activities"], by_name, f"{where}.activities")
        if "cases" in run:
            rows = {row["case_id"]: row for row in result.cases.iter_rows(named=True)}
            assert_subset(run["cases"], rows, f"{where}.cases")
        if "executions" in run:
            statuses = dict(result.executions.group_by("status").len().iter_rows())
            reasons = dict(
                result.executions.filter(pl.col("reason").is_not_null())
                .group_by("reason")
                .len()
                .iter_rows()
            )
            stated = dict(run["executions"])
            assert reasons == stated.pop("reasons"), where
            assert {k: statuses.get(k, 0) for k in stated} == stated, where
        if "rework" in run:
            assert [list(row) for row in result.rework.iter_rows()] == run["rework"], where


def test_no_processing_time_is_made_up_without_lifecycle_data() -> None:
    """Completes alone, or no lifecycle at all: no activity gets a processing duration."""
    for name in ("linear-completed", "rework-and-ties", "outliers-and-precision"):
        for _run, result, _model in run_fixture(name):
            assert result.executions.is_empty(), name
            for metric in result.activities:
                assert not metric.processing.available
                assert metric.processing.reason == "no_start_events"
                assert metric.processing.distribution is None
                assert not metric.waiting.available
    # A start that is never completed, or a complete never started, gives no duration either.
    for _run, result, _model in run_fixture("lifecycle-gaps"):
        unpaired = result.executions.filter(pl.col("status") != "paired")
        assert unpaired.get_column("duration").null_count() == unpaired.height
        assert unpaired.get_column("waiting").null_count() == unpaired.height


def test_a_case_metric_never_counts_a_value_twice_or_drops_one() -> None:
    for name in sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()):
        for _run, result, _model in run_fixture(name):
            for metric in (result.case_throughput, result.observed_span):
                if metric.available:
                    total = metric.eligible + sum(metric.excluded.values())
                    assert total == metric.considered == result.summary["cases"]


def test_results_are_deterministic_and_their_checksum_covers_the_observations() -> None:
    events = load(FIXTURES / "lifecycle-pairs" / "events.csv")
    model = model_of(events, "activity_lifecycle")
    config = AnalyticsConfig(CompletionPolicy(("Ship",)))
    first = analyse(events, model, config)
    second = analyse(events.reverse(), model, config)  # source order does not matter
    assert first.checksum() == second.checksum()
    # Another policy is another result, with another checksum.
    other = analyse(events, model, AnalyticsConfig(CompletionPolicy(("Pack",))))
    assert other.checksum() != first.checksum()
    # An observation row changes the checksum, even if every aggregate stayed the same.
    changed = AnalyticsResult(
        first.config,
        first.model_id,
        first.model_checksum,
        first.summary,
        first.case_throughput,
        first.observed_span,
        first.transitions,
        first.activities,
        first.cases.with_columns(pl.col("first_activity").str.to_uppercase()),
        first.executions,
        first.rework,
    )
    assert changed.checksum() != first.checksum()


def test_microseconds_survive_every_step() -> None:
    (_run, result, _model) = run_fixture("outliers-and-precision")[0]
    spans = dict(result.cases.select("case_id", "span").iter_rows())
    assert spans["O1"] == 1
    assert spans["O3"] == 2_000_003
    assert spans["O4"] == 400 * 86_400 * 1_000_000
    distribution = result.case_throughput.distribution
    assert distribution is not None
    # 1,750,001.5 rounds half to even.
    assert distribution.median == 1_750_002


def test_durations_are_never_negative_even_with_records_out_of_time_order() -> None:
    base = datetime(2026, 3, 2, 8, tzinfo=UTC)
    events = pl.DataFrame(
        {
            "case_id": ["A", "A", "A"],
            "activity": ["Third", "First", "Second"],
            "lifecycle": [None, None, None],
            "timestamp": [base + timedelta(hours=2), base, base + timedelta(hours=1)],
            "source_sequence": [1, 2, 3],
            "event_id": [str(uuid.uuid4()) for _ in range(3)],
            "resource": [None, None, None],
        },
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
            "event_id": pl.String,
            "resource": pl.String,
        },
    )
    model = model_of(events, "activity")
    result = analyse(events, model, AnalyticsConfig(CompletionPolicy(("Third",))))
    assert violations(result, model) == []
    assert result.case_throughput.eligible == 1
    assert [m.elapsed.minimum for m in result.transitions] == [3_600_000_000, 3_600_000_000]


# --- the engine against the independent reference implementation (Hypothesis) -----------

from collections import Counter  # noqa: E402
from itertools import combinations_with_replacement, permutations  # noqa: E402

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from pulse.modules.analytics.engine import reference  # noqa: E402
from pulse.modules.analytics.engine.lifecycle import (  # noqa: E402
    pair_executions,
    settled_starts,
    waiting_times,
)
from pulse.modules.analytics.engine.temporal import order_events  # noqa: E402

BASE = datetime(2026, 3, 2, 8, tzinfo=UTC)
ACTIVITIES = ["A", "B", "C", "Ç"]
CASES = ["c1", "c2", "c10", "C3", "é"]
RESOURCE = st.sampled_from([None, "R1", "R2"])
EVENT = st.tuples(
    st.sampled_from(ACTIVITIES),
    st.sampled_from([None, None, "start", "complete", "complete", "suspend"]),
    st.integers(min_value=0, max_value=6),  # few instants: many ties
    RESOURCE,
)
LOG = st.lists(st.tuples(st.sampled_from(CASES), EVENT), min_size=1, max_size=40)
# A start and a complete of one activity at their case's last instant (ADR-0038): by one
# resource or two, written in either order. Added after the log, so they are often there.
TAILS = st.lists(
    st.tuples(
        st.sampled_from(CASES), st.sampled_from(ACTIVITIES), RESOURCE, RESOURCE, st.booleans()
    ),
    max_size=4,
)


def with_tails(rows: list[Any], tails: list[Any]) -> list[Any]:
    out = list(rows)
    for case, activity, started_by, completed_by, complete_first in tails:
        last = max((event[2] for c, event in out if c == case), default=6)
        pair = [
            (case, (activity, "start", last, started_by)),
            (case, (activity, "complete", last, completed_by)),
        ]
        out.extend(reversed(pair) if complete_first else pair)
    return out


def frame_of(rows: list[tuple[str, tuple[str, str | None, int, str | None]]]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "case_id": [case for case, _ in rows],
            "activity": [event[0] for _, event in rows],
            "lifecycle": [event[1] for _, event in rows],
            "timestamp": [BASE + timedelta(minutes=17 * event[2]) for _, event in rows],
            "source_sequence": list(range(1, len(rows) + 1)),
            "event_id": [str(uuid.uuid5(NAMESPACE, str(n))) for n in range(1, len(rows) + 1)],
            "resource": [event[3] for _, event in rows],
        },
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
            "event_id": pl.String,
            "resource": pl.String,
        },
    )


def reference_events(events: pl.DataFrame) -> list[reference.Event]:
    return [
        reference.Event(
            r["case_id"],
            r["activity"],
            r["lifecycle"],
            r["ts"],
            r["source_sequence"],
            r["resource"],
        )
        for r in events.with_columns(pl.col("timestamp").dt.epoch("us").alias("ts")).iter_rows(
            named=True
        )
    ]


@settings(max_examples=300, deadline=None)
@given(
    rows=LOG,
    tails=TAILS,
    projection=st.sampled_from(["activity", "activity_lifecycle"]),
    end=st.sets(st.sampled_from(ACTIVITIES), max_size=2),
    start=st.sets(st.sampled_from(["A", "B"]), max_size=1),
    resources=st.sampled_from(list(ResourcePolicy)),
)
def test_the_engine_agrees_with_the_reference_implementation(
    rows: list[Any],
    tails: list[Any],
    projection: str,
    end: set[str],
    start: set[str],
    resources: ResourcePolicy,
) -> None:
    events = frame_of(with_tails(rows, tails))
    model = model_of(events, projection)
    start = start if end else set()
    config = AnalyticsConfig(CompletionPolicy(tuple(end), tuple(start)), LifecyclePolicy(resources))
    result = analyse(events, model, config)
    assert violations(result, model) == []

    ref_events = reference_events(events)

    # Transitions: every model edge has the reference's distribution of elapsed times.
    label = {str(n.id): (n.activity, n.lifecycle) for n in model.nodes}
    expected = reference.transition_values(ref_events, projection == "activity_lifecycle")
    computed = {
        (label[str(m.source)], label[str(m.target)]): m.elapsed.canonical()
        for m in result.transitions
    }
    assert computed == {key: reference.distribution(values) for key, values in expected.items()}

    # Cases: status, span, and the two case metrics.
    statuses = reference.case_statuses(
        ref_events, set(end), set(start), use_resources=resources is ResourcePolicy.DISAMBIGUATE
    )
    rows_by_case = {r["case_id"]: r for r in result.cases.iter_rows(named=True)}
    assert {
        c: (r["status"], r["status_reason"], r["events"], r["span"])
        for c, r in rows_by_case.items()
    } == statuses
    spans = [span for _s, _r, n, span in statuses.values() if n > 1]
    assert result.observed_span.canonical()["distribution"] == reference.distribution(spans)
    if end:
        complete = [span for s, _r, n, span in statuses.values() if s == "complete" and n > 1]
        assert result.case_throughput.canonical()["distribution"] == reference.distribution(
            complete
        )
    else:
        assert not result.case_throughput.available

    # Rework and lifecycle pairing.
    assert {(c, a): n for c, a, n in result.rework.iter_rows()} == reference.rework(ref_events)
    pairs = reference.pairing(ref_events, resources is ResourcePolicy.DISAMBIGUATE)
    assert Counter(
        (r["case_id"], r["activity"], r["status"], r["duration"])
        for r in result.executions.iter_rows(named=True)
    ) == Counter(pairs)


Statuses = dict[str, tuple[str, str | None]]


def statuses_of(events: pl.DataFrame, config: AnalyticsConfig) -> Statuses:
    """Each case's status and reason, after checking ADR-0038 against the result itself:
    a complete case has no start at its last instant that its own pairing leaves open,
    ambiguous or completed at another instant. The written order is one of the orders the
    rule asks about, so this holds of it; that the others agree is for the tests to show."""
    result = analyse(events, model_of(events, "activity"), config)
    cases = {row["case_id"]: row for row in result.cases.iter_rows(named=True)}
    settled = set(
        result.executions.filter(
            (pl.col("status") == "paired") & (pl.col("start_ts") == pl.col("complete_ts"))
        )
        .get_column("start_event_id")
        .to_list()
    )
    last_starts = (
        events.with_columns(pl.col("timestamp").dt.epoch("us").alias("ts"))
        .filter(pl.col("lifecycle") == "start")
        .join(result.cases.select("case_id", "last_ts"), on="case_id")
        .filter(pl.col("ts") == pl.col("last_ts"))
    )
    for row in last_starts.iter_rows(named=True):
        if cases[row["case_id"]]["status"] == "complete":
            assert row["event_id"] in settled, row
    return {case: (row["status"], row["status_reason"]) for case, row in cases.items()}


@settings(max_examples=300, deadline=None)
@given(
    rows=LOG,
    tails=TAILS,
    end=st.sets(st.sampled_from(ACTIVITIES), min_size=1, max_size=2),
    start=st.sets(st.sampled_from(["A", "B"]), max_size=1),
    shuffle=st.randoms(use_true_random=False),
)
def test_case_status_at_the_last_instant_is_the_same_in_any_source_order(
    rows: list[Any], tails: list[Any], end: set[str], start: set[str], shuffle: Any
) -> None:
    """ADR-0038 under both resource policies, with the events written in another order.

    Canonical order sorts by case and time, so reordering the rows only reorders events
    that share an instant of their case: their source order is all that changes. Engine
    and reference agree on both orders, and the statuses are the same for both, under both
    policies.
    """
    logged = with_tails(rows, tails)
    events, reordered = frame_of(logged), frame_of(shuffle.sample(logged, len(logged)))
    for resources in ResourcePolicy:
        config = AnalyticsConfig(
            CompletionPolicy(tuple(end), tuple(start)), LifecyclePolicy(resources)
        )
        use_resources = resources is ResourcePolicy.DISAMBIGUATE
        found: dict[str, Statuses] = {}
        for label, frame in (("written", events), ("reordered", reordered)):
            statuses = statuses_of(frame, config)
            expected = reference.case_statuses(
                reference_events(frame), end, start, use_resources=use_resources
            )
            assert statuses == {c: (s, r) for c, (s, r, _n, _span) in expected.items()}, label
            found[label] = statuses
        assert found["reordered"] == found["written"], resources


def test_a_start_that_only_some_orders_pair_leaves_the_case_undetermined_in_each_order() -> None:
    """ADR-0038, examples E11 and E12: the log did not record which complete came first.

    At one instant: a start of the end activity by R1 and two completes, by R2 and by R1.
    ADR-0029 closes with the complete written first. Written R2 first, the start and that
    complete differ in resource (ambiguous); written R1 first, the start pairs there. The
    orders disagree, so the start stays a candidate however they were written: undetermined.
    Under ``ignore`` both orders pair the start: complete.
    """
    opened = ("x", ("Open", "complete", 0, "R1"))
    started = ("x", ("A", "start", 1, "R1"))
    by_r1, by_r2 = ("x", ("A", "complete", 1, "R1")), ("x", ("A", "complete", 1, "R2"))
    r2_first = frame_of([opened, started, by_r2, by_r1])
    r1_first = frame_of([opened, started, by_r1, by_r2])
    disambiguate = AnalyticsConfig(CompletionPolicy(("A",)))
    ignore = AnalyticsConfig(CompletionPolicy(("A",)), LifecyclePolicy(ResourcePolicy.IGNORE))
    for frame in (r2_first, r1_first):
        assert statuses_of(frame, disambiguate) == {"x": ("undetermined", "tied_last_events")}
        assert statuses_of(frame, ignore) == {"x": ("complete", None)}
        for config, use_resources in ((disambiguate, True), (ignore, False)):
            expected = reference.case_statuses(
                reference_events(frame), {"A"}, set(), use_resources=use_resources
            )
            assert statuses_of(frame, config) == {c: v[:2] for c, v in expected.items()}


def test_two_end_activities_at_one_last_instant_are_settled_each_by_its_own_events() -> None:
    """ADR-0038 with two end activities, Close and Archive, at the same last instant.

    The completes of one activity must not count for the other's start. Case one: Close is
    started by R1 and completed twice by R1, Archive started and completed by R2: every order
    pairs both starts, so the case is complete under both policies. Case two: Archive is
    completed by R2 and by R1, so its start by R2 pairs in only some orders: undetermined
    under ``disambiguate``, complete under ``ignore``.
    """
    opened = ("Open", "complete", 0, "R1")
    close = [
        ("Close", "start", 1, "R1"),
        ("Close", "complete", 1, "R1"),
        ("Close", "complete", 1, "R1"),
    ]
    archive = [("Archive", "start", 1, "R2"), ("Archive", "complete", 1, "R2")]
    unsettled = [*archive, ("Archive", "complete", 1, "R1")]
    ends = {"Close", "Archive"}
    disambiguate = AnalyticsConfig(CompletionPolicy(("Close", "Archive")))
    ignore = AnalyticsConfig(
        CompletionPolicy(("Close", "Archive")), LifecyclePolicy(ResourcePolicy.IGNORE)
    )
    for last, disambiguated in (
        (close + archive, ("complete", None)),
        (close + unsettled, ("undetermined", "tied_last_events")),
    ):
        orders = list(permutations(last))
        assert len(orders) > 1
        for instant in orders[:: len(orders) // 120]:  # 120 of the written orders, spread out
            frame = frame_of([("x", opened), *(("x", event) for event in instant)])
            for config, use_resources, expected_status in (
                (disambiguate, True, disambiguated),
                (ignore, False, ("complete", None)),
            ):
                expected = reference.case_statuses(
                    reference_events(frame), ends, set(), use_resources=use_resources
                )
                assert statuses_of(frame, config) == {"x": expected_status}, instant
                assert {c: v[:2] for c, v in expected.items()} == {"x": expected_status}, instant


def statuses_by_the_written_order(
    events: pl.DataFrame, result: AnalyticsResult, end: str
) -> Statuses:
    """The end check if the pairing of the one written order decided it: the oracle for what
    a single order says, read from the result's executions rows. A start leaves the
    candidates when its row pairs it with a complete at the same instant."""
    paired_at_once = {
        row["start_event_id"]
        for row in result.executions.iter_rows(named=True)
        if row["status"] == "paired" and row["start_ts"] == row["complete_ts"]
    }
    traces: dict[str, list[dict[str, Any]]] = {}
    for row in events.iter_rows(named=True):
        traces.setdefault(row["case_id"], []).append(row)
    out: Statuses = {}
    for case, trace in traces.items():
        last = max(row["timestamp"] for row in trace)
        ending = [
            row["activity"] == end and row["lifecycle"] in {None, "complete"}
            for row in trace
            if row["timestamp"] == last and row["event_id"] not in paired_at_once
        ]
        if not any(ending):
            out[case] = ("open", None)
        elif all(ending):
            out[case] = ("complete", None)
        else:
            out[case] = ("undetermined", "tied_last_events")
    return out


def assert_executions_are_the_pairing(
    events: pl.DataFrame, result: AnalyticsResult, resources: ResourcePolicy
) -> None:
    """The completeness rule reads the pairing and never changes a row of it (ADR-0029)."""
    ordered = order_events(events)
    paired = waiting_times(ordered, pair_executions(ordered, resources))
    assert result.executions.equals(paired.select(result.executions.columns))


def last_instants() -> list[list[list[tuple[str, tuple[str, str | None, int, str | None]]]]]:
    """Per combination of what one end activity can have at its case's last instant, the
    case written in every order of that instant's events. Events of one kind and resource
    are interchangeable, so an order that only swaps those is the same order."""

    def up_to(most: int, lifecycle: str, instant: int) -> list[tuple[Any, ...]]:
        return [
            tuple(("A", lifecycle, instant, resource) for resource in chosen)
            for size in range(most + 1)
            for chosen in combinations_with_replacement(("R1", "R2", None), size)
        ]

    combinations = [
        (earlier, starts + completes)
        for earlier in up_to(2, "start", 0)
        for starts in up_to(2, "start", 1)
        for completes in up_to(3, "complete", 1)
        if starts + completes
    ]
    return [
        [
            [(f"{number}/{index}", event) for event in (*earlier, *order)]
            for index, order in enumerate(dict.fromkeys(permutations(instant)))
        ]
        for number, (earlier, instant) in enumerate(combinations)
    ]


@pytest.mark.parametrize(
    ("resources", "depending_on_the_order"),
    [(ResourcePolicy.DISAMBIGUATE, 128), (ResourcePolicy.IGNORE, 0)],
)
def test_every_order_of_the_last_instant_gives_the_one_status_the_orders_agree_on(
    resources: ResourcePolicy, depending_on_the_order: int
) -> None:
    """ADR-0038, exhaustively: 0 to 2 executions open from earlier, 0 to 2 starts and 0 to
    3 completes at the last instant, each by R1, R2 or no resource. 1,990 combinations in
    34,710 orders, each order a case of one log.

    Where every order's own pairing gives one status, the case has that status (what the
    log settles is kept); where they differ, it is undetermined. The starts the engine
    removes are those every order pairs there, also where a second start, left open,
    keeps the case undetermined and the status alone would not tell.
    """
    written = last_instants()
    assert (len(written), sum(len(orders) for orders in written)) == (1_990, 34_710)
    events = frame_of([row for orders in written for case in orders for row in case])
    model = model_of(events, "activity")
    result = analyse(
        events, model, AnalyticsConfig(CompletionPolicy(("A",)), LifecyclePolicy(resources))
    )
    assert violations(result, model) == []
    assert_executions_are_the_pairing(events, result, resources)

    statuses = {
        row["case_id"]: (row["status"], row["status_reason"])
        for row in result.cases.iter_rows(named=True)
    }
    by_reference = reference.case_statuses(
        reference_events(events), {"A"}, set(), use_resources=resources is not ResourcePolicy.IGNORE
    )
    by_one_order = statuses_by_the_written_order(events, result, "A")
    # Starts by their resource, which names them here: two starts of one resource overlap
    # and never pair.
    rows = pair_executions(order_events(events), resources)
    removed_positions = set(settled_starts(rows, resources).get_column("position"))
    paired_there: dict[str, set[str | None]] = {}
    removed: dict[str, set[str | None]] = {}
    for row in rows.filter(pl.col("start_ts") == pl.col("complete_ts")).iter_rows(named=True):
        paired_there.setdefault(row["case_id"], set()).add(row["start_resource"])
        if row["start_position"] in removed_positions:
            removed.setdefault(row["case_id"], set()).add(row["start_resource"])
    disagreeing = 0
    for orders in written:
        cases = [case[0][0] for case in orders]
        found = {statuses[case] for case in cases}
        assert len(found) == 1, orders[0]  # one status, whatever the order
        assert found == {by_reference[case][:2] for case in cases}, orders[0]
        singly = {by_one_order[case] for case in cases}
        disagreeing += len(singly) > 1
        agreed = singly if len(singly) == 1 else {("undetermined", "tied_last_events")}
        assert found == agreed, orders[0]
        in_every_order = set.intersection(*(paired_there.get(case, set()) for case in cases))
        assert all(removed.get(case, set()) == in_every_order for case in cases), orders[0]
    assert disagreeing == depending_on_the_order


@pytest.mark.parametrize(
    "name",
    sorted(
        path.parent.relative_to(FIXTURES.parent).as_posix()
        for path in FIXTURES.parent.rglob("events.csv")
    ),
)
def test_no_committed_dataset_but_tie_order_has_a_status_that_one_order_decided(name: str) -> None:
    """The statuses ADR-0038's rule of every order changes, against the rule that followed
    the written order: with each activity in turn as the end activity, under both policies."""
    events = load(FIXTURES.parent / name / "events.csv")
    model = model_of(events, "activity")
    changed = set()
    for resources in ResourcePolicy:
        for end in sorted(events.get_column("activity").unique()):
            config = AnalyticsConfig(CompletionPolicy((end,)), LifecyclePolicy(resources))
            result = analyse(events, model, config)
            assert_executions_are_the_pairing(events, result, resources)
            by_one_order = statuses_by_the_written_order(events, result, end)
            changed |= {
                (resources.value, end, row["case_id"], by_one_order[row["case_id"]][0])
                for row in result.cases.iter_rows(named=True)
                if (row["status"], row["status_reason"]) != by_one_order[row["case_id"]]
            }
    expected = (
        {("disambiguate", "Close", case, "complete") for case in ("E12", "E13", "E16", "E17")}
        if name == "analytics-fixtures/tie-order"
        else set()
    )
    assert changed == expected


def test_the_rule_names_a_new_result_and_old_configurations_still_read() -> None:
    """ADR-0038 under ADR-0030: version 1.1.0, the rule in the identity, a new cache key."""
    from pulse.modules.analytics.engine.config import (  # noqa: PLC0415
        ALGORITHM_VERSION,
        RESULT_SCHEMA_VERSION,
        TEMPORAL_POLICY,
    )
    from pulse.modules.analytics.identity import cache_key  # noqa: PLC0415

    assert ALGORITHM_VERSION == "1.1.0"
    assert RESULT_SCHEMA_VERSION == 1
    config = AnalyticsConfig(CompletionPolicy(("Close",), ("Open",)))
    rule = "a start that every order of its instant pairs with a complete there cannot be last"
    assert TEMPORAL_POLICY["last_instant_tie"] == rule
    assert config.normalized()["temporal"]["last_instant_tie"] == rule
    model_id = uuid.uuid5(NAMESPACE, "model")
    old = cache_key("fingerprint", model_id, "checksum", config, algorithm_version="1.0.0")
    new = cache_key("fingerprint", model_id, "checksum", config)
    assert old != new
    # A configuration stored by 1.0.0 (no last_instant_tie) reads as the same settings.
    stored = config.normalized()
    stored["temporal"] = {k: v for k, v in stored["temporal"].items() if k != "last_instant_tie"}
    assert AnalyticsConfig.from_normalized(stored) == config


@settings(max_examples=300, deadline=None)
@given(st.lists(st.integers(min_value=0, max_value=10**15), min_size=1, max_size=60))
def test_statistics_agree_with_exact_fraction_arithmetic(values: list[int]) -> None:
    from pulse.modules.analytics.engine.statistics import distribution_of  # noqa: PLC0415

    computed = distribution_of(pl.Series(values, dtype=pl.Int64))
    assert computed is not None
    assert computed.canonical() == reference.distribution(values)


def test_large_totals_do_not_overflow() -> None:
    from pulse.modules.analytics.engine.statistics import distribution_of  # noqa: PLC0415

    values = [9 * 10**18 // 4] * 8  # each fits in 64 bits; their sum does not
    computed = distribution_of(pl.Series(values, dtype=pl.Int64))
    assert computed is not None
    assert computed.total == sum(values) > 2**63
    assert computed.mean == values[0]


# --- the engine against the simulation's own ground truth ----------------------------------

from pulse.synthetic.generator import (  # noqa: E402
    generate,
    observe_until,
    temporal_truth,
    to_csv,
)

SYNTHETIC = FIXTURES.parent


def _check_against_truth(events: pl.DataFrame, truth: dict[str, Any]) -> AnalyticsResult:
    model = model_of(events, "activity_lifecycle")
    result = analyse(
        events, model, AnalyticsConfig(CompletionPolicy(tuple(truth["end_activities"])))
    )
    assert violations(result, model) == []
    cases = {row["case_id"]: row for row in result.cases.iter_rows(named=True)}
    assert set(cases) == set(truth["cases"])
    for case_id, known in truth["cases"].items():
        row = cases[case_id]
        assert row["span"] == known["span_us"], case_id
        assert (row["status"] == "complete") is known["finished"], case_id
        repeated = {a: n for a, n in known["executed"].items() if n > 1}
        assert row["rework_executions"] == sum(n - 1 for n in repeated.values()), case_id
    finished = [k["span_us"] for k in truth["cases"].values() if k["finished"]]
    assert result.case_throughput.canonical()["distribution"] == reference.distribution(finished)
    # Each execution the simulation ran is found, paired, with its true duration.
    found = Counter(
        (r["case_id"], r["activity"], r["duration"])
        for r in result.executions.filter(pl.col("status") == "paired").iter_rows(named=True)
    )
    known_executions = Counter(
        (case_id, x["activity"], x["duration_us"])
        for case_id, k in truth["cases"].items()
        for x in k["executions"]
    )
    assert found == known_executions
    return result


@pytest.mark.parametrize("name", ["itsm-small", "o2c-small", "onboarding-small"])
def test_the_engine_recovers_each_scenarios_ground_truth(name: str) -> None:
    truth = json.loads((SYNTHETIC / name / "temporal-truth.json").read_text())
    result = _check_against_truth(load(SYNTHETIC / name / "events.csv"), truth)
    if name == "o2c-small":  # the scenario with lifecycle: every start was completed
        assert result.summary["lifecycle"]["paired"] > 0
        assert result.summary["lifecycle"]["missing_start"] == 0
        assert result.summary["lifecycle"]["ambiguous"] == 0


def test_cases_cut_by_the_extraction_are_open_and_left_out_of_throughput(tmp_path: Path) -> None:
    log = generate("itsm", 300, seed=20261215)
    horizon = max(t.started for t in log.truths) - timedelta(days=1)
    cut = observe_until(log, horizon)
    assert any(not t.finished for t in cut.truths)
    assert any(t.finished for t in cut.truths)
    path = tmp_path / "events.csv"
    path.write_bytes(to_csv(cut))
    result = _check_against_truth(load(path), temporal_truth(cut))
    unfinished = sum(1 for t in cut.truths if not t.finished)
    assert result.summary["completeness"]["open"] == unfinished
    assert result.case_throughput.excluded["open"] == unfinished


def test_each_invariant_catches_the_corruption_it_guards() -> None:
    """The checks run before publication (ADR-0030) report each kind of inconsistency."""
    from dataclasses import replace  # noqa: PLC0415

    (_run, result, model) = run_fixture("lifecycle-pairs")[0]
    assert violations(result, model) == []

    def problems(**changes: Any) -> list[str]:
        return violations(replace(result, **changes), model)

    summary = result.summary
    assert problems(summary={**summary, "events": summary["events"] + 1})
    assert problems(summary={**summary, "adjacent_pairs": summary["adjacent_pairs"] - 1})
    assert problems(summary={**summary, "completeness": {**summary["completeness"], "open": 1}})
    lifecycle = {**summary["lifecycle"], "paired": summary["lifecycle"]["paired"] + 1}
    assert any(
        "lifecycle events" in p for p in problems(summary={**summary, "lifecycle": lifecycle})
    )
    assert any(
        "negative span" in p
        for p in problems(cases=result.cases.with_columns(pl.lit(-1).alias("span")))
    )
    broken = result.executions.with_columns(pl.lit(None, dtype=pl.Int64).alias("duration"))
    assert any("without a duration" in p for p in problems(executions=broken))
    negative = result.executions.with_columns(pl.lit(-5).alias("waiting"))
    assert any("negative waiting" in p for p in problems(executions=negative))
    throughput = replace(result.case_throughput, eligible=result.case_throughput.eligible + 1)
    assert any("eligible and excluded" in p for p in problems(case_throughput=throughput))
    pick = next(a for a in result.activities if a.activity == "Pick")
    bad = replace(
        pick, processing=replace(pick.processing, considered=pick.processing.considered + 1)
    )
    activities = tuple(bad if a is pick else a for a in result.activities)
    assert any("processing counts" in p for p in problems(activities=activities))
    first = result.transitions[0]
    elapsed = replace(first.elapsed, minimum=-1)
    transitions = (replace(first, elapsed=elapsed), *result.transitions[1:])
    assert any("negative elapsed" in p for p in problems(transitions=transitions))
