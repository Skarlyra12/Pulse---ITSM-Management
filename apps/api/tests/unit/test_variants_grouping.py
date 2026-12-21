"""The variant grouping engine against hand-calculated logs, its ordering and determinism, its
canonical form, and its invariants (ADR-0039, ADR-0040).

Expected values are worked out by hand from the events, never copied from the engine.
"""

import csv
import hashlib
import json
import os
import random
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pulse.modules.variants.engine import (
    ACTIVITY_SCHEMA,
    CASE_SCHEMA,
    VARIANT_SCHEMA,
    Grouping,
    GroupingTotals,
    canonical,
    checksum,
    group,
    violations,
)
from pulse.synthetic.generator import generate

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FIXTURES = SYNTHETIC / "variant-fixtures"
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
START = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)

# case, activity, lifecycle, timestamp; the source position is the place in the list
Event = tuple[str, str, str | None, datetime]


def frame(events: list[Event]) -> pl.DataFrame:
    """The events as ``read_trace_events`` returns them."""
    return pl.DataFrame(
        [(*event, position) for position, event in enumerate(events, start=1)],
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
        },
        orient="row",
    )


def read(folder: Path) -> list[Event]:
    with (folder / "events.csv").open(newline="") as handle:
        return [
            (
                row["case_id"],
                row["activity"],
                row.get("lifecycle") or None,
                datetime.fromisoformat(row["timestamp"]).astimezone(UTC),
            )
            for row in csv.DictReader(handle)
        ]


def spaced(case: str, *activities: str) -> list[Event]:
    """A case that completed these activities one minute apart."""
    return [(case, name, None, START + timedelta(minutes=n)) for n, name in enumerate(activities)]


def checked(events: list[Event]) -> Grouping:
    """The grouping, after its invariants held against the events' own counts."""
    grouping = group(frame(events))
    assert violations(grouping, len(events), len({event[0] for event in events})) == []
    return grouping


def described(grouping: Grouping) -> list[dict[str, Any]]:
    """The variants by number, with names for the numbers and with their cases."""
    names = dict(grouping.activities.select("number", "activity").iter_rows())
    members: dict[int, list[str]] = {}
    for case_id, number in grouping.cases.select("case_id", "variant_number").iter_rows():
        if number is not None:
            members.setdefault(number, []).append(case_id)
    return [
        {
            "steps": [names[step] for step in row["steps"]],
            "number": row["number"],
            "position": row["position"],
            "rank": row["rank"],
            "tied": row["tied"],
            "cases": members[row["number"]],
            "order_dependent": row["order_dependent_cases"],
        }
        for row in grouping.variants.iter_rows(named=True)
    ]


def order_dependent(grouping: Grouping) -> dict[str, list[int]]:
    rows = grouping.cases.filter(pl.col("instants").is_not_null())
    return dict(rows.select("case_id", "instants").iter_rows())


# --- the hand-calculated fixtures ----------------------------------------------------------


def expected_of(name: str) -> dict[str, Any]:
    expected: dict[str, Any] = json.loads((FIXTURES / name / "expected.json").read_text())
    return expected


ALL_FIXTURES = sorted(path.parent.name for path in FIXTURES.glob("*/expected.json"))
WITH_GROUPING = [name for name in ALL_FIXTURES if "grouping" in expected_of(name)]

