"""The variant cluster engine against the independent reference (Phase 05, check after T9).

The reference (``variants_reference``) is a slow, literal reading of ADR-0042: the textbook table
of distances, every variant compared with every representative that exists so far, one threshold
at a time. The engine measures distances by furthest-reaching diagonals, only against variants
that are a representative at some threshold, and bounded above the largest threshold. They are
given the same variants, and the budgets, the variants left out and why, the representative and
the distance of every member at every threshold, and every difference have to be the same (AC-8).

The engine's own invariants cannot see two mistakes: a member that did not join the nearest
representative (or not the first of the nearest), and a variant that became a representative
although an earlier one was within the threshold. This check has to, so it compares the whole
assignment and not a property of it, and the random variants are made so that both mistakes
change the answer (see the test of the generator).

Three kinds of input, all from fixed seeds or committed files:

- random tables of variants with near-identical sequences, ties in counts and in distances,
  repeated activities, swaps, sequences over the step budget, variants under the count that the
  budget asks for and too few variants, with activity numbers that are not 1, 2, 3 and numbers
  and positions that are not in the same order, handed to the engine in a shuffled row order;
- random pairs of sequences, for the distance (bounded and not) and for the difference;
- the committed datasets and the fifteen hand-calculated fixtures, with the default budgets and
  with two small ones, and the difference of every member from its representative.
"""

import random
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from variants_reference import Event, read_events
from variants_reference import cluster as reference_cluster
from variants_reference import difference as reference_difference
from variants_reference import distance as reference_distance
from variants_reference import group as reference_group

from pulse.modules.variants.engine import group as group_events
from pulse.modules.variants.engine.clustering import (
    PARTS,
    THRESHOLDS,
    Clustering,
    Count,
    cluster,
    violations,
)
from pulse.modules.variants.engine.distance import (
    as_texts,
    bounded_distance,
    difference,
    edit_distance,
)

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FOLDERS = sorted(
    [path for path in (SYNTHETIC / "variant-fixtures").iterdir() if (path / "events.csv").is_file()]
    + [SYNTHETIC / name for name in ("itsm-tiny", "itsm-small", "o2c-small", "onboarding-small")]
)
# Budgets: the default, and two that leave variants out of the committed logs.
BUDGETS = ((1000, 200), (5, 6), (2, 3))
# The gate runs these numbers; the number of the first, larger run is in the handoff report.
ROUNDS = 4000
PAIR_ROUNDS = 4000
GENERATOR_ROUNDS = 800  # the reference alone is fast

# Activity numbers that are not 1, 2, 3: the engine writes a step as a character by the order in
# which it is met, and must not depend on the number.
ALPHABET = [1, 2, 3, 4, 5, 40, 1000, 70_000, 1_114_111, 2_000_000]
CASES = (1, 1, 1, 2, 2, 3, 5, 8)


# --- the random variants, and both results as plain values ----------------------------------------


def mutated(rng: random.Random, steps: list[int], symbols: list[int]) -> list[int]:
    """One operation of the edit distance, or a swap of two neighbours (two operations)."""
    out = list(steps)
    kind = rng.choice(("add", "remove", "replace", "swap"))
    place = rng.randrange(len(out) + 1)
    if kind == "add":
        out.insert(place, rng.choice(symbols))
    elif kind == "remove" and len(out) > 1:
        out.pop(min(place, len(out) - 1))
    elif kind == "replace":
        out[min(place, len(out) - 1)] = rng.choice(symbols)
    elif kind == "swap" and len(out) > 1:
        i = min(place, len(out) - 2)
        out[i], out[i + 1] = out[i + 1], out[i]
    return out


