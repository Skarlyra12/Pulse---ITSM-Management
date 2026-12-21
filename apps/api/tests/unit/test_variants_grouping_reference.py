"""The variant grouping engine against the independent reference (Phase 05, check after T4).

The reference (``variants_reference``) is a slow, literal reading of ADR-0039: it tries every
order inside an instant and keeps no hash. The engine is Polars. They are given the same
events, and every table of the result has to be the same, down to the numbers of activities and
variants, the ranking, the order-dependent cases and the sizes of their instants (AC-1, AC-2).

Three kinds of logs, all from fixed seeds or committed files:

- random logs with ties, repeated activities, events that are not steps, cases without a step,
  names outside ASCII and case IDs that sort differently as text and as numbers, handed to the
  engine in a shuffled row order and again with another written order of the same events;
- the committed datasets and the fifteen hand-calculated fixtures;
- the pairs inside the variants, against the transitions that the discovery engine finds in the
  same steps. The discovery engine knows nothing of variants, so it is a third opinion.
"""

import random
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from variants_reference import Event, case_form, group, read_events

from pulse.modules.discovery.engine.dfg import discover
from pulse.modules.discovery.engine.model import DiscoveryConfig, Projection
from pulse.modules.variants.engine import Grouping, violations
from pulse.modules.variants.engine import group as group_events

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FOLDERS = sorted(
    [path for path in (SYNTHETIC / "variant-fixtures").iterdir() if (path / "events.csv").is_file()]
    + [SYNTHETIC / name for name in ("itsm-tiny", "itsm-small", "o2c-small", "onboarding-small")]
)
# The first run, on the engine as merged, used 1,500 and 100 rounds and found no difference. The
# committed numbers keep the whole file near 20 seconds in every gate run.
ROUNDS = 300
WIDE_ROUNDS = 30
GENERATOR_ROUNDS = 1500  # the reference alone is fast

NAMES = ["A", "B", "C", "a", "Ä", "é", "日本", "Z z", "😀", "Résolu"]
CASE_IDS = ["1", "10", "2", "9", "a", "B", "é", "Ω", "日", "c-1", "c-10", "c-2", "~"]
LIFECYCLES = (None, None, None, "complete", "complete", "start", "suspend", "unknown", "autoskip")
NOT_STEPS = ("start", "schedule", "suspend", "resume", "unknown", "autoskip", "withdraw")
BASES = (0, 0, 1_000_000, 1_767_225_600_000_000)
GAPS = (0, 0, 0, 1, 1, 2, 1_000_000)


# --- the engine's frame, and both results as plain values -------------------------------------


def engine_frame(events: list[Event]) -> pl.DataFrame:
    """The events as ``read_trace_events`` returns them, in the order of the list."""
    return pl.DataFrame(
        {
            "case_id": [e["case_id"] for e in events],
            "activity": [e["activity"] for e in events],
            "lifecycle": [e["lifecycle"] for e in events],
            "timestamp": [e["timestamp_us"] for e in events],
            "source_sequence": [e["position"] for e in events],
        },
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Int64,
            "source_sequence": pl.Int64,
        },
    ).with_columns(pl.col("timestamp").cast(pl.Datetime("us")).dt.replace_time_zone("UTC"))


def totals_of(g: Grouping) -> dict[str, Any]:
    return {
        "events": g.totals.events,
        "steps": g.totals.steps,
        "other_events": g.totals.other_events,
        "cases": g.totals.cases,
        "cases_with_steps": g.totals.cases_with_steps,
        "cases_with_other_events": g.totals.cases_with_other_events,
        "order_dependent_cases": g.totals.order_dependent_cases,
        "variants": g.totals.variants,
        "activities": g.totals.activities,
    }


def engine_forms(g: Grouping) -> dict[str, list[list[int]] | None]:
    """The form of each case, read from the stored rows alone: the sequence of its variant cut by
    the sizes of its instants. ``None`` for a case without a step."""
    variants = {row["number"]: row for row in g.variants.iter_rows(named=True)}
    return {
        row["case_id"]: (
            None
            if row["variant_number"] is None
            else case_form(row, variants[row["variant_number"]])
        )
        for row in g.cases.iter_rows(named=True)
    }


