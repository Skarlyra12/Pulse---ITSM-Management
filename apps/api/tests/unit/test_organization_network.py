"""The organisational analysis against the hand-written fixtures, its limits, its determinism and
its invariants (ADR-0047, ADR-0050).

Expected values are worked out by hand from the records: those of the fixtures by their author,
those written here in the comment beside them. The counts of the committed logs at three clocks
are those of the saved measurements of the design package, which this engine had no part in.
"""

import csv
import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, fields, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from pulse.modules.organization.engine import (
    HANDOVER_SCHEMA,
    NETWORK_CASE_SCHEMA,
    PAIR_SCHEMA,
    RESOURCE_SCHEMA,
    Network,
    NetworkLimits,
    NetworkTotals,
    TooManyResourcePairs,
    TooManyResources,
    analyse,
    network_violations,
)
from pulse.modules.organization.engine import events as events_module
from pulse.modules.organization.engine import network as network_module

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FIXTURES = SYNTHETIC / "organization-fixtures"
START = datetime(2026, 4, 6, 9, 0, tzinfo=UTC)

# The initial values of ADR-0050.
LIMITS = NetworkLimits(max_resources=5_000, max_pairs=100_000)

LOGS = [
    "common-cases",
    "lifecycle",
    "missing-resource",
    "numbering",
    "one-instant",
    "possible-returns",
    "range-of-handovers",
    "returns",
    "tiny",
    "written-out-of-order",
]

# case, activity, lifecycle, timestamp, resource; the source position is the place in the list
Event = tuple[str, str, str | None, datetime, str | None]


def frame(events: list[Event]) -> pl.DataFrame:
    """The events with the columns that the engine's interface names."""
    return pl.DataFrame(
        [(*event, position) for position, event in enumerate(events, start=1)],
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "resource": pl.String,
            "source_sequence": pl.Int64,
        },
        orient="row",
    )


def read(path: Path) -> list[Event]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            (
                row["case_id"],
                row["activity"],
                row["lifecycle"] or None,
                datetime.fromisoformat(row["timestamp"]).astimezone(UTC),
                row["resource"] or None,
            )
            for row in csv.DictReader(handle)
        ]


def written(case: str, *instants: str) -> list[Event]:
    """A case with these instants an hour apart, each a list of one-word resources. A dash is a
    step without a resource."""
    return [
        (case, "Work", None, START + timedelta(hours=hour), None if name == "-" else name)
        for hour, instant in enumerate(instants)
        for name in instant.split()
    ]


def nothing() -> None:
    """No lease to renew."""


def checked(events: list[Event], limits: NetworkLimits = LIMITS) -> Network:
    """The analysis, after its invariants held, also against the events' own counts."""
    network = analyse(frame(events), limits, nothing)
    cases = len({event[0] for event in events})
    assert network_violations(network, events=len(events), cases=cases) == []
    return network


def names_of(network: Network) -> dict[int, str]:
    return {number: name for number, name, *_ in network.resources.iter_rows()}


def without_reasons(value: Any) -> Any:
    """An expectation without the ``why`` that its author wrote beside each value."""
    if isinstance(value, dict):
        return {name: without_reasons(item) for name, item in value.items() if name != "why"}
    if isinstance(value, list):
        return [without_reasons(item) for item in value]
    return value


def expected_of(name: str) -> dict[str, Any]:
    text = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = without_reasons(json.loads(text))
    return expected


def fixture_events(name: str) -> list[Event]:
    return read(FIXTURES / name / expected_of(name)["events_file"])


# --- the hand-written fixtures -------------------------------------------------------------


def test_every_fixture_is_read_by_the_tests_below() -> None:
    assert sorted(folder.name for folder in FIXTURES.iterdir() if folder.is_dir()) == LOGS


@pytest.mark.parametrize("name", LOGS)
def test_a_fixture_has_its_totals_and_bounds(name: str) -> None:
    expected = expected_of(name)
    totals = checked(fixture_events(name)).totals

    assert asdict(totals) == expected["totals"]
    assert expected["bounds"] == {
        "at_least": totals.handovers_at_least,
        "at_most": totals.handovers_at_most,
    }


@pytest.mark.parametrize("name", LOGS)
def test_a_fixture_has_its_resources_pairs_and_handovers(name: str) -> None:
    expected = expected_of(name)
    network = checked(fixture_events(name))

    assert network.resources.to_dicts() == expected["resources"]
    assert network.pairs.to_dicts() == expected["pairs"]
    assert network.handovers.to_dicts() == expected["handovers"]