# The other fixtures state comparisons, filters or clusters. Their variants, worked out by hand
# from events.csv, in the order of their numbers: steps, cases, order-dependent cases.
BY_HAND: dict[str, list[tuple[str, str, str]]] = {
    "all-distinct": [("A", "D1", ""), ("B", "D2", ""), ("C", "D3", "")],
    "clusters": [
        ("A B C", "K10 K11 K12", ""),
        ("A B C D", "K01 K02 K03 K04 K05", ""),
        ("A B C D D", "K13 K14", ""),
        ("A B D", "K17", ""),
        ("A C B D", "K06 K07 K08 K09", ""),
        ("A X Y D", "K18", ""),
        ("A X Y Z", "K15 K16", ""),
    ],
    "common-by-order": [("P Q", "A2 A3 B2 B3", "A3 B3"), ("X Y", "A1 B1", "B1")],
    "could-be-several": [("X Y Z", "A1", ""), ("Y X Z", "B2", "B2"), ("Z Y X", "B1", "B1")],
    "filters": [("Open Close", "F1 F2 F3 F4 F7", ""), ("Open Work Close Archive", "F5", "F5")],
    "first-candidate-fails": [
        ("P Q R", "B2", "B2"),
        ("P R Q", "B1", "B1"),
        ("Q P R", "A1", ""),
    ],
    "one-left": [("A B", "E1 E2 E3", ""), ("C D", "E4", ""), ("E F", "E5", ""), ("X", "E6", "")],
    "two-candidates": [("X Y Z", "A1", ""), ("X Z Y", "B2", "B2"), ("Y X Z", "B1 B3", "B1 B3")],
    "undetermined-per-case": [
        ("A B C D", "A1", ""),
        ("B A C D", "B2", "B2"),
        ("B A D C", "B1 C1 C2", "B1 C1 C2"),
    ],
}


def test_every_fixture_is_covered() -> None:
    assert len(ALL_FIXTURES) == 15
    assert sorted([*WITH_GROUPING, *BY_HAND]) == ALL_FIXTURES


@pytest.mark.parametrize("name", WITH_GROUPING)
def test_the_engine_gives_the_grouping_of_the_fixture(name: str) -> None:
    expected = expected_of(name)["grouping"]
    grouping = checked(read(FIXTURES / name))
    totals, activities = grouping.totals, grouping.activities

    assert totals.events == expected["events"]
    assert totals.steps == expected["steps"]
    assert totals.other_events == expected["other_events"]
    assert totals.cases == expected["cases"]
    assert totals.cases_with_steps == expected["cases_with_steps"]
    assert totals.cases_with_other_events == expected["cases_with_other_events"]
    assert totals.order_dependent_cases == expected["order_dependent"]
    assert activities.get_column("activity").to_list() == expected["activities"]
    never = activities.filter(pl.col("steps") == 0).get_column("activity").to_list()
    assert never == expected["never_a_step"]
    without = grouping.cases.filter(pl.col("variant_number").is_null())
    assert without.get_column("case_id").to_list() == expected.get("without_steps", [])
    assert described(grouping) == sorted(expected["variants"], key=lambda v: v["number"])


@pytest.mark.parametrize("name", sorted(BY_HAND))
def test_the_engine_gives_the_variants_worked_out_by_hand(name: str) -> None:
    grouping = checked(read(FIXTURES / name))

    computed = described(grouping)
    assert [(" ".join(v["steps"]), " ".join(v["cases"])) for v in computed] == [
        (steps, cases) for steps, cases, _ in BY_HAND[name]
    ]
    dependent = [case for *_, cases in BY_HAND[name] for case in cases.split()]
    assert sorted(order_dependent(grouping)) == sorted(dependent)
    assert [v["order_dependent"] for v in computed] == [
        len(cases.split()) for *_, cases in BY_HAND[name]
    ]
    for position, steps in expected_of(name).get("positions", {}).items():
        found = next(v for v in computed if v["position"] == int(position))
        assert "".join(found["steps"]) == steps


def test_itsm_tiny_gives_the_three_variants_of_the_roadmap() -> None:
    """AC-1, written out: INC-1 with INC-4, INC-2, INC-3. The log did not record the order of
    INC-1's first two events."""
    grouping = checked(read(SYNTHETIC / "itsm-tiny"))

    assert sorted(described(grouping), key=lambda v: v["position"]) == [
        {
            "steps": ["Register incident", "Categorise", "Assign to group", "Resolve", "Close"],
            "number": 2,
            "position": 1,
            "rank": 1,
            "tied": False,
            "cases": ["INC-1", "INC-4"],
            "order_dependent": 1,
        },
        {
            "steps": [
                "Register incident",
                "Categorise",
                "Assign to group",
                "Reassign",
                "Reassign",
                "Resolve",
                "Close",
            ],
            "number": 1,
            "position": 2,
            "rank": 2,
            "tied": True,
            "cases": ["INC-2"],
            "order_dependent": 0,
        },
        {
            "steps": [
                "Register incident",
                "Categorise",
                "Assign to group",
                "Resolve",
                "Reopen",
                "Resolve",
                "Close",
            ],
            "number": 3,
            "position": 3,
            "rank": 2,
            "tied": True,
            "cases": ["INC-3"],
            "order_dependent": 0,
        },
    ]
    assert order_dependent(grouping) == {"INC-1": [2, 1, 1, 1]}
    assert grouping.totals == GroupingTotals(
        events=24,
        steps=24,
        other_events={},
        cases=4,
        cases_with_steps=4,
        cases_with_other_events=0,
        order_dependent_cases=1,
        variants=3,
        activities=7,
    )