def engine_view(g: Grouping) -> dict[str, Any]:
    cases = list(g.cases.iter_rows(named=True))
    activities = list(g.activities.iter_rows(named=True))
    return {
        "totals": totals_of(g),
        "never_a_step": [row["activity"] for row in activities if row["steps"] == 0],
        "activities": activities,
        "variants": list(g.variants.iter_rows(named=True)),
        "cases": [
            {k: row[k] for k in ("case_id", "variant_number", "started_us", "ended_us")}
            | {"other_events": row["other_events"], "instants": row["instants"]}
            for row in cases
        ],
        "forms": engine_forms(g),
    }


def reference_view(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "totals": {
            "events": r["events"],
            "steps": r["steps"],
            "other_events": {row["lifecycle"]: row["events"] for row in r["other_events"]},
            "cases": r["cases"],
            "cases_with_steps": r["cases_with_steps"],
            "cases_with_other_events": r["cases_with_other_events"],
            "order_dependent_cases": r["order_dependent_cases"],
            "variants": r["variants"],
            "activities": r["activities"],
        },
        "never_a_step": r["activities_never_completed"],
        "activities": r["activity_rows"],
        "variants": r["variant_rows"],
        "cases": [
            {
                k: row[k]
                for k in ("case_id", "variant_number", "started_us", "ended_us", "other_events")
            }
            | {"instants": row["instants"]}
            for row in r["case_rows"]
        ],
        "forms": {
            row["case_id"]: None if row["variant_number"] is None else row["form"]
            for row in r["case_rows"]
        },
    }