@pytest.mark.parametrize("name", LOGS)
def test_a_fixture_has_its_cases(name: str) -> None:
    expected = expected_of(name)
    cases = checked(fixture_events(name)).cases

    wanted = [{column: row[column] for column in NETWORK_CASE_SCHEMA} for row in expected["cases"]]
    assert cases.to_dicts() == wanted
    columns = network_module.CLASS_COLUMNS
    for row, case in zip(cases.to_dicts(), expected["cases"], strict=True):
        classes = [pair["class"] for pair in case["neighbouring"]]
        assert {name: classes.count(name) for name in columns} == {
            name: row[column] for name, column in columns.items()
        }
        assert row["other_events"] == len(case["other_event_records"])
    for name_of_class, holding in expected["cases_of_class"].items():
        having = cases.filter(pl.col(columns[name_of_class]) > 0)
        assert having.get_column("case_id").to_list() == holding


def test_itsm_tiny_has_the_counts_of_the_record() -> None:
    # ADR-0047: 5 handovers, 7 pairs with the same resource, 8 with a resource not recorded and
    # 0 with an order not recorded; and Service Desk L1 works with Network Ops in 2 cases.
    network = checked(read(SYNTHETIC / "itsm-tiny" / "events.csv"))
    totals = network.totals

    assert (totals.handovers, totals.same_resource) == (5, 7)
    assert (totals.resource_not_recorded, totals.order_not_recorded) == (8, 0)
    names = names_of(network)
    assert {(names[a], names[b]): cases for a, b, *_, cases in network.pairs.iter_rows()} == {
        ("Service Desk L1", "Network Ops"): 2,
        ("Service Desk L1", "Database Team"): 1,
        ("Service Desk L1", "Workplace Support"): 1,
        ("Service Desk L1", "Identity & Access"): 1,
        ("Network Ops", "Database Team"): 1,
    }


# --- the examples of the record ------------------------------------------------------------


@pytest.mark.parametrize(
    ("instants", "counts"),
    [
        # Handovers, the same resource, a resource not recorded, an order not recorded.
        (["A", "B"], (1, 0, 0, 0)),
        (["A A", "B"], (1, 1, 0, 0)),
        (["A", "-", "B"], (0, 0, 2, 0)),
        (["A", "A B"], (0, 0, 0, 2)),
        (["A", "A B", "A"], (0, 0, 0, 3)),
        (["- -", "-"], (0, 0, 2, 0)),
        (["A -", "A"], (0, 0, 0, 2)),
        (["A"], (0, 0, 0, 0)),
    ],
)
def test_the_classes_of_neighbouring_pairs(
    instants: list[str], counts: tuple[int, int, int, int]
) -> None:
    totals = checked(written("C", *instants)).totals

    assert counts == (
        totals.handovers,
        totals.same_resource,
        totals.resource_not_recorded,
        totals.order_not_recorded,
    )


@pytest.mark.parametrize(
    ("instants", "returns", "returned_to", "may_return_to"),
    [
        (["A", "B", "A"], "returns", ["A"], []),
        (["A", "B", "C", "A"], "returns", ["A"], []),
        (["A", "-", "A"], "none", [], []),
        (["A B", "A"], "order_not_recorded", [], ["A"]),
        (["A B", "A B"], "order_not_recorded", [], ["A", "B"]),
        (["A", "B", "A", "B"], "returns", ["A", "B"], []),
        # Three instants, and the other resource only at the first or the last of them.
        (["A B", "A", "A"], "order_not_recorded", [], ["A"]),
        (["A", "A", "A B"], "order_not_recorded", [], ["A"]),
        # Strictly between, beside another step of A at the same instant.
        (["A", "A B", "A"], "returns", ["A"], []),
        # Two steps of A in one instant, with and without another resource beside them.
        (["A A B"], "order_not_recorded", [], ["A"]),
        (["A A -"], "none", [], []),
        # The other resource before the first A and after the last.
        (["B", "A", "A", "C"], "none", [], []),
        (["-"], "no_resource", [], []),
    ],
)
def test_the_returns_of_a_case(
    instants: list[str], returns: str, returned_to: list[str], may_return_to: list[str]
) -> None:
    network = checked(written("C", *instants))
    names = names_of(network)
    row = network.cases.row(0, named=True)

    assert row["returns"] == returns
    assert sorted(names[number] for number in row["returned_to"]) == returned_to
    assert sorted(names[number] for number in row["may_return_to"]) == may_return_to


