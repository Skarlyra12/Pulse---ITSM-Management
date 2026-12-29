"""The engines of the organization module against the independent reference (Phase 07, T6).

Both read the same events: every fixture of T1, random small logs with fixed seeds and the
three clean committed logs. The reference was written before the engine was opened. A
disagreement is a finding: neither side is changed to make the other right.
"""

from collections.abc import Sequence
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

import organization_reference as reference
import polars as pl
import pytest
from test_organization_reference import (
    CLASS_COUNTS,
    CLEAN_LOGS,
    CLOCKS,
    END_AT_START_EXPECTED,
    EXAMPLE_RULES,
    NETWORKS,
    ORGANIZATION,
    ORGANIZATION_FIXTURES,
    P1_WITHIN_AN_HOUR,
    RANDOM_RULES,
    SEEDS,
    SIZES,
    SLA,
    SLA_FIXTURES,
    clean_log,
    end_at_start_events,
    expected_of,
    organization_log,
    random_log,
    rows_without_instants,
)

from pulse.modules.organization import engine

# The initial values of ADR-0050 and ADR-0049.
NETWORK_LIMITS = engine.NetworkLimits(max_resources=5_000, max_pairs=100_000)
RULE_LIMITS = engine.RuleLimits(max_bytes=16_384, max_field_length=4_096)

RULE_FIXTURES = sorted(p.parent.name for p in SLA.glob("rules/*/expected.json"))

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def nothing() -> None:
    """No lease to renew."""


def common_frame(events: Sequence[reference.Event]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "case_id": [event.case_id for event in events],
            "activity": [event.activity for event in events],
            "lifecycle": [event.lifecycle for event in events],
            "timestamp": [_EPOCH + timedelta(microseconds=event.time_us) for event in events],
            "source_sequence": [event.record for event in events],
        },
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
        },
    )


def assert_same_analysis(events: Sequence[reference.Event]) -> engine.Network:
    """Every total and every row of the four tables, and the engine's two bounds around the
    least and the most handovers of any order."""
    wanted = reference.analyse(events)
    frame = common_frame(events).with_columns(
        pl.Series("resource", [event.resource for event in events], dtype=pl.String)
    )

    got = engine.analyse(frame, NETWORK_LIMITS, nothing)

    assert asdict(got.totals) == wanted.totals
    assert got.resources.to_dicts() == wanted.resources
    assert got.pairs.to_dicts() == wanted.pairs
    assert got.cases.to_dicts() == [
        {name: row[name] for name in engine.NETWORK_CASE_SCHEMA} for row in wanted.cases
    ]
    assert got.handovers.to_dicts() == wanted.handovers
    least = sum(low for low, _ in wanted.least_and_most.values())
    most = sum(high for _, high in wanted.least_and_most.values())
    assert got.totals.handovers_at_least <= least
    assert most <= got.totals.handovers_at_most
    assert engine.network_violations(got, events=len(events), cases=len(wanted.cases)) == []
    return got


def assert_same_evaluation(events: Sequence[reference.Event], body: bytes) -> engine.Evaluation:
    """Every total and every case row. The columns of the conditions follow the order of the
    canonical document (ADR-0050), which is that of the engine's rule."""
    rule = engine.read_rule(body, RULE_LIMITS)
    wanted = reference.evaluate(events, reference.rule_of(body))
    columns: list[pl.Series] = []
    for index, condition in enumerate(rule.conditions):
        name = condition.attribute
        texts = [event.attributes.get(name) for event in events]
        recorded = [name in event.attributes for event in events]
        columns.append(pl.Series(f"value_{index}", texts, dtype=pl.String))
        columns.append(pl.Series(f"recorded_{index}", recorded, dtype=pl.Boolean))

    got = engine.evaluate(common_frame(events).with_columns(columns), rule, nothing)

    assert asdict(got.totals) == wanted.totals
    assert got.cases.to_dicts() == wanted.cases
    assert engine.evaluation_violations(got, events=len(events), cases=len(wanted.cases)) == []
    return got


# --- every fixture -------------------------------------------------------------------------------


@pytest.mark.parametrize("name", ORGANIZATION_FIXTURES)
def test_an_organisational_fixture(name: str) -> None:
    expected = expected_of(ORGANIZATION / name / "expected.json")

    got = assert_same_analysis(organization_log(name))

    assert asdict(got.totals) == expected["totals"]
    assert got.resources.to_dicts() == expected["resources"]
    assert got.handovers.to_dicts() == [
        {column: row[column] for column in engine.HANDOVER_SCHEMA} for row in expected["handovers"]
    ]