def test_instants_are_kept_only_where_the_order_decides() -> None:
    """T4 repeats one activity at one instant, and T5 starts and completes at one: neither
    depends on an order."""
    assert order_dependent(checked(read(FIXTURES / "same-instant"))) == {
        "T1": [2, 1],
        "T2": [2, 1],
        "T6": [3],
    }


# --- boundaries ----------------------------------------------------------------------------


def test_an_empty_log_has_nothing_in_it() -> None:
    grouping = checked([])

    assert grouping.totals == GroupingTotals(0, 0, {}, 0, 0, 0, 0, 0, 0)
    assert grouping.activities.schema == ACTIVITY_SCHEMA
    assert grouping.variants.schema == VARIANT_SCHEMA
    assert grouping.cases.schema == CASE_SCHEMA


def test_one_event_is_one_variant_of_one_step() -> None:
    grouping = checked([("c", "A", None, START)])

    assert grouping.activities.rows() == [(1, "A", 1, 0)]
    assert grouping.variants.rows() == [(1, 1, 1, False, 1, 0, 1, 1, 1, [1])]
    at = us("2026-03-02T09:00")
    assert grouping.cases.rows() == [("c", 1, at, at, 0, None)]


def test_a_log_of_starts_has_cases_and_no_variant() -> None:
    grouping = checked([("c1", "A", "start", START), ("c2", "B", "start", START)])

    assert grouping.totals == GroupingTotals(2, 0, {"start": 2}, 2, 0, 2, 0, 0, 2)
    assert grouping.variants.is_empty()
    assert grouping.cases.get_column("variant_number").to_list() == [None, None]
    assert grouping.activities.rows() == [(1, "A", 0, 1), (2, "B", 0, 1)]


def test_one_case_is_one_variant() -> None:
    grouping = checked(spaced("only", "A", "B", "A"))

    assert grouping.variants.rows() == [(1, 1, 1, False, 1, 0, 3, 1, 1, [1, 2, 1])]


@pytest.mark.parametrize(
    "lifecycle",
    [
        "start",
        "schedule",
        "assign",
        "reassign",
        "suspend",
        "resume",
        "autoskip",
        "manualskip",
        "withdraw",
        "ate_abort",
        "pi_abort",
        "unknown",
    ],
)
def test_only_a_completion_is_a_step(lifecycle: str) -> None:
    events: list[Event] = [
        ("c", "A", lifecycle, START),
        ("c", "B", None, START + timedelta(minutes=1)),
        ("c", "C", "complete", START + timedelta(minutes=2)),
    ]
    grouping = checked(events)

    assert described(grouping)[0]["steps"] == ["B", "C"]
    assert grouping.totals.other_events == {lifecycle: 1}
    # The case starts with its first event of any lifecycle.
    assert grouping.cases.item(0, "started_us") == us("2026-03-02T09:00")


def test_missing_columns_are_refused() -> None:
    with pytest.raises(ValueError, match="source_sequence"):
        group(pl.DataFrame({"case_id": ["c"], "activity": ["A"]}))


# --- order ---------------------------------------------------------------------------------