def clock(events: list[Event], unit: str) -> list[Event]:
    """The log as a source with a coarser clock writes it: the start of the hour or the day."""

    def coarser(at: datetime) -> datetime:
        if unit == "second":
            return at
        hour = 0 if unit == "day" else at.hour
        return at.replace(hour=hour, minute=0, second=0, microsecond=0)

    return [
        (case, activity, lifecycle, coarser(at), resource)
        for case, activity, lifecycle, at, resource in events
    ]


@pytest.mark.parametrize(
    ("log", "unit", "classes", "directed", "returns"),
    [
        ("itsm-small", "second", (110, 171, 190, 0), 11, (1, 0, 99)),
        ("itsm-small", "hour", (66, 144, 128, 133), 9, (1, 14, 85)),
        ("itsm-small", "day", (2, 11, 3, 455), 1, (0, 80, 20)),
        ("o2c-small", "second", (306, 0, 230, 0), 5, (0, 0, 100)),
        ("o2c-small", "hour", (143, 0, 99, 294), 5, (0, 0, 100)),
        ("o2c-small", "day", (0, 0, 33, 503), 0, (0, 0, 100)),
        ("onboarding-small", "second", (511, 201, 0, 0), 12, (75, 0, 25)),
        ("onboarding-small", "hour", (454, 190, 0, 68), 12, (73, 8, 19)),
        ("onboarding-small", "day", (68, 53, 0, 591), 10, (19, 81, 0)),
    ],
)
def test_the_committed_logs_have_the_measured_counts_at_every_clock(
    log: str,
    unit: str,
    classes: tuple[int, int, int, int],
    directed: int,
    returns: tuple[int, int, int],
) -> None:
    """The saved measurements of the design package (p07-measurements.txt)."""
    totals = checked(clock(read(SYNTHETIC / log / "events.csv"), unit)).totals

    assert classes == (
        totals.handovers,
        totals.same_resource,
        totals.resource_not_recorded,
        totals.order_not_recorded,
    )
    assert totals.handover_pairs == directed
    assert returns == (
        totals.cases_returning,
        totals.cases_return_order_not_recorded,
        totals.cases_not_returning,
    )


# --- no order that the log does not record -------------------------------------------------


def rewritten(events: list[Event], seed: int) -> list[Event]:
    """The same log with another order of the events inside every instant of a case."""
    places: dict[tuple[str, datetime], list[int]] = {}
    for place, event in enumerate(events):
        places.setdefault((event[0], event[3]), []).append(place)
    source = random.Random(seed)  # noqa: S311 - repeatable, not a secret
    changed = list(events)
    for held in places.values():
        others = held[::-1] if seed == 0 else source.sample(held, len(held))
        for place, other in zip(held, others, strict=True):
            changed[place] = events[other]
    return changed


COARSE = ["itsm-small", "o2c-small", "onboarding-small"]


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize("name", [*LOGS, *COARSE])
def test_the_order_written_inside_an_instant_changes_nothing_but_records(
    name: str, seed: int
) -> None:
    if name in COARSE:
        events = clock(read(SYNTHETIC / name / "events.csv"), "day")
        assert rewritten(events, seed) != events
    else:
        events = fixture_events(name)
    before, after = checked(events), checked(rewritten(events, seed))

    assert after.totals == before.totals
    assert after.resources.equals(before.resources)
    assert after.pairs.equals(before.pairs)
    assert after.cases.equals(before.cases)
    records = ["from_record", "to_record"]
    assert after.handovers.drop(records).equals(before.handovers.drop(records))


def test_a_handover_names_the_nearest_records_of_its_two_instants() -> None:
    # A and A at 9:00 (records 1, 2), B and B at 10:00 (3, 4): records 2 and 3.
    events = written("C", "A A", "B B")

    assert checked(events).handovers.rows() == [("C", 2, 1, 2, 2, 3)]


# --- determinism ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", LOGS)
def test_the_order_of_the_input_rows_does_not_matter(name: str) -> None:
    events = frame(fixture_events(name))
    wanted = analyse(events, LIMITS, nothing).checksum()

    for seed in (1, 2, 3):
        shuffled = events.sample(fraction=1.0, shuffle=True, seed=seed)
        assert analyse(shuffled, LIMITS, nothing).checksum() == wanted


