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

from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

from pulse.modules.analytics.engine import reference  # noqa: E402

BASE = datetime(2026, 3, 2, 8, tzinfo=UTC)
EVENT = st.tuples(
    st.sampled_from(["A", "B", "C", "Ç"]),
    st.sampled_from([None, None, "start", "complete", "complete", "suspend"]),
    st.integers(min_value=0, max_value=6),  # few instants: many ties
    st.sampled_from([None, "R1", "R2"]),
)
LOG = st.lists(
    st.tuples(st.sampled_from(["c1", "c2", "c10", "C3", "é"]), EVENT), min_size=1, max_size=40
)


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


@settings(max_examples=300, deadline=None)
@given(
    rows=LOG,
    projection=st.sampled_from(["activity", "activity_lifecycle"]),
    end=st.sets(st.sampled_from(["A", "B", "C", "Ç"]), max_size=2),
    start=st.sets(st.sampled_from(["A", "B"]), max_size=1),
    resources=st.sampled_from(list(ResourcePolicy)),
)
def test_the_engine_agrees_with_the_reference_implementation(
    rows: list[Any], projection: str, end: set[str], start: set[str], resources: ResourcePolicy
) -> None:
    events = frame_of(rows)
    model = model_of(events, projection)
    start = start if end else set()
    config = AnalyticsConfig(CompletionPolicy(tuple(end), tuple(start)), LifecyclePolicy(resources))
    result = analyse(events, model, config)
    assert violations(result, model) == []

    ref_events = [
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

    # Transitions: every model edge has the reference's distribution of elapsed times.
    label = {str(n.id): (n.activity, n.lifecycle) for n in model.nodes}
    expected = reference.transition_values(ref_events, projection == "activity_lifecycle")
    computed = {
        (label[str(m.source)], label[str(m.target)]): m.elapsed.canonical()
        for m in result.transitions
    }
    assert computed == {key: reference.distribution(values) for key, values in expected.items()}

    # Cases: status, span, and the two case metrics.
    statuses = reference.case_statuses(ref_events, set(end), set(start))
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