def shortened(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 240 else text[:240] + "..."


def disagreements(events: list[Event], rng: random.Random | None = None) -> list[str]:
    """Where the engine and the reference differ on these events. With ``rng``, the engine is
    handed the rows in a shuffled order: the source position travels with each row."""
    rows = list(events)
    if rng is not None:
        rng.shuffle(rows)
    engine = group_events(engine_frame(rows))
    found: list[str] = []
    if problems := violations(
        engine, len(events), len({e["case_id"] for e in events})
    ):  # the engine's own gate holds
        found.append(f"engine invariants: {problems}")
    ours, theirs = engine_view(engine), reference_view(group(events))
    for key in ours:
        if ours[key] != theirs[key]:
            found.append(
                f"{key}: engine {shortened(ours[key])}, reference {shortened(theirs[key])}"
            )
    return found


def smallest(events: list[Event], rng: random.Random | None = None) -> list[Event]:
    """Events removed one at a time while the two sides still differ: the report of a failure."""
    current = list(events)
    shrunk = True
    while shrunk:
        shrunk = False
        for place in range(len(current)):
            trial = current[:place] + current[place + 1 :]
            if trial and disagreements(trial, rng):
                current, shrunk = trial, True
                break
    return current


def assert_agree(events: list[Event], rng: random.Random | None = None) -> None:
    found = disagreements(events, rng)
    if found:
        raise AssertionError(f"{found[:3]}\nsmallest log that shows it: {smallest(events, rng)}")


# --- random logs ---------------------------------------------------------------------------------


def random_log(rng: random.Random, wide: bool = False) -> list[Event]:
    """Small logs with many shared instants, repeated activities, events that are not steps and
    cases that have none. ``wide`` makes many short cases over few activities: ties in counts."""
    names = rng.sample(NAMES, rng.randrange(1, 3) if wide else rng.randrange(1, 6))
    case_ids = (
        [f"w{n:02}" for n in range(rng.randrange(20, 41))]
        if wide
        else rng.sample(CASE_IDS, rng.randrange(1, len(CASE_IDS) + 1))
    )
    events: list[Event] = []
    for case_id in case_ids:
        at = rng.choice(BASES)
        without_a_step = rng.random() < 0.1
        for _ in range(rng.randrange(1, 4 if wide else 8)):
            at += rng.choice(GAPS)
            lifecycle = rng.choice(NOT_STEPS) if without_a_step else rng.choice(LIFECYCLES)
            events.append(
                {
                    "case_id": case_id,
                    "activity": rng.choice(names),
                    "timestamp_us": at,
                    "lifecycle": lifecycle,
                    "position": len(events),
                }
            )
    return events


def rewritten(events: list[Event], rng: random.Random) -> list[Event]:
    """The same events with another written order: only the order inside an instant can change."""
    places = rng.sample(range(len(events)), len(events))
    return [{**e, "position": p} for e, p in zip(events, places, strict=True)]


def check_rewriting(one: Grouping, other: Grouping) -> list[str]:
    """What another written order may and may not change (ADR-0039): the instants, the form of
    every case and so who is order-dependent stay as they were; a sequence may differ only
    inside an instant, so no case moves unless it was order-dependent."""
    found: list[str] = []
    first, second = engine_view(one), engine_view(other)
    for key in ("forms", "never_a_step", "activities"):
        if first[key] != second[key]:
            found.append(f"{key} changed with the written order")
    if [c["instants"] for c in first["cases"]] != [c["instants"] for c in second["cases"]]:
        found.append("instants changed with the written order")
    if first["totals"]["order_dependent_cases"] != second["totals"]["order_dependent_cases"]:
        found.append("order-dependent cases changed with the written order")
    moved = [
        a["case_id"]
        for a, b in zip(first["cases"], second["cases"], strict=True)
        if a["variant_number"] is not None
        and a["instants"] is None
        and engine_sequence(one, a["variant_number"]) != engine_sequence(other, b["variant_number"])
    ]
    if moved:
        found.append(f"{len(moved)} cases that are not order-dependent changed sequence")
    return found


def engine_sequence(g: Grouping, number: int) -> list[int]:
    steps: list[int] = g.variants.row(number - 1, named=True)["steps"]
    return steps


def test_random_logs_with_fixed_seeds_give_the_same_grouping() -> None:
    rng = random.Random(20261221)  # noqa: S311
    compared = 0
    for _ in range(ROUNDS):
        log = random_log(rng)
        again = rewritten(log, rng)
        assert_agree(log, rng)
        assert_agree(again, rng)
        compared += 2
        problems = check_rewriting(
            group_events(engine_frame(log)), group_events(engine_frame(again))
        )
        assert problems == [], f"{problems}\nlog: {log}"
    assert compared == 2 * ROUNDS


def test_wide_random_logs_with_ties_in_their_counts_give_the_same_ranking() -> None:
    rng = random.Random(20261222)  # noqa: S311
    tied = 0
    for _ in range(WIDE_ROUNDS):
        log = random_log(rng, wide=True)
        again = rewritten(log, rng)
        assert_agree(log, rng)
        assert_agree(again, rng)
        tied += any(v["tied"] for v in group_events(engine_frame(log)).variants.to_dicts())
    # The logs are meant to tie; a sample that never ties would prove nothing about ranks.
    assert tied > WIDE_ROUNDS // 2


def test_the_random_logs_have_what_they_are_meant_to_have() -> None:
    """The generator is not vacuous: every feature of the constraints occurs, in many logs."""
    rng = random.Random(20261221)  # noqa: S311
    seen: Counter[str] = Counter()
    for _ in range(GENERATOR_ROUNDS):
        log = random_log(rng)
        g = group(log)
        other = group(rewritten(log, rng))
        seen["logs"] += 1
        seen["cases without a step"] += g["cases"] > g["cases_with_steps"]
        seen["order-dependent cases"] += g["order_dependent_cases"] > 0
        seen["ties"] += any(v["tied"] for v in g["variant_rows"])
        seen["repeated activities"] += any(
            len(set(v["steps"])) < len(v["steps"]) for v in g["variant_rows"]
        )
        seen["other events"] += bool(g["other_events"])
        seen["non-ASCII names"] += any(not r["activity"].isascii() for r in g["activity_rows"])
        seen["a written order that changes the variants"] += (
            g["variant_rows"] != other["variant_rows"]
        )
        seen["an activity that is never a step"] += bool(g["activities_never_completed"])
    for feature, count in seen.items():
        assert count >= 30, feature


# --- the committed datasets and fixtures ----------------------------------------------------------


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda folder: folder.name)
def test_committed_datasets_and_fixtures_give_the_same_grouping(folder: Path) -> None:
    events = read_events(folder / "events.csv")
    assert_agree(events)
    assert_agree(events, random.Random(1))  # noqa: S311


def test_there_are_nineteen_logs_to_compare() -> None:
    assert len(FOLDERS) == 19


# --- pairs inside the variants, against the transitions of the discovery engine ------------------