def test_names_are_ordered_by_their_utf8_bytes() -> None:
    """Z (5A), a (61), a followed by b, é in two bytes (C3 A9), ﬁ in three (EF AC 81), and 𝄞 in
    four (F0 9D 84 9E). UTF-16 order would put 𝄞 before ﬁ, and a locale would put a before Z."""
    names = ["𝄞", "ﬁ", "é", "ab", "a", "Z"]
    events = [event for name in names for event in spaced(f"case-{name}", name)]
    grouping = checked(events)

    in_order = ["Z", "a", "ab", "é", "ﬁ", "𝄞"]
    assert grouping.activities.get_column("activity").to_list() == in_order
    assert [v["steps"] for v in described(grouping)] == [[name] for name in in_order]
    assert grouping.cases.get_column("case_id").to_list() == [f"case-{name}" for name in in_order]


def test_a_sequence_comes_before_the_longer_ones_that_begin_with_it() -> None:
    logs = [("A", "B", "A"), ("A", "B"), ("B",), ("A",), ("A", "A", "B")]
    events = [e for n, names in enumerate(logs) for e in spaced(f"c{n}", *names)]

    assert ["".join(v["steps"]) for v in described(checked(events))] == [
        "A",
        "AAB",
        "AB",
        "ABA",
        "B",
    ]


def test_more_than_nine_activities_are_ordered_as_numbers() -> None:
    """The tenth and the hundredth activity come after the ninth, in names and in sequences."""
    names = [f"{n:03d}" for n in range(1, 301)]
    events = [event for name in reversed(names) for event in spaced(name, name, "001")]
    grouping = checked(events)

    assert [v["steps"][0] for v in described(grouping)] == names


def test_source_position_orders_an_instant_and_nothing_else() -> None:
    """The later event comes first in the source; the two of one instant keep their order."""
    late = START + timedelta(hours=1)
    events: list[Event] = [
        ("c", "Z", None, late),
        ("c", "A", None, late),
        ("c", "M", None, START),
    ]
    grouping = checked(events)

    assert described(grouping)[0]["steps"] == ["M", "Z", "A"]
    assert order_dependent(grouping) == {"c": [1, 2]}


def test_two_instants_a_microsecond_apart_are_two() -> None:
    events: list[Event] = [
        ("c", "B", None, START),
        ("c", "A", None, START + timedelta(microseconds=1)),
    ]

    assert order_dependent(checked(events)) == {}


def test_neighbouring_cases_do_not_share_an_instant() -> None:
    """The last step of c1 and the first of c2 have one timestamp and two activities."""
    assert order_dependent(checked([("c1", "A", None, START), ("c2", "B", None, START)])) == {}


# --- determinism ---------------------------------------------------------------------------


def generated(scenario: str, cases: int, unit: str) -> pl.DataFrame:
    """A generated log with its clock cut to a unit, so that a coarse one shares instants."""
    events: list[Event] = [
        (e.case_id, e.activity, e.lifecycle, e.timestamp)
        for e in generate(scenario, cases, 7).events
    ]
    return frame(events).with_columns(pl.col("timestamp").dt.truncate(unit))


LARGE = [("itsm", "1us"), ("itsm", "1d"), ("high-cardinality", "1us"), ("high-cardinality", "1d")]


@pytest.mark.parametrize(("scenario", "unit"), LARGE)
def test_the_order_of_the_rows_never_changes_the_checksum(scenario: str, unit: str) -> None:
    events = generated(scenario, 3_000, unit)
    grouping = group(events)

    assert violations(grouping, events.height, events.get_column("case_id").n_unique()) == []
    if unit == "1d":
        assert grouping.totals.order_dependent_cases > 1_000
    for seed in (1, 2):
        shuffled = events.sample(fraction=1.0, shuffle=True, seed=seed)
        assert not shuffled.equals(events)
        assert checksum(group(shuffled)) == checksum(grouping)


@pytest.mark.parametrize("name", ["itsm-tiny", "itsm-small", "o2c-small", "onboarding-small"])
def test_the_committed_logs_satisfy_the_invariants_in_any_row_order(name: str) -> None:
    events = read(SYNTHETIC / name)
    grouping = checked(events)

    assert checksum(group(frame(events).reverse())) == checksum(grouping)