def random_variants(rng: random.Random) -> tuple[list[dict[str, Any]], int, int]:
    """Variants as the engine reads them (number, position, cases, steps) and the two budgets.

    Sequences are a few bases changed by up to three operations, so many are within three
    operations of one another and a few are further. Numbers and positions are independent
    permutations: the engine must read the position, and nothing else, as the ranking.
    """
    symbols = rng.sample(ALPHABET, rng.choice((1, 2, 2, 3, 3, 4)))
    bases = [
        [rng.choice(symbols) for _ in range(rng.randrange(1, 8))]
        for _ in range(rng.randrange(1, 4))
    ]
    wanted = rng.choice((0, 1, 2, 3, 5, 8, 12, 12, 20, 30))
    found: set[tuple[int, ...]] = set()
    for _ in range(wanted * 3):
        steps = rng.choice(bases)
        for _ in range(rng.choice((0, 1, 1, 2, 2, 3, 4))):
            steps = mutated(rng, steps, symbols)
        found.add(tuple(steps))
        if len(found) == wanted:
            break
    max_steps = rng.choice((200, 200, 3, 5, 7, 9))
    max_variants = rng.choice((1000, 1000, 2, 3, 4, 6, 10))
    sequences = sorted(found)
    order = rng.sample(range(len(sequences)), len(sequences))
    cases = {s: rng.choice(CASES) for s in sequences}
    ranked = sorted(sequences, key=lambda s: (-cases[s], order[sequences.index(s)]))
    numbers = rng.sample(range(1, 4 * len(sequences) + 1), len(sequences))
    rows = [
        {
            "number": numbers[sequences.index(s)],
            "position": ranked.index(s) + 1,
            "cases": cases[s],
            "steps": list(s),
        }
        for s in sequences
    ]
    return rows, max_variants, max_steps


def engine_table(rows: list[dict[str, Any]], rng: random.Random | None = None) -> pl.DataFrame:
    shuffled = list(rows)
    if rng is not None:
        rng.shuffle(shuffled)
    return pl.DataFrame(
        [(r["number"], r["position"], r["cases"], r["steps"]) for r in shuffled],
        schema={
            "number": pl.Int32,
            "position": pl.Int32,
            "cases": pl.Int32,
            "steps": pl.List(pl.Int32),
        },
        orient="row",
    )


def no_progress() -> None:
    """For the calls that do not look at the progress."""


def engine_view(c: Clustering) -> dict[str, Any]:
    members: dict[int, dict[int, tuple[int, int]]] = {}
    order: list[tuple[int, int]] = []
    for max_edits, number, head, distance in c.members.select(
        "max_edits", "variant_number", "representative", "distance"
    ).iter_rows():
        members.setdefault(max_edits, {})[number] = (head, distance)
        order.append((max_edits, number))
    return {
        "min_cases": c.min_cases,
        "unavailable": c.unavailable,
        "scope": {part: (c.scope[part].variants, c.scope[part].cases) for part in PARTS},
        "excluded": {
            reason: c.left_out.filter(pl.col("reason") == reason)
            .get_column("variant_number")
            .to_list()
            for reason in ("too_long", "too_rare", "alone")
        },
        "members": members,
        "member rows in order": order,
    }


def reference_view(r: dict[str, Any]) -> dict[str, Any]:
    members = {
        t: {row["variant_number"]: (row["representative"], row["distance"]) for row in rows}
        for t, rows in r["members"].items()
    }
    return {
        "min_cases": r["min_cases"],
        "unavailable": r["unavailable"],
        "scope": {
            part: (r["scope"][part]["variants"], r["scope"][part]["cases"]) for part in PARTS
        },
        "excluded": r["excluded"],
        "members": members,
        "member rows in order": [(t, n) for t in sorted(members) for n in sorted(members[t])],
    }