def transitions_disagree(events: list[Event], rng: random.Random | None = None) -> list[str]:
    """The steps of the log, given to the discovery engine as the events of an activity-only map,
    have as many transitions as the variants have pairs, weighted by their cases."""
    steps = [e for e in events if e["lifecycle"] in (None, "complete")]
    if not steps:
        return []
    if rng is not None:
        rng.shuffle(steps)
    graph = discover(engine_frame(steps), DiscoveryConfig(Projection.ACTIVITY))
    names = {node.id: node.activity for node in graph.nodes}
    seen = {
        (names[edge.source], names[edge.target]): (edge.occurrences, edge.cases)
        for edge in graph.edges
    }
    g = group_events(engine_frame(events))
    by_number = {row["number"]: row["activity"] for row in g.activities.iter_rows(named=True)}
    pairs: Counter[tuple[str, str]] = Counter()
    cases_with: Counter[tuple[str, str]] = Counter()
    starts: Counter[str] = Counter()
    ends: Counter[str] = Counter()
    for variant in g.variants.iter_rows(named=True):
        sequence = [by_number[n] for n in variant["steps"]]
        weight = variant["cases"]
        for pair in pairwise(sequence):
            pairs[pair] += weight
        for pair in set(pairwise(sequence)):
            cases_with[pair] += weight
        starts[sequence[0]] += weight
        ends[sequence[-1]] += weight
    found: list[str] = []
    wanted = {pair: (pairs[pair], cases_with[pair]) for pair in pairs}
    if seen != wanted:
        found.append(f"transitions: discovery {shortened(seen)}, variants {shortened(wanted)}")
    if {n.activity: n.starts for n in graph.nodes if n.starts} != dict(starts):
        found.append("first steps of the cases are not the discovery engine's starts")
    if {n.activity: n.ends for n in graph.nodes if n.ends} != dict(ends):
        found.append("last steps of the cases are not the discovery engine's ends")
    if {n.activity: n.occurrences for n in graph.nodes} != {
        row["activity"]: row["steps"] for row in g.activities.iter_rows(named=True) if row["steps"]
    }:
        found.append("steps of an activity are not the discovery engine's occurrences")
    return found


def test_pairs_inside_variants_are_the_transitions_that_discovery_finds_on_random_logs() -> None:
    rng = random.Random(20261223)  # noqa: S311
    for _ in range(ROUNDS):
        log = random_log(rng)
        found = transitions_disagree(log, rng)
        assert found == [], f"{found}\nlog: {log}"


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda folder: folder.name)
def test_pairs_inside_variants_are_the_transitions_that_discovery_finds_in_the_datasets(
    folder: Path,
) -> None:
    assert transitions_disagree(read_events(folder / "events.csv")) == []


# --- each check can fail ---------------------------------------------------------------------

LOG_WITH_A_TIE: list[Event] = [
    {"case_id": "c1", "activity": "B", "timestamp_us": 5, "lifecycle": None, "position": 0},
    {"case_id": "c1", "activity": "A", "timestamp_us": 5, "lifecycle": None, "position": 1},
    {"case_id": "c1", "activity": "C", "timestamp_us": 9, "lifecycle": "start", "position": 2},
    {"case_id": "c2", "activity": "A", "timestamp_us": 1, "lifecycle": None, "position": 0},
    {"case_id": "c3", "activity": "C", "timestamp_us": 1, "lifecycle": "start", "position": 0},
]


def test_a_log_that_both_sides_agree_on_is_reported_as_agreeing() -> None:
    assert disagreements(LOG_WITH_A_TIE) == []
    assert transitions_disagree(LOG_WITH_A_TIE) == []


@pytest.mark.parametrize(
    "spoil",
    [
        lambda g: replace(g, totals=replace(g.totals, steps=g.totals.steps + 1)),
        lambda g: replace(g, variants=g.variants.with_columns(pl.col("position").reverse())),
        lambda g: replace(g, variants=g.variants.with_columns(pl.col("tied").not_())),
        lambda g: replace(
            g, cases=g.cases.with_columns(pl.lit(None, pl.List(pl.Int32)).alias("instants"))
        ),
        lambda g: replace(g, cases=g.cases.with_columns(pl.col("started_us") + 1)),
        lambda g: replace(g, activities=g.activities.with_columns(pl.col("other_events") + 1)),
    ],
    ids=["total", "position", "tie flag", "instants", "case start", "other events"],
)
def test_a_spoiled_grouping_is_reported(spoil: Callable[[Grouping], Grouping]) -> None:
    engine = spoil(group_events(engine_frame(LOG_WITH_A_TIE)))
    ours, theirs = engine_view(engine), reference_view(group(LOG_WITH_A_TIE))
    assert any(ours[key] != theirs[key] for key in ours)