@pytest.mark.parametrize("name", SLA_FIXTURES)
def test_an_sla_fixture(name: str) -> None:
    expected = expected_of(SLA / name / "expected.json")
    events = reference.read_log(SLA / name / expected["events_file"])

    for evaluation in expected["evaluations"]:
        body = (SLA / name / evaluation["rule_file"]).read_bytes()
        got = assert_same_evaluation(events, body)

        assert asdict(got.totals) == evaluation["totals"]
        assert rows_without_instants(got.cases.to_dicts()) == evaluation["cases"]


@pytest.mark.parametrize("name", RULE_FIXTURES)
def test_a_rule_fixture(name: str) -> None:
    folder = SLA / "rules" / name
    expected = expected_of(folder / "expected.json")
    limits = engine.RuleLimits(**expected["limits"])

    if "refused" in expected:
        with pytest.raises(engine.RuleRefused) as refused:
            engine.read_rule((folder / "rule.json").read_bytes(), limits)
        answer = refused.value
        assert {
            "rule": answer.rule,
            "limit": answer.limit,
            "count": answer.count,
            "position": answer.position,
        } == expected["refused"]
        return
    accepted = expected["accepted"]
    for path in sorted(folder.glob("rule*.json")):
        body = path.read_bytes()
        rule = engine.read_rule(body, limits)
        assert rule.canonical == reference.canonical_document(body)
        if "document" in accepted:
            assert rule.canonical.decode("utf-8") == accepted["document"]
        assert len(rule.conditions) == accepted["conditions"]
        assert rule.within_seconds == accepted["within_seconds"]
        assert engine.read_canonical(rule.canonical, rule.name) == rule


def test_an_end_at_the_start_instant_is_marked_by_the_engine() -> None:
    got = assert_same_evaluation(end_at_start_events(), P1_WITHIN_AN_HOUR)

    assert [
        (
            row["case_id"],
            row["verdict"],
            row["detail"],
            row["start_record"],
            row["end_at_start_instant"],
        )
        for row in got.cases.to_dicts()
    ] == END_AT_START_EXPECTED


# --- random small logs ---------------------------------------------------------------------------


def test_the_analysis_of_the_random_logs() -> None:
    for seed in SEEDS:
        assert_same_analysis(random_log(seed))


@pytest.mark.parametrize("body", RANDOM_RULES, ids=["every-case", "one-condition", "two"])
def test_the_evaluation_of_the_random_logs(body: bytes) -> None:
    for seed in SEEDS:
        assert_same_evaluation(random_log(seed), body)


# --- the three clean committed logs --------------------------------------------------------------


@pytest.mark.parametrize("name", CLEAN_LOGS)
@pytest.mark.parametrize("clock", CLOCKS)
def test_a_clean_log_at_a_clock(name: str, clock: str) -> None:
    events = clean_log(name, clock)

    got = assert_same_analysis(events)

    assert (
        got.totals.handovers,
        got.totals.same_resource,
        got.totals.resource_not_recorded,
        got.totals.order_not_recorded,
    ) == CLASS_COUNTS[clock][CLEAN_LOGS.index(name)]
    assert_same_evaluation(events, EXAMPLE_RULES[name][0])


@pytest.mark.parametrize("name", CLEAN_LOGS)
def test_the_figures_of_a_clean_log(name: str) -> None:
    events = clean_log(name)
    body, counts = EXAMPLE_RULES[name]

    network = assert_same_analysis(events)
    evaluation = assert_same_evaluation(events, body)

    totals = network.totals
    assert (
        totals.events,
        totals.steps,
        totals.cases,
        totals.resources,
        totals.steps - totals.attributed_steps,
        network.cases.get_column("resources").list.len().max(),
    ) == SIZES[name]
    assert (
        totals.handover_pairs,
        totals.pairs,
        totals.cases_returning,
        totals.cases_return_order_not_recorded,
        totals.cases_not_returning,
    ) == NETWORKS[name]
    applies = evaluation.totals.applicable
    assert (applies, evaluation.totals.met, evaluation.totals.breached) == counts
    assert evaluation.totals.changed_applicable == 0
    assert evaluation.totals.changed_not_applicable == 0