def tiny() -> Network:
    return checked(fixture_events("tiny"))


def test_the_checksum_covers_what_the_data_model_names() -> None:
    network = tiny()
    canonical = network.canonical()
    tables = canonical.pop("tables")

    assert canonical == {
        "algorithm": "organization",
        "algorithm_version": "1.0.0",
        "schema_version": 1,
        "config": {
            "missing_resource": "counted",
            "numbering": "first_appearance",
            "places": "recorded_in_every_order",
            "returns": "three_instants",
            "steps": "completed_activities",
        },
        **asdict(network.totals),
    }
    assert sorted(tables) == [
        "organization_case",
        "organization_handover",
        "organization_pair",
        "organization_resource",
    ]
    for changed in (
        cells("resources", 0, name="Another name"),
        cells("pairs", 0, cases=3),
        cells("cases", 0, other_events=1),
        cells("handovers", 0, to_record=5),
        total(events=25),
    ):
        assert changed(network).checksum() != network.checksum()


def test_the_checksum_of_itsm_tiny() -> None:
    # The SHA-256, taken with shasum, of the canonical bytes that were written by hand from the
    # rows and totals of the fixture's expectations and the rules of ADR-0050 and ADR-0040. It
    # changes only with the algorithm version or the schema version.
    pinned = "7b482603642ef64c8714874551eef06eb37a13ae37c70ca0f47cc10992a68996"

    assert tiny().checksum() == pinned