def test_threads_and_hash_seed_never_change_the_checksum() -> None:
    """This file, run as a program, prints the checksum of a log with many shared instants."""
    seen = {
        subprocess.run(  # noqa: S603
            [sys.executable, __file__],
            env={**os.environ, "POLARS_MAX_THREADS": threads, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        for threads, seed in (("1", "0"), ("4", "4242"))
    }

    assert seen == {checksum(group(generated("itsm", 3_000, "1d")))}


# --- random logs against the definitions, one event at a time ------------------------------


@st.composite
def event_logs(draw: st.DrawFn) -> list[Event]:
    """Few activities and few instants: many ties, repetitions and cases without a step."""
    events: list[Event] = [
        (
            f"c{case}",
            draw(st.sampled_from(["A", "B", "a", "Ä"])),
            draw(st.sampled_from([None, None, "complete", "start"])),
            START + timedelta(minutes=draw(st.integers(0, 3))),
        )
        for case in range(draw(st.integers(0, 8)))
        for _ in range(draw(st.integers(1, 5)))
    ]
    return draw(st.permutations(events))


@given(event_logs(), st.randoms(use_true_random=False))
@settings(max_examples=200, deadline=None)
def test_random_logs_follow_the_definitions(events: list[Event], rng: random.Random) -> None:
    rows = list(enumerate(events))
    traces: dict[str, list[tuple[datetime, str]]] = {}
    for _, (case, activity, lifecycle, at) in sorted(rows, key=lambda row: (row[1][3], row[0])):
        steps = traces.setdefault(case, [])
        if lifecycle in (None, "complete"):
            steps.append((at, activity))
    members: dict[tuple[str, ...], list[str]] = {}
    dependent = set()
    for case, steps in sorted(traces.items()):
        if steps:
            members.setdefault(tuple(name for _, name in steps), []).append(case)
        if len({at for at, _ in steps}) < len(set(steps)):
            dependent.add(case)
    in_order = sorted(members, key=lambda names: [name.encode() for name in names])

    grouping = checked(events)

    assert [(tuple(v["steps"]), v["cases"]) for v in described(grouping)] == [
        (names, members[names]) for names in in_order
    ]
    assert set(order_dependent(grouping)) == dependent
    order = list(range(len(events)))
    rng.shuffle(order)
    shuffled = frame(events)[pl.Series(order, dtype=pl.UInt32)]
    assert checksum(group(shuffled)) == checksum(grouping)


# --- the canonical form and the checksum ---------------------------------------------------


def us(moment: str) -> int:
    return (datetime.fromisoformat(moment).replace(tzinfo=UTC) - EPOCH) // timedelta(microseconds=1)


# Two results written out by hand: the totals, then every row of the three tables.
ITSM_TINY: dict[str, Any] = {
    "totals": {
        "events": 24,
        "steps": 24,
        "other_events": {},
        "cases": 4,
        "cases_with_steps": 4,
        "cases_with_other_events": 0,
        "order_dependent_cases": 1,
        "variants": 3,
        "activities": 7,
    },
    "variant_activity": [
        (1, "Assign to group", 4, 0),
        (2, "Categorise", 4, 0),
        (3, "Close", 4, 0),
        (4, "Reassign", 2, 0),
        (5, "Register incident", 4, 0),
        (6, "Reopen", 1, 0),
        (7, "Resolve", 5, 0),
    ],
    "variant": [
        (1, 2, 2, True, 1, 0, 7, 5, 3, [5, 2, 1, 4, 4, 7, 3]),
        (2, 1, 1, False, 2, 1, 5, 5, 3, [5, 2, 1, 7, 3]),
        (3, 3, 2, True, 1, 0, 7, 5, 3, [5, 2, 1, 7, 6, 7, 3]),
    ],
    "variant_case": [
        ("INC-1", 2, us("2026-03-02T09:00"), us("2026-03-03T11:00"), 0, [2, 1, 1, 1]),
        ("INC-2", 1, us("2026-03-02T09:30"), us("2026-03-03T13:00"), 0, None),
        ("INC-3", 3, us("2026-03-02T10:00"), us("2026-03-03T17:30"), 0, None),
        ("INC-4", 2, us("2026-03-02T10:30"), us("2026-03-03T12:30"), 0, None),
    ],
}
FILTERS: dict[str, Any] = {
    "totals": {
        "events": 16,
        "steps": 14,
        "other_events": {"start": 2},
        "cases": 7,
        "cases_with_steps": 6,
        "cases_with_other_events": 2,
        "order_dependent_cases": 1,
        "variants": 2,
        "activities": 5,
    },
    "variant_activity": [
        (1, "Archive", 1, 0),
        (2, "Close", 6, 0),
        (3, "Open", 6, 1),
        (4, "Wait", 0, 1),
        (5, "Work", 1, 0),
    ],
    "variant": [
        (1, 1, 1, False, 5, 0, 2, 3, 2, [3, 2]),
        (2, 2, 2, False, 1, 1, 4, 3, 1, [3, 5, 2, 1]),
    ],
    "variant_case": [
        ("F1", 1, us("2026-03-02T00:00"), us("2026-03-02T05:00"), 0, None),
        ("F2", 1, us("2026-03-03T00:00"), us("2026-03-03T05:00"), 0, None),
        ("F3", 1, us("2026-03-01T23:59:59.999999"), us("2026-03-02T02:00"), 1, None),
        ("F4", 1, us("2026-03-02T09:00"), us("2026-03-05T09:00"), 0, None),
        ("F5", 2, us("2026-03-02T10:00"), us("2026-03-02T13:00"), 0, [1, 1, 2]),
        ("F6", None, us("2026-03-02T11:00"), us("2026-03-02T11:00"), 1, None),
        ("F7", 1, us("2026-03-02T23:30"), us("2026-03-03T01:00"), 0, None),
    ],
}
COLUMNS = {
    "variant_activity": ["number", "activity", "steps", "other_events"],
    "variant": [
        "number",
        "position",
        "rank",
        "tied",
        "cases",
        "order_dependent_cases",
        "step_count",
        "first_activity",
        "last_activity",
        "steps",
    ],
    "variant_case": [
        "case_id",
        "variant_number",
        "started_us",
        "ended_us",
        "other_events",
        "instants",
    ],
}


# Computed from the rows above with the standard library, before the engine first ran.
PINNED_ITSM_TINY = "e651d27cc021cfe6034d409c99cba40b0ab326335a247a82773de9cbc778cf9f"
PINNED_FILTERS = "d05866f2fa8599a4657734bd10ee9c5916d53ae8a1bb3cd06b70db374596c2d6"


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def checksum_by_hand(written: dict[str, Any]) -> str:
    """ADR-0040's method, from the rows written above and without the engine."""
    tables = {
        table: hashlib.sha256(
            (compact(columns) + "".join(compact(row) + "\n" for row in written[table])).encode()
        ).hexdigest()
        for table, columns in COLUMNS.items()
    }
    content = {
        "algorithm": "variant-grouping",
        "algorithm_version": "1.0.0",
        "schema_version": 1,
        "config": {"same_instant": "source_order", "step_rule": "completed"},
        "tables": tables,
        **written["totals"],
    }
    return hashlib.sha256(compact(content).encode()).hexdigest()


@pytest.mark.parametrize(
    ("folder", "written", "pinned"),
    [
        (SYNTHETIC / "itsm-tiny", ITSM_TINY, PINNED_ITSM_TINY),
        (FIXTURES / "filters", FILTERS, PINNED_FILTERS),
    ],
    ids=["itsm-tiny", "filters"],
)
def test_the_checksum_is_pinned(folder: Path, written: dict[str, Any], pinned: str) -> None:
    """A changed value means that every stored grouping would be computed differently.

    The checksum is part of the identity of each comparison and clustering (ADR-0040), and
    computing a stored grouping again with another checksum fails its job. If the change is
    intended, raise ALGORITHM_VERSION (a rule changed) or SCHEMA_VERSION (the tables or this
    form changed), and only then pin the new value. If it is not, the engine has a defect:
    the rows compared first say where.
    """
    grouping = checked(read(folder))

    assert grouping.totals.canonical() == written["totals"]
    assert grouping.activities.rows() == written["variant_activity"]
    assert grouping.variants.rows() == written["variant"]
    assert grouping.cases.rows() == written["variant_case"]
    assert checksum_by_hand(written) == pinned
    assert checksum(grouping) == pinned


def test_the_tables_have_the_columns_of_the_data_model() -> None:
    assert list(ACTIVITY_SCHEMA) == COLUMNS["variant_activity"]
    assert list(VARIANT_SCHEMA) == COLUMNS["variant"]
    assert list(CASE_SCHEMA) == COLUMNS["variant_case"]


def test_the_canonical_form_holds_content_and_nothing_else() -> None:
    assert set(canonical(checked(read(FIXTURES / "filters")))) == {
        "algorithm",
        "algorithm_version",
        "schema_version",
        "config",
        "tables",
        *FILTERS["totals"],
    }


# --- the invariants can fail ---------------------------------------------------------------


def edited(table: pl.DataFrame, row: int, **values: Any) -> pl.DataFrame:
    rows = table.to_dicts()
    rows[row].update(values)
    return pl.DataFrame(rows, schema=table.schema)


def without_row(table: pl.DataFrame, row: int) -> pl.DataFrame:
    return pl.concat([table[:row], table[row + 1 :]])


def of_totals(**values: Any) -> Callable[[Grouping], Grouping]:
    return lambda g: replace(g, totals=replace(g.totals, **values))


def of_activity(row: int, **values: Any) -> Callable[[Grouping], Grouping]:
    return lambda g: replace(g, activities=edited(g.activities, row, **values))


def of_variant(row: int, **values: Any) -> Callable[[Grouping], Grouping]:
    return lambda g: replace(g, variants=edited(g.variants, row, **values))


def of_case(row: int, **values: Any) -> Callable[[Grouping], Grouping]:
    return lambda g: replace(g, cases=edited(g.cases, row, **values))


def with_unused_activity(g: Grouping) -> Grouping:
    extra = pl.DataFrame([(8, "Zero", 0, 0)], schema=g.activities.schema, orient="row")
    return replace(g, activities=pl.concat([g.activities, extra]))


def with_swapped_positions(g: Grouping) -> Grouping:
    """Two variants with equal counts, the higher number first."""
    return replace(g, variants=edited(edited(g.variants, 0, position=2), 1, position=1))


def with_false_order_dependence(g: Grouping) -> Grouping:
    """T4, Note Note Close at two instants, counted as order-dependent everywhere: only its
    steps show that no order decided it."""
    return replace(
        g,
        totals=replace(g.totals, order_dependent_cases=4),
        variants=edited(g.variants, 5, order_dependent_cases=1),
        cases=edited(g.cases, 12, instants=[2, 1]),
    )


# same-instant and steps-and-lifecycle as one log. Its variants by number, with their cases:
#   1 Categorise Register Close (T2 T7)   2 Check (L4 L6)   3 Check Check (L5 L8)
#   4 Check Ship (L1 L2)   5 Close Register Categorise (T6)   6 Note Note Close (T4)
#   7 Register Categorise Close (T1 T3)   8 Register Close (T5)   9 Ship (L3)
# L7 and L9 have no step; T1, T2 and T6 are order-dependent. The case rows are L1 to L9, T1 to T7.
CORRUPTIONS: dict[str, tuple[Callable[[Grouping], Grouping], str]] = {
    "events in total": (of_totals(events=45), "are not 45 events"),
    "steps in total": (of_totals(steps=30), "30 in total"),
    "other events by value": (of_totals(other_events={"start": 12}), "12 by lifecycle value"),
    "other events by activity": (of_totals(other_events={"start": 12}), "over the activities"),
    "a completion among other events": (
        of_totals(other_events={"complete": 13}),
        "hold a completion",
    ),
    "an empty lifecycle count": (
        of_totals(other_events={"start": 13, "suspend": 0}),
        "an empty count",
    ),
    "cases in total": (of_totals(cases=17), "without a step are not 17"),
    "cases with steps": (of_totals(cases_with_steps=13), "13 with a step"),
    "cases with other events": (of_totals(cases_with_other_events=7), "8 cases with other events"),
    "order-dependent in total": (of_totals(order_dependent_cases=4), "3 order-dependent cases"),
    "variants in total": (of_totals(variants=8), "9 variant rows"),
    "activities in total": (of_totals(activities=8), "7 activity rows"),
    "a case row lost": (lambda g: replace(g, cases=without_row(g.cases, 6)), "15 case rows"),
    "activity number": (of_activity(1, number=3), "activity numbers"),
    "activity name": (of_activity(1, activity="Zebra"), "activity names"),
    "activity repeated": (of_activity(1, activity="Categorise"), "activity names"),
    "steps of an activity": (of_activity(0, steps=99), "1 activities whose steps"),
    "an unused activity": (with_unused_activity, "1 activities without an event"),
    "variant number": (of_variant(2, number=9), "variant numbers"),
    "sequence repeated": (of_variant(2, steps=[2]), "sequences are not unique"),
    "sequence out of order": (of_variant(0, steps=[9, 9, 9]), "sequences are not unique"),
    "sequence empty": (of_variant(0, steps=[]), "sequences are not unique"),
    "step count": (of_variant(0, step_count=4), "1 variants whose length"),
    "first step": (of_variant(0, first_activity=6), "1 variants whose length"),
    "last step": (of_variant(0, last_activity=6), "1 variants whose length"),
    "a variant without a case": (of_variant(8, cases=0), "1 variants without a case"),
    "too many order-dependent": (
        of_variant(8, order_dependent_cases=2),
        "too many order-dependent ones",
    ),
    "position repeated": (of_variant(0, position=2), "positions are not complete"),
    "tie in the wrong order": (with_swapped_positions, "out of the order of the ranking"),
    "count against position": (of_variant(8, cases=3), "out of the order of the ranking"),
    "rank": (of_variant(5, rank=7), "1 ranks"),
    "tied": (of_variant(5, tied=False), "1 variants wrongly marked"),
    "case repeated": (of_case(1, case_id="L1"), "1 cases repeated"),
    "case that ends before it starts": (of_case(0, ended_us=0), "1 cases that end before"),
    "case without any event": (of_case(6, other_events=0), "1 cases without any event"),
    "case in another variant": (of_case(0, variant_number=2), "2 variants whose cases differ"),
    "case in no known variant": (of_case(0, variant_number=99), "2 variants whose cases differ"),
    "order-dependence lost": (of_case(9, instants=None), "1 variants whose order-dependent cases"),
    "instants of another length": (of_case(9, instants=[2, 2]), "1 cases whose instants"),
    "an empty instant": (of_case(9, instants=[3, 0]), "1 cases whose instants"),
    "instants without a tie": (of_case(9, instants=[1, 1, 1]), "1 cases whose instants"),
    "instants without a step": (of_case(6, instants=[2]), "1 cases whose instants"),
    "one activity at each instant": (with_false_order_dependence, "1 cases whose instants"),
    "two cases with one wrong form": (
        lambda g: replace(g, cases=edited(edited(g.cases, 4, instants=[2]), 7, instants=[2])),
        "2 cases whose instants",
    ),
}


@pytest.fixture(scope="module")
def sound() -> Grouping:
    return checked(read(FIXTURES / "same-instant") + read(FIXTURES / "steps-and-lifecycle"))


@pytest.mark.parametrize("name", CORRUPTIONS)
def test_a_corrupted_result_is_refused(name: str, sound: Grouping) -> None:
    corrupt, expected = CORRUPTIONS[name]
    found = violations(corrupt(sound), 44, 16)

    assert any(expected in line for line in found), found
    # The lines go into a job's error: they name no activity.
    names = sound.activities.get_column("activity").to_list()
    assert not any(activity in line for line in found for activity in names)


def test_events_that_are_not_the_datasets_are_refused(sound: Grouping) -> None:
    assert violations(sound, 45, 16) == ["44 events grouped, the dataset has 45"]
    assert violations(sound, 44, 17) == ["16 cases grouped, the dataset has 17"]


if __name__ == "__main__":
    print(checksum(group(generated("itsm", 3_000, "1d"))))