def shortened(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 300 else text[:300] + "..."


def disagreements(
    rows: list[dict[str, Any]], max_variants: int, max_steps: int, rng: random.Random | None = None
) -> list[str]:
    """Where the engine and the reference differ on these variants and budgets."""
    table = engine_table(rows, rng)
    engine = cluster(table, max_variants, max_steps, no_progress)
    found: list[str] = []
    if problems := violations(engine, table):  # the engine's own gate holds
        found.append(f"engine invariants: {problems}")
    ours = engine_view(engine)
    theirs = reference_view(reference_cluster(rows, max_variants, max_steps))
    for key in ours:
        if ours[key] != theirs[key]:
            found.append(
                f"{key}: engine {shortened(ours[key])}, reference {shortened(theirs[key])}"
            )
    return found


def smallest(rows: list[dict[str, Any]], max_variants: int, max_steps: int) -> list[dict[str, Any]]:
    """Variants removed one at a time while the two sides still differ: the report of a failure."""
    current = list(rows)
    shrunk = True
    while shrunk:
        shrunk = False
        for place in range(len(current)):
            trial = current[:place] + current[place + 1 :]
            if trial and disagreements(trial, max_variants, max_steps):
                current, shrunk = trial, True
                break
    return current


def assert_agree(
    rows: list[dict[str, Any]], max_variants: int, max_steps: int, rng: random.Random | None = None
) -> None:
    found = disagreements(rows, max_variants, max_steps, rng)
    if found:
        raise AssertionError(
            f"{found[:3]}\nbudgets: {max_variants} variants, {max_steps} steps\n"
            f"smallest variants that show it: {smallest(rows, max_variants, max_steps)}"
        )


def test_random_variants_with_fixed_seeds_give_the_same_clusters() -> None:
    rng = random.Random(20261231)  # noqa: S311
    compared = 0
    for _ in range(ROUNDS):
        rows, max_variants, max_steps = random_variants(rng)
        if not rows:
            continue
        assert_agree(rows, max_variants, max_steps, rng)
        compared += 1
    assert compared >= ROUNDS - ROUNDS // 8


def test_the_random_variants_have_what_they_are_meant_to_have() -> None:
    """The generator is not vacuous: every feature that can hide a mistake occurs, in many tables.

    The two mistakes that the engine's invariants cannot find are each a difference of the
    answer on the logs that count as ``nearest not first`` and ``earlier within threshold``.
    """
    rng = random.Random(20261231)  # noqa: S311
    seen: Counter[str] = Counter()
    for _ in range(GENERATOR_ROUNDS):
        rows, max_variants, max_steps = random_variants(rng)
        if not rows:
            continue
        result = reference_cluster(rows, max_variants, max_steps)
        seen["tables"] += 1
        seen["variants too long"] += bool(result["excluded"]["too_long"])
        seen["variants too rare"] += bool(result["excluded"]["too_rare"])
        seen["a variant alone"] += bool(result["excluded"]["alone"])
        seen["no clusters: too few variants"] += result["unavailable"] == "too_few_variants"
        seen["no clusters: too many distinct"] += result["unavailable"] == "too_many_distinct"
        seen["counts that tie"] += len({r["cases"] for r in rows}) < len(rows)
        seen["a count to reach above 1"] += result["min_cases"] > 1
        if result["unavailable"]:
            continue
        by_number = {r["number"]: r for r in rows}
        for threshold, placed in result["members"].items():
            heads = {p["variant_number"] for p in placed if p["distance"] == 0}
            seen["a member at the largest distance"] += any(
                p["distance"] == threshold for p in placed
            )
            seen["a variant that represents"] += bool(heads)
            for head in heads:
                alike = [
                    by_number[p["variant_number"]]["steps"]
                    for p in placed
                    if p["representative"] == head and p["distance"] > 0
                ]
                seen["two members of one cluster twice the threshold apart"] += any(
                    reference_distance(x, y) == 2 * threshold
                    for i, x in enumerate(alike)
                    for y in alike[i + 1 :]
                )
            for p in placed:
                if p["distance"] == 0:
                    continue
                v = by_number[p["variant_number"]]
                near = [
                    (
                        reference_distance(v["steps"], by_number[h]["steps"]),
                        by_number[h]["position"],
                    )
                    for h in heads
                    if by_number[h]["position"] < v["position"]
                ]
                within = sorted(n for n in near if n[0] <= threshold)
                if len(within) > 1:
                    seen["more than one representative within the threshold"] += 1
                    seen["the nearest is not the first"] += min(near, key=lambda n: n[1]) != min(
                        within
                    )
                    seen["a tie in distance between representatives"] += (
                        sum(n[0] == within[0][0] for n in within) > 1
                    )
        seen["a member at 1 that represents at 2"] += any(
            a["distance"] > 0 and b["distance"] == 0
            for a, b in zip(result["members"][1], result["members"][2], strict=True)
        )
        seen["a member at 2 that represents at 1"] += any(
            a["distance"] == 0 and b["distance"] > 0
            for a, b in zip(result["members"][1], result["members"][2], strict=True)
        )
        seen["swapped steps two operations apart"] += any(
            reference_distance(a["steps"], b["steps"]) == 2
            and sorted(a["steps"]) == sorted(b["steps"])
            and len(a["steps"]) == len(b["steps"])
            for a in rows
            for b in rows
            if a is not b
        )
    for feature, count in seen.items():
        assert count >= 30, f"{feature}: {count}"
    assert len(seen) == 17  # no feature is missing from the count, so none can pass unseen


# --- distances and differences of random pairs ----------------------------------------------------


def random_pair(rng: random.Random) -> tuple[list[int], list[int]]:
    symbols = rng.sample(ALPHABET, rng.choice((1, 2, 3, 4)))
    a = [rng.choice(symbols) for _ in range(rng.randrange(0, 10))]
    b = list(a)
    for _ in range(rng.choice((0, 1, 2, 3, 4, 6, 12))):
        b = mutated(rng, b, symbols) if b else [rng.choice(symbols)]
    if rng.random() < 0.2:
        b = [rng.choice(symbols) for _ in range(rng.randrange(0, 12))]
    return a, b


def pair_disagreements(a: list[int], b: list[int]) -> list[str]:
    """The distance, bounded at every limit that matters and not bounded, and the difference."""
    found: list[str] = []
    wanted = reference_distance(a, b)
    first, second = as_texts((a, b))
    for limit in (0, 1, 2, 3, 4, 7):
        if bounded_distance(first, second, limit) != min(wanted, limit + 1):
            found.append(f"bounded distance at {limit}")
        if bounded_distance(second, first, limit) != min(wanted, limit + 1):
            found.append(f"bounded distance backwards at {limit}")
    if edit_distance(a, b) != wanted or edit_distance(b, a) != wanted:
        found.append("distance")
    ours = [
        {
            "op": c.op,
            "from_step": c.from_step,
            "from_activity": c.from_activity,
            "to_step": c.to_step,
            "to_activity": c.to_activity,
        }
        for c in difference(a, b)
    ]
    if ours != reference_difference(a, b)["changes"]:
        found.append(f"difference: engine {shortened(ours)}")
    return found


def test_random_pairs_give_the_same_distances_and_differences() -> None:
    rng = random.Random(20261232)  # noqa: S311
    for _ in range(PAIR_ROUNDS):
        a, b = random_pair(rng)
        found = pair_disagreements(a, b)
        assert found == [], f"{found}\nfrom: {a}\nto: {b}"


# --- the committed datasets and fixtures ----------------------------------------------------------


def engine_variants(events: list[Event]) -> pl.DataFrame:
    frame = pl.DataFrame(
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
    return group_events(frame).variants


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda folder: folder.name)
def test_committed_datasets_and_fixtures_give_the_same_clusters(folder: Path) -> None:
    events = read_events(folder / "events.csv")
    rows = reference_group(events)["variant_rows"]
    table = engine_variants(events)
    assert table.height == len(rows)
    for max_variants, max_steps in BUDGETS:
        assert_agree(
            [{k: r[k] for k in ("number", "position", "cases", "steps")} for r in rows],
            max_variants,
            max_steps,
        )
        engine = cluster(table, max_variants, max_steps, no_progress)
        assert violations(engine, table) == []
        # The differences that the page shows: each member from its representative.
        by_number = {r["number"]: r["steps"] for r in rows}
        for _, number, head, _ in engine.members.iter_rows():
            if number != head:
                assert pair_disagreements(by_number[head], by_number[number]) == []


def test_there_are_nineteen_logs_to_compare() -> None:
    assert len(FOLDERS) == 19


def test_the_budgets_of_the_datasets_leave_variants_out_somewhere() -> None:
    """A small budget that never leaves a variant out would prove nothing about exclusions."""
    left = Counter[str]()
    for folder in FOLDERS:
        rows = reference_group(read_events(folder / "events.csv"))["variant_rows"]
        for max_variants, max_steps in BUDGETS[1:]:
            excluded = reference_cluster(rows, max_variants, max_steps)["excluded"]
            for reason, numbers in excluded.items():
                left[reason] += bool(numbers)
    assert all(left[reason] >= 3 for reason in ("too_long", "too_rare", "alone")), left


# --- each check can fail --------------------------------------------------------------------------

TABLE: list[dict[str, Any]] = [
    {"number": 1, "position": 1, "cases": 5, "steps": [1, 2, 3]},
    {"number": 2, "position": 2, "cases": 4, "steps": [1, 3, 2]},
    {"number": 3, "position": 3, "cases": 3, "steps": [1, 2]},
    {"number": 4, "position": 4, "cases": 2, "steps": [1, 2, 3, 4]},
    {"number": 5, "position": 5, "cases": 1, "steps": [4, 4, 4, 4, 4, 4, 4]},
    {"number": 6, "position": 6, "cases": 1, "steps": [4, 4, 4, 4]},
]


def test_a_table_that_both_sides_agree_on_is_reported_as_agreeing() -> None:
    assert disagreements(TABLE, 1000, 200) == []
    assert disagreements(TABLE, 4, 6) == []
    assert pair_disagreements([1, 2, 3], [3, 2, 1, 1]) == []


def swapped(c: Clustering, row: int, **values: int) -> Clustering:
    """The clustering with some columns of one member row set to other values."""
    rows = c.members.to_dicts()
    rows[row] = {**rows[row], **values}
    return replace(c, members=pl.DataFrame(rows, schema=c.members.schema))


def row_of(c: Clustering, threshold: int, number: int) -> int:
    rows = c.members.with_row_index("row").filter(
        (pl.col("max_edits") == threshold) & (pl.col("variant_number") == number)
    )
    return int(rows.get_column("row")[0])


SPOILS: list[tuple[str, Callable[[Clustering], Clustering]]] = [
    ("count to reach", lambda c: replace(c, min_cases=c.min_cases + 1)),
    ("reason", lambda c: replace(c, unavailable="too_many_distinct")),
    ("scope", lambda c: replace(c, scope={**c.scope, "too_rare": Count(7, 7)})),
    (
        "left out",
        lambda c: replace(c, left_out=c.left_out.with_columns(reason=pl.col("reason").reverse())),
    ),
    ("representative", lambda c: swapped(c, 6, representative=99)),
    ("distance", lambda c: swapped(c, 5, distance=1)),
    ("order of rows", lambda c: replace(c, members=c.members.reverse())),
    ("a member left out", lambda c: replace(c, members=c.members.head(c.members.height - 1))),
]


@pytest.mark.parametrize("spoil", [s for _, s in SPOILS], ids=[name for name, _ in SPOILS])
def test_a_spoiled_clustering_is_reported(spoil: Callable[[Clustering], Clustering]) -> None:
    engine = spoil(cluster(engine_table(TABLE), 4, 6, no_progress))
    ours = engine_view(engine)
    theirs = reference_view(reference_cluster(TABLE, 4, 6))
    assert any(ours[key] != theirs[key] for key in ours)


# X and Y are three apart, so both represent at 2 operations. V is two from X and one from Y.
# W is one from X. The engine's invariants hold for the two wrong answers below.
MISTAKES: list[dict[str, Any]] = [
    {"number": 1, "position": 1, "cases": 5, "steps": [1, 1, 1, 1]},
    {"number": 2, "position": 2, "cases": 4, "steps": [1, 2, 2, 2]},
    {"number": 3, "position": 3, "cases": 3, "steps": [1, 1, 2, 2]},
    {"number": 4, "position": 4, "cases": 2, "steps": [1, 1, 1, 2]},
]


def test_the_two_mistakes_that_the_invariants_miss_are_reported() -> None:
    """A member that joins the first representative within the threshold and not the nearest,
    and a variant that becomes a representative although an earlier one is within the
    threshold: each passes the engine's invariants, and each differs from the reference."""
    table = engine_table(MISTAKES)
    right = cluster(table, 1000, 200, no_progress)
    assert disagreements(MISTAKES, 1000, 200) == []
    members = engine_view(right)["members"]
    assert members[2][3] == (2, 1)  # the nearest of the two, and not the first
    assert members[1][4] == (1, 1)
    not_the_nearest = swapped(right, row_of(right, 2, 3), representative=1, distance=2)
    not_a_member = swapped(right, row_of(right, 1, 4), representative=4, distance=0)
    for wrong in (not_the_nearest, not_a_member):
        assert violations(wrong, table) == []
        assert engine_view(wrong)["members"] != members


def test_the_thresholds_are_those_of_the_record() -> None:
    assert THRESHOLDS == (1, 2, 3)