def test_the_hash_seed_and_the_number_of_threads_do_not_matter() -> None:
    program = (
        "import sys; sys.path[:] = eval(sys.argv[1]);"
        "import test_organization_network as t;"
        "print(t.tiny().checksum())"
    )
    path = repr([str(Path(__file__).parent), *(entry for entry in sys.path if entry)])
    answers = {
        subprocess.run(  # noqa: S603 - this interpreter, with fixed arguments
            [sys.executable, "-c", program, path],
            env=os.environ | {"PYTHONHASHSEED": seed, "POLARS_MAX_THREADS": threads},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for seed, threads in (("0", "1"), ("1", "4"), ("12345", "2"))
    }

    assert answers == {tiny().checksum()}


def test_a_log_without_events_has_an_empty_analysis() -> None:
    network = checked([])

    totals = asdict(network.totals)
    assert totals.pop("other_events") == {}
    assert set(totals.values()) == {0}
    assert network.resources.is_empty()
    assert network.cases.is_empty()


def test_the_tables_have_the_columns_of_the_data_model() -> None:
    network = tiny()

    assert dict(network.resources.schema) == RESOURCE_SCHEMA
    assert dict(network.pairs.schema) == PAIR_SCHEMA
    assert dict(network.cases.schema) == NETWORK_CASE_SCHEMA
    assert dict(network.handovers.schema) == HANDOVER_SCHEMA


def test_a_missing_column_is_named() -> None:
    with pytest.raises(ValueError, match="missing event columns: resource"):
        analyse(frame([]).drop("resource"), LIMITS, nothing)


# --- the limits ----------------------------------------------------------------------------


def test_resources_at_the_limit_and_one_above() -> None:
    events = frame(written("C1", "A", "B") + written("C2", "C", "-"))

    assert analyse(events, NetworkLimits(3, 100), nothing).totals.resources == 3
    with pytest.raises(TooManyResources) as raised:
        analyse(events, NetworkLimits(2, 100), nothing)
    assert (raised.value.count, raised.value.limit) == (3, 2)
    assert str(raised.value) == "3 resources, and the limit is 2"


def test_pairs_at_the_limit_and_one_above() -> None:
    # A, B and C in one case are three pairs; the second case repeats one of them.
    events = frame(written("C1", "A", "B", "C") + written("C2", "B", "A"))

    assert analyse(events, NetworkLimits(10, 3), nothing).totals.pairs == 3
    with pytest.raises(TooManyResourcePairs) as raised:
        analyse(events, NetworkLimits(10, 2), nothing)
    assert (raised.value.count, raised.value.limit) == (3, 2)
    assert not raised.value.over_cases


def test_pairs_summed_over_the_cases_at_the_limit_and_one_above() -> None:
    # One pair of resources, so the limit of 1 pair is kept; its cases are 100 and 101.
    events = [event for case in range(100) for event in written(f"C{case}", "A", "B")]

    limits = NetworkLimits(10, 1)
    assert limits.max_pairs_over_cases == 100
    assert checked(events, limits).pairs.rows() == [(1, 2, 100, 0, 100, 100)]
    with pytest.raises(TooManyResourcePairs) as raised:
        analyse(frame(events + written("D", "B", "A")), limits, nothing)
    assert (raised.value.count, raised.value.limit) == (101, 100)
    assert raised.value.over_cases


def test_the_sum_over_the_cases_is_compared_before_a_pair_is_formed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(*_: object, **__: object) -> pl.Expr:
        raise AssertionError("a pair was formed")

    monkeypatch.setattr(pl, "int_ranges", refuse)
    resources = " ".join(f"R{number}" for number in range(16))  # 120 pairs in one case

    with pytest.raises(TooManyResourcePairs) as raised:
        analyse(frame(written("C", resources)), NetworkLimits(16, 1), nothing)
    assert (raised.value.count, raised.value.over_cases) == (120, True)


def test_an_error_of_a_limit_holds_no_name() -> None:
    events = frame(written("Case-One", "Alice", "Bob", "Carol"))

    for limits in (NetworkLimits(2, 100), NetworkLimits(10, 2)):
        with pytest.raises((TooManyResources, TooManyResourcePairs)) as raised:
            analyse(events, limits, nothing)
        assert not any(name in repr(raised.value) for name in ("Case-One", "Alice", "Bob", "Carol"))


def test_the_size_of_the_parts_in_which_pairs_are_formed_does_not_matter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events = written("C1", "A B C D E") + written("C2", "B", "D") + written("C3", "E", "A", "C")
    wanted = checked(events).pairs

    monkeypatch.setattr(network_module, "_FORMED_AT_ONCE", 2)

    assert checked(events).pairs.equals(wanted)


def test_progress_is_called_for_every_part_of_the_events(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(events_module, "PROGRESS_EVERY", 5)
    calls: list[None] = []

    analyse(frame(fixture_events("tiny")), LIMITS, lambda: calls.append(None))

    assert len(calls) >= 24 / 5


# --- the invariants ------------------------------------------------------------------------

Corrupt = Callable[[Network], Network]


def rich() -> Network:
    """Every class of pair, every class of return, and every kind of case.

    Resources: A 1, B 2, C 3. C1 returns to A, C2 may return to C, C3 has a step without a
    resource, C4 no resource at all and C5 no step. Handovers: C1, A to B and B to A.
    """
    return checked(
        written("C1", "A", "B", "A")
        + written("C2", "A", "B C", "C")
        + written("C3", "A", "-", "B", "B")
        + written("C4", "-")
        + [("C5", "Work", "start", START, "A")]
    )


def test_the_corrupted_analysis_is_the_one_described() -> None:
    network = rich()

    assert network.cases.get_column("returns").to_list() == [
        "returns",
        "order_not_recorded",
        "none",
        "no_resource",
        None,
    ]
    assert network.pairs.rows() == [(1, 2, 1, 1, 2, 3), (1, 3, 0, 0, 0, 1), (2, 3, 0, 0, 0, 1)]
    assert network.handovers.rows() == [("C1", 1, 1, 2, 1, 2), ("C1", 2, 2, 1, 2, 3)]


def cells(table: str, row: int, **values: object) -> Corrupt:
    """Other values in one row of a table."""

    def corrupt(network: Network) -> Network:
        before: pl.DataFrame = getattr(network, table)
        rows = before.to_dicts()
        assert any(rows[row][column] != value for column, value in values.items())
        rows[row] |= values
        changed: dict[str, Any] = {table: pl.DataFrame(rows, schema=before.schema)}
        return replace(network, **changed)

    return corrupt


def turned(table: str) -> Corrupt:
    """The rows of a table in the opposite order."""

    def corrupt(network: Network) -> Network:
        changed: dict[str, Any] = {table: getattr(network, table).reverse()}
        return replace(network, **changed)

    return corrupt


def total(**values: object) -> Corrupt:
    def corrupt(network: Network) -> Network:
        changed: dict[str, Any] = dict(values)
        return replace(network, totals=replace(network.totals, **changed))

    return corrupt


def both(*changes: Corrupt) -> Corrupt:
    def corrupt(network: Network) -> Network:
        for change in changes:
            network = change(network)
        return network

    return corrupt


CORRUPTIONS: list[tuple[Corrupt, str]] = [
    (total(other_events={"start": 2}), "steps and other events"),
    (total(other_events={"complete": 1}), "hold a completion or an empty count"),
    (total(other_events={"start": 1, "assign": 0}), "hold a completion or an empty count"),
    (total(handovers=3), "neighbouring pairs of the four classes"),
    (total(cases_returning=2), "cases with a step by class of return"),
    (turned("cases"), "cases repeated or out of byte order"),
    (cells("cases", 4, other_events=-1), "cases with a negative count"),
    (cells("cases", 2, same_resource=2), "cases whose neighbouring pairs are not one less"),
    (cells("cases", 3, attributed_steps=2), "cases with more attributed steps than steps"),
    (cells("cases", 1, attributed_steps=2), "or more resources than those"),
    (cells("cases", 3, attributed_steps=1), "cases whose resources do not agree"),
    (cells("cases", 0, resources=[1, 2, 9]), "resources of a case that the result does not have"),
    (cells("cases", 0, returns="none"), "cases whose class of return is not that of their lists"),
    (cells("cases", 2, returned_to=[3]), "returns to a resource that the case does not have"),
    (cells("cases", 0, may_return_to=[1]), "returns that are both recorded and not"),
    (cells("cases", 0, resources=[2, 1]), "resources repeated or out of order in the lists"),
    (cells("resources", 0, number=7), "resources whose numbers are not complete and in order"),
    (cells("resources", 1, name="A"), "the names of the resources are not distinct"),
    (
        both(cells("cases", 0, resources=[2, 3]), cells("cases", 1, resources=[1, 2])),
        "the resources are not numbered by first appearance",
    ),
    (cells("resources", 0, steps=5), "steps of all resources"),
    (cells("resources", 0, steps=2), "resources with fewer steps than cases"),
    (cells("resources", 0, cases=2), "resources whose cases differ"),
    (cells("resources", 0, cases_returned_to=0), "resources whose cases_returned_to differ"),
    (cells("resources", 2, cases_may_return_to=0), "resources whose cases_may_return_to differ"),
    (cells("resources", 0, handovers_out=2), "resources whose handovers_out differ"),
    (cells("resources", 0, handovers_in=2), "resources whose handovers_in differ"),
    (cells("resources", 0, partners=1), "resources whose partners differ"),
    (cells("pairs", 0, a=2, b=1), "pairs that are not two resources"),
    (turned("pairs"), "pairs repeated or out of order"),
    (cells("pairs", 0, handovers=3), "pairs whose handovers are not the sum"),
    (cells("pairs", 1, cases=0), "pairs without a common case"),
    (cells("pairs", 0, handovers_ab=2), "pairs whose handovers_ab differ"),
    (cells("pairs", 0, handovers_ba=2), "pairs whose handovers_ba differ"),
    (cells("pairs", 1, cases=2), "resources whose common cases do not add up"),
    (turned("handovers"), "handovers repeated or out of order"),
    (cells("handovers", 0, to_number=1), "handovers from a resource to itself"),
    (cells("handovers", 1, place=3), "handovers at a place that their case does not have"),
    (cells("handovers", 0, to_number=3), "ends of a handover that are no resource of its case"),
    (cells("cases", 2, handovers=1), "cases whose handovers differ from the rows"),
    (cells("handovers", 1, from_record=1), "a record is named twice at one end"),
    (cells("handovers", 0, to_record=1), "or at both ends of a handover"),
]


@pytest.mark.parametrize(("corrupt", "line"), CORRUPTIONS, ids=[line for _, line in CORRUPTIONS])
def test_each_invariant_catches_the_corruption_it_guards(corrupt: Corrupt, line: str) -> None:
    lines = network_violations(corrupt(rich()), events=13, cases=5)

    assert any(line in found for found in lines), lines


COUNTED = [field.name for field in fields(NetworkTotals) if field.name != "events"]


@pytest.mark.parametrize("name", COUNTED)
def test_every_total_is_held_against_its_rows(name: str) -> None:
    network = rich()
    value = getattr(network.totals, name)
    another = {"start": 5} if name == "other_events" else value + 1
    lines = network_violations(total(**{name: another})(network), events=13, cases=5)

    assert any(found.startswith(f"total {name}:") for found in lines), lines


def test_an_analysis_is_held_against_the_counts_of_its_dataset() -> None:
    assert network_violations(rich(), events=14, cases=6) == [
        "events of the dataset: 13 stated, 14 counted",
        "cases of the dataset: 5 stated, 6 counted",
    ]
