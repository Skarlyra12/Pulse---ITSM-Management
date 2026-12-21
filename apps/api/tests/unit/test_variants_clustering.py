"""The variant cluster engine: distances, representatives, budgets, differences, its canonical
form and its invariants (ADR-0042, ADR-0040).

Expected values are worked out by hand from the sequences, or by a slow and literal reading of
the record in this file, never copied from the engine.
"""

import csv
import json
import random
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pulse.modules.variants.engine import group
from pulse.modules.variants.engine.clustering import (
    ALGORITHM,
    ALGORITHM_VERSION,
    MEMBER_SCHEMA,
    THRESHOLDS,
    Clustering,
    Count,
    Part,
    canonical,
    checksum,
    cluster,
    violations,
)
from pulse.modules.variants.engine.distance import (
    Change,
    as_texts,
    bounded_distance,
    difference,
    edit_distance,
)

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "variant-fixtures"


def expected_of(fixture: str) -> dict[str, Any]:
    expected: dict[str, Any] = json.loads((FIXTURES / fixture / "expected.json").read_text())
    return expected


def no_progress() -> None:
    """For the calls that do not look at the progress."""


def numbers(letters: str) -> list[int]:
    """A sequence written as letters: A is activity 1, B is 2, and so on."""
    return [ord(letter) - ord("A") + 1 for letter in letters]


def table(counts: dict[str, int]) -> pl.DataFrame:
    """The variants of a grouping, from their sequences and cases, numbered and ranked as
    ADR-0039 says."""
    number = {steps: place for place, steps in enumerate(sorted(counts), start=1)}
    ranked = sorted(counts, key=lambda steps: (-counts[steps], steps))
    return pl.DataFrame(
        [
            (number[steps], position, counts[steps], numbers(steps))
            for position, steps in enumerate(ranked, start=1)
        ],
        schema={
            "number": pl.Int32,
            "position": pl.Int32,
            "cases": pl.Int32,
            "steps": pl.List(pl.Int32),
        },
        orient="row",
    ).sort("number")


def checked(variants: pl.DataFrame, max_variants: int = 1000, max_steps: int = 200) -> Clustering:
    """The clustering, after its invariants held."""
    clustering = cluster(variants, max_variants, max_steps, no_progress)
    assert violations(clustering, variants) == []
    return clustering


def clusters(counts: dict[str, int], threshold: int) -> dict[str, tuple[str, int]]:
    """The representative and distance of each sequence at one threshold, as letters."""
    written = dict(enumerate(sorted(counts), start=1))
    return {
        written[number]: (written[head], distance)
        for max_edits, number, head, distance in checked(table(counts)).members.iter_rows()
        if max_edits == threshold
    }


def left_out(clustering: Clustering, reason: str) -> list[int]:
    rows = clustering.left_out.filter(pl.col("reason") == reason)
    return rows.get_column("variant_number").to_list()


def textbook(a: Sequence[int], b: Sequence[int]) -> int:
    """The distance as every textbook has it: a table of all beginnings of both sequences."""
    above = list(range(len(b) + 1))
    for i, step in enumerate(a, start=1):
        row = [i]
        for j, other in enumerate(b, start=1):
            row.append(min(above[j] + 1, row[j - 1] + 1, above[j - 1] + (step != other)))
        above = row
    return above[-1]


# --- distances -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "operations"),
    [
        ("", "", 0),
        ("ABCD", "ABCD", 0),
        ("", "ABC", 3),
        ("ABC", "", 3),
        ("ABCD", "ABD", 1),
        ("ABCD", "ABCDD", 1),
        ("ABCD", "ABXD", 1),
        ("ABCD", "ACBD", 2),  # a swap is two operations
        ("KITTEN", "SITTING", 3),
        ("AAAA", "BBBB", 4),
        ("ABCDEF", "BCDEFA", 2),
    ],
)
def test_distances_worked_out_by_hand(a: str, b: str, operations: int) -> None:
    assert edit_distance(numbers(a), numbers(b)) == operations
    assert edit_distance(numbers(b), numbers(a)) == operations
    assert textbook(numbers(a), numbers(b)) == operations


def changed(rng: random.Random, steps: list[int], operations: int, activities: int) -> list[int]:
    """The sequence after at most this many random operations."""
    result = list(steps)
    for _ in range(operations):
        place = rng.randint(0, len(result))
        kept = result[place + 1 :] if rng.random() < 0.5 else result[place:]
        added = [rng.randint(1, activities)] if rng.random() < 0.7 else []
        result = result[:place] + added + kept
    return result


def bounded(a: Sequence[int], b: Sequence[int], limit: int) -> int:
    first, second = as_texts([a, b])
    return bounded_distance(first, second, limit)


LENGTHS = (0, 1, 2, 7, 8, 9, 63, 64, 65, 200)


@pytest.mark.parametrize("length", LENGTHS)
def test_the_distance_is_the_textbook_distance(length: int) -> None:
    """Around the lengths at which the slices that are compared double, and at the budget."""
    rng = random.Random(length)  # noqa: S311
    for activities in (1, 2, 12):
        a = [rng.randint(1, activities) for _ in range(length)]
        others = [[rng.randint(1, activities) for _ in range(other)] for other in LENGTHS]
        others += [changed(rng, a, operations, activities) for operations in range(10)]
        for b in others:
            expected = textbook(a, b)
            assert edit_distance(a, b) == expected
            for limit in (0, 1, 3):
                assert bounded(a, b, limit) == min(expected, limit + 1)


@pytest.mark.parametrize("activities", [1, 2, 12])
def test_distances_after_a_few_edits_are_the_textbook_distance(activities: int) -> None:
    """Near the limit, where a mistake would change a cluster."""
    rng = random.Random(activities)  # noqa: S311
    seen = set()
    for _ in range(400):
        a = [rng.randint(1, activities) for _ in range(rng.choice((0, 1, 5, 7, 8, 9, 16, 30)))]
        b = changed(rng, a, rng.randint(0, 6), activities)
        expected = min(textbook(a, b), 4)
        assert bounded(a, b, 3) == bounded(b, a, 3) == expected
        seen.add(expected)
    assert seen == {0, 1, 2, 3, 4}


@pytest.mark.parametrize("limit", [0, 1, 2, 3])
def test_lengths_that_differ_by_the_limit_and_by_one_more(limit: int) -> None:
    sequences: list[list[int]] = [[], [1], [1, 2, 3, 4, 5, 6, 7, 8]]
    longer = [9] * limit
    for steps in sequences:
        assert bounded(steps, steps + longer, limit) == limit
        assert bounded(longer + steps, steps, limit) == limit
        assert bounded(steps, [*steps, *longer, 9], limit) == limit + 1
        assert bounded([*longer, 9, *steps], steps, limit) == limit + 1
    # The lengths need every operation, so a replaced step is one too many.
    assert bounded([1, 2, 3], [1, 8, 3] + [9] * limit, limit) == limit + 1


def test_activities_become_characters_by_number_met_and_not_by_number() -> None:
    """The highest number that the table can hold is far above the last character."""
    highest = 2**31 - 1
    assert as_texts([[highest, 7, highest], [], [7, 5]]) == ["\0\1\0", "", "\1\2"]
    assert edit_distance([highest, 7], [highest - 1, 7]) == 1
    # Three hundred activities do not fit in one byte, and are still all different.
    many = list(range(300))
    assert edit_distance(many, [*many[:255], *many[256:]]) == 1
    assert edit_distance(many, [*many[:256], 0, *many[257:]]) == 1


short_sequences = st.lists(st.integers(1, 3), max_size=9)


@given(short_sequences, short_sequences, st.integers(0, 5))
@settings(max_examples=500, deadline=None)
def test_random_distances_are_the_textbook_distance(a: list[int], b: list[int], limit: int) -> None:
    expected = textbook(a, b)

    assert edit_distance(a, b) == edit_distance(b, a) == expected
    assert (expected == 0) == (a == b)
    assert bounded(a, b, limit) == min(expected, limit + 1)


# --- differences ---------------------------------------------------------------------------


def in_words(changes: list[Change]) -> list[str]:
    """A difference as the fixtures write it."""

    def letter(activity: int | None) -> str:
        return "" if activity is None else chr(ord("A") + activity - 1)

    return [
        f"keep {letter(change.from_activity)}"
        if change.op == "keep"
        else " ".join(
            filter(None, [change.op, letter(change.from_activity), letter(change.to_activity)])
        )
        for change in changes
    ]


@pytest.mark.parametrize(
    ("a", "b", "changes"),
    [tuple(row) for row in expected_of("clusters")["differences"]],
)
def test_the_differences_of_the_fixture(a: str, b: str, changes: list[str]) -> None:
    assert in_words(difference(numbers(a), numbers(b))) == changes


@pytest.mark.parametrize(
    ("a", "b", "changes"),
    [
        ("", "", []),
        ("", "AB", ["add A", "add B"]),
        ("AB", "", ["remove A", "remove B"]),
        ("AB", "BA", ["replace A B", "replace B A"]),
        # Removing first and adding first both take two operations: removing comes first.
        ("ABA", "BAB", ["remove A", "keep B", "keep A", "add B"]),
        # Replacing the first step and removing it both take two: replacing comes first.
        ("ABC", "DC", ["replace A D", "remove B", "keep C"]),
    ],
)
def test_the_first_line_that_applies_is_taken(a: str, b: str, changes: list[str]) -> None:
    assert in_words(difference(numbers(a), numbers(b))) == changes


def test_a_change_names_the_step_on_both_sides_from_one() -> None:
    assert difference([7, 8, 9, 6], [7, 9, 6, 5]) == [
        Change("keep", 1, 7, 1, 7),
        Change("remove", 2, 8, None, None),
        Change("keep", 3, 9, 2, 9),
        Change("keep", 4, 6, 3, 6),
        Change("add", None, None, 4, 5),
    ]
    assert difference([1], [2]) == [Change("replace", 1, 1, 1, 2)]


def assert_difference_is_sound(a: list[int], b: list[int]) -> None:
    changes = difference(a, b)
    # Applying the lines to the first sequence gives the second one, step for step.
    rebuilt: list[int] = []
    for change in changes:
        if change.op == "keep":
            assert change.from_step is not None
            rebuilt.append(a[change.from_step - 1])
        elif change.op != "remove":
            assert change.to_activity is not None
            rebuilt.append(change.to_activity)
    assert rebuilt == b
    assert [change.from_step for change in changes if change.op != "add"] == list(
        range(1, len(a) + 1)
    )
    assert [change.from_activity for change in changes if change.op != "add"] == a
    assert [change.to_step for change in changes if change.op != "remove"] == list(
        range(1, len(b) + 1)
    )
    operations = [change for change in changes if change.op != "keep"]
    assert len(operations) == textbook(a, b)
    assert all(change.from_activity != change.to_activity for change in operations)


@given(short_sequences, short_sequences)
@settings(max_examples=500, deadline=None)
def test_a_difference_rebuilds_the_second_sequence_in_the_fewest_operations(
    a: list[int], b: list[int]
) -> None:
    assert_difference_is_sound(a, b)


def test_a_difference_at_the_budget_of_steps() -> None:
    rng = random.Random(42)  # noqa: S311
    a = [rng.randint(1, 12) for _ in range(200)]
    assert_difference_is_sound(a, [rng.randint(1, 12) for _ in range(200)])
    assert_difference_is_sound(a, changed(rng, a, 5, 12))


# --- the hand-calculated fixtures ----------------------------------------------------------


def variants_of(name: str) -> pl.DataFrame:
    with (FIXTURES / name / "events.csv").open(newline="") as handle:
        rows = [
            (
                row["case_id"],
                row["activity"],
                row["lifecycle"] or None,
                datetime.fromisoformat(row["timestamp"]).astimezone(UTC),
                position,
            )
            for position, row in enumerate(csv.DictReader(handle), start=1)
        ]
    events = pl.DataFrame(
        rows,
        schema={
            "case_id": pl.String,
            "activity": pl.String,
            "lifecycle": pl.String,
            "timestamp": pl.Datetime("us", "UTC"),
            "source_sequence": pl.Int64,
        },
        orient="row",
    )
    return group(events).variants


CLUSTERINGS = [
    pytest.param(name, expected, id=f"{name}-{expected['max_variants']}-{expected['max_steps']}")
    for name in ("all-distinct", "clusters", "one-left", "rework")
    for expected in expected_of(name)["clusterings"]
]


def test_every_clustering_of_the_fixtures_is_covered() -> None:
    stated = [
        path.parent.name
        for path in sorted(FIXTURES.glob("*/expected.json"))
        for _ in expected_of(path.parent.name).get("clusterings", [])
    ]
    assert stated == ["all-distinct"] * 2 + ["clusters"] * 3 + ["one-left"] * 2 + ["rework"]
    assert len(CLUSTERINGS) == len(stated)


@pytest.mark.parametrize(("name", "expected"), CLUSTERINGS)
def test_the_clustering_is_that_of_the_fixture(name: str, expected: dict[str, Any]) -> None:
    variants = variants_of(name)
    clustering = checked(variants, expected["max_variants"], expected["max_steps"])

    # The fixtures name a variant by its position.
    position = dict(variants.select("number", "position").iter_rows())
    members: dict[str, dict[str, list[int]]] = {}
    for max_edits, number, head, distance in clustering.members.iter_rows():
        members.setdefault(str(max_edits), {})[str(position[number])] = [position[head], distance]
    assert members == expected.get("members", {})
    assert clustering.unavailable == expected.get("unavailable")
    assert clustering.min_cases == expected["min_cases"]
    for reason in ("too_long", "too_rare", "alone"):
        found = [position[number] for number in left_out(clustering, reason)]
        assert found == expected.get(reason, [])


# --- representatives -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("counts", "representative"),
    [
        # ABFD is one operation from both, and they are two apart. The first in ranking
        # position is chosen, whichever number it has.
        ({"ABCD": 5, "AEFD": 4, "ABFD": 1}, "ABCD"),
        ({"ABCD": 4, "AEFD": 5, "ABFD": 1}, "AEFD"),
        # With equal counts the ranking follows the sequence.
        ({"ABCD": 4, "AEFD": 4, "ABFD": 1}, "ABCD"),
    ],
)
def test_a_tie_between_two_representatives_goes_to_the_first(
    counts: dict[str, int], representative: str
) -> None:
    assert clusters(counts, 1) == {
        "ABCD": ("ABCD", 0),
        "AEFD": ("AEFD", 0),
        "ABFD": (representative, 1),
    }


def test_the_nearest_representative_is_chosen_before_the_first() -> None:
    """AABB is two operations from AAAA and one from ABBB, which are three apart."""
    counts = {"AAAA": 5, "ABBB": 4, "AABB": 3}

    assert clusters(counts, 1)["AABB"] == ("ABBB", 1)
    assert clusters(counts, 2) == {"AAAA": ("AAAA", 0), "ABBB": ("ABBB", 0), "AABB": ("ABBB", 1)}
    # At three operations ABBB is a member itself, so AABB can only join AAAA.
    assert clusters(counts, 3) == {"AAAA": ("AAAA", 0), "ABBB": ("AAAA", 3), "AABB": ("AAAA", 2)}


def test_two_members_can_be_twice_the_threshold_apart() -> None:
    """What a cluster does not guarantee."""
    counts = {"ABCD": 5, "XBCD": 2, "ABCY": 1}

    assert clusters(counts, 1) == {"ABCD": ("ABCD", 0), "XBCD": ("ABCD", 1), "ABCY": ("ABCD", 1)}
    assert edit_distance(numbers("XBCD"), numbers("ABCY")) == 2


def test_a_member_is_never_a_representative() -> None:
    """AB joins A, so ABC, one operation from AB and two from A, starts a cluster of its own."""
    assert clusters({"A": 3, "AB": 2, "ABC": 1}, 1) == {
        "A": ("A", 0),
        "AB": ("A", 1),
        "ABC": ("ABC", 0),
    }


def test_variants_beyond_every_threshold_stay_apart() -> None:
    for threshold in THRESHOLDS:
        found = clusters({"ABCD": 2, "WXYZ": 1}, threshold)
        assert found == {"ABCD": ("ABCD", 0), "WXYZ": ("WXYZ", 0)}


@st.composite
def groupings(draw: st.DrawFn) -> dict[str, int]:
    """Short sequences of few activities, so that many are near each other and tie."""
    return draw(
        st.dictionaries(
            st.text(alphabet="ABC", min_size=1, max_size=6), st.integers(1, 4), max_size=14
        )
    )


def by_the_record(
    ranked: list[tuple[int, list[int]]], threshold: int
) -> list[tuple[int, int, int, int]]:
    """ADR-0042's text, line by line, with the textbook distance."""
    representatives: list[tuple[int, list[int]]] = []
    rows = []
    for number, steps in ranked:
        chosen: tuple[int, int] | None = None
        for head, other in representatives:
            distance = textbook(steps, other)
            if distance <= threshold and (chosen is None or distance < chosen[1]):
                chosen = (head, distance)
        if chosen is None:
            representatives.append((number, steps))
            chosen = (number, 0)
        rows.append((threshold, number, *chosen))
    return sorted(rows)


@given(groupings(), st.integers(1, 10), st.integers(1, 6), st.randoms(use_true_random=False))
@settings(max_examples=300, deadline=None)
def test_random_groupings_follow_the_record(
    counts: dict[str, int], max_variants: int, max_steps: int, rng: random.Random
) -> None:
    variants = table(counts)
    clustering = checked(variants, max_variants, max_steps)

    ranked = sorted(counts, key=lambda steps: (-counts[steps], steps))
    number = {steps: place for place, steps in enumerate(sorted(counts), start=1)}
    short = [steps for steps in ranked if len(steps) <= max_steps]
    fewest = next(
        m for m in range(1, 6) if sum(counts[steps] >= m for steps in short) <= max_variants
    )
    remaining = [steps for steps in short if counts[steps] >= fewest]
    available = len(remaining) >= 2
    expected = (
        [
            row
            for threshold in THRESHOLDS
            for row in by_the_record([(number[s], numbers(s)) for s in remaining], threshold)
        ]
        if available
        else []
    )
    assert clustering.min_cases == fewest
    assert clustering.members.rows() == expected
    assert (clustering.unavailable is None) == available
    assert left_out(clustering, "too_long") == [number[s] for s in ranked if len(s) > max_steps]
    assert left_out(clustering, "too_rare") == [number[s] for s in short if counts[s] < fewest]
    assert left_out(clustering, "alone") == ([] if available else [number[s] for s in remaining])

    # The order of the rows never matters.
    order = list(range(variants.height))
    rng.shuffle(order)
    shuffled = variants[pl.Series(order, dtype=pl.UInt32)]
    again = cluster(shuffled, max_variants, max_steps, no_progress)
    assert checksum(again, "g") == checksum(clustering, "g")


def test_a_variant_can_be_a_representative_at_two_operations_and_not_at_one() -> None:
    """ABBB joins AABB at 1. At 2 AABB is a member of AAAA, which is three from ABBB, so ABBB
    represents itself, and BBBB joins it."""
    counts = {"AAAA": 9, "AABB": 5, "ABBB": 3, "BBBB": 1}

    assert clusters(counts, 1) == {
        "AAAA": ("AAAA", 0),
        "AABB": ("AABB", 0),
        "ABBB": ("AABB", 1),
        "BBBB": ("BBBB", 0),
    }
    assert clusters(counts, 2) == {
        "AAAA": ("AAAA", 0),
        "AABB": ("AAAA", 2),
        "ABBB": ("ABBB", 0),
        "BBBB": ("ABBB", 1),
    }
    assert clusters(counts, 3) == {
        "AAAA": ("AAAA", 0),
        "AABB": ("AAAA", 2),
        "ABBB": ("AAAA", 3),
        "BBBB": ("BBBB", 0),
    }


def from_the_full_table(
    ranked: list[tuple[int, list[int]]],
) -> tuple[list[tuple[int, int, int, int]], int]:
    """The member rows, chosen from the textbook distances of all pairs, and the number of
    pairs of a variant and one ranked before it that is a representative at any threshold."""
    full = [[textbook(steps, other) for _, other in ranked] for _, steps in ranked]
    rows = []
    representing: set[int] = set()
    for threshold in THRESHOLDS:
        representatives: list[int] = []
        for place, (number, _) in enumerate(ranked):
            near = [other for other in representatives if full[place][other] <= threshold]
            chosen = min(near, key=lambda other: full[place][other]) if near else place
            if chosen == place:
                representatives.append(place)
            rows.append((threshold, number, ranked[chosen][0], full[place][chosen]))
        representing.update(representatives)
    pairs = sum(len(ranked) - 1 - place for place in representing)
    return sorted(rows), pairs


@pytest.mark.parametrize("seed", range(12))
def test_only_distances_to_representatives_are_needed(
    seed: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Members and distances are those of the table of all pairs, from fewer distances."""
    rng = random.Random(seed)  # noqa: S311
    centres = [[rng.randint(1, 5) for _ in range(rng.randint(6, 12))] for _ in range(4)]
    counts: dict[str, int] = {}
    for _ in range(50):
        steps = changed(rng, rng.choice(centres), rng.randint(0, 4), 5)
        counts["".join(chr(ord("A") + step - 1) for step in steps)] = rng.randint(1, 6)
    computed: list[int] = []

    def counted(a: str, b: str, limit: int) -> int:
        computed.append(limit)
        return bounded_distance(a, b, limit)

    monkeypatch.setattr("pulse.modules.variants.engine.clustering.bounded_distance", counted)
    variants = table(counts)
    clustering = checked(variants)

    ranked = list(variants.sort("position").select("number", "steps").iter_rows())
    expected, pairs = from_the_full_table(ranked)
    assert clustering.members.rows() == expected
    assert len(computed) == pairs < len(ranked) * (len(ranked) - 1) // 2


# --- the budgets ---------------------------------------------------------------------------


def test_variants_with_equal_counts_are_never_separated() -> None:
    """Three fit, but the third and the fourth have equal counts: both are left out."""
    counts = {"AAAA": 9, "BBBB": 7, "CCCC": 3, "DDDD": 3, "EEEE": 1}
    clustering = checked(table(counts), max_variants=3)

    assert clustering.min_cases == 4
    assert left_out(clustering, "too_rare") == [3, 4, 5]
    assert clustering.scope == {
        "taking_part": Count(2, 16),
        "too_long": Count(0, 0),
        "too_rare": Count(3, 7),
        "alone": Count(0, 0),
    }


def test_the_smallest_count_that_meets_the_budget_is_used() -> None:
    """Four have at least two cases. Three or more would also meet the budget."""
    counts = {"AAAA": 9, "BBBB": 9, "CCCC": 9, "DDDD": 9, "EEEE": 1}

    assert checked(table(counts), max_variants=4).min_cases == 2
    assert checked(table(counts), max_variants=5).min_cases == 1


def three_digits(count: int) -> list[str]:
    """Different sequences of three steps out of eleven activities."""
    letters = "ABCDEFGHIJK"
    return [a + b + c for a in letters for b in letters for c in letters][:count]


def test_exactly_a_thousand_variants_all_take_part() -> None:
    clustering = checked(table(dict.fromkeys(three_digits(1000), 1)))

    assert (clustering.min_cases, clustering.unavailable) == (1, None)
    assert clustering.scope["taking_part"] == Count(1000, 1000)
    assert clustering.left_out.is_empty()
    assert clustering.members.height == 3000
    # Three replacements turn any of them into the first one.
    at_three = clustering.members.filter(pl.col("max_edits") == 3)
    assert at_three.get_column("representative").unique().to_list() == [1]


def test_one_variant_more_than_a_thousand_leaves_the_rare_one_out() -> None:
    sequences = three_digits(1001)
    counts = {**dict.fromkeys(sequences, 2), sequences[500]: 1}
    clustering = checked(table(counts))

    assert (clustering.min_cases, clustering.unavailable) == (2, None)
    assert clustering.scope["taking_part"] == Count(1000, 2000)
    assert clustering.scope["too_rare"] == Count(1, 1)
    assert left_out(clustering, "too_rare") == [501]


def test_a_thousand_and_one_variants_with_equal_counts_are_too_many() -> None:
    clustering = checked(table(dict.fromkeys(three_digits(1001), 3)))

    assert (clustering.min_cases, clustering.unavailable) == (4, "too_many_distinct")
    assert clustering.members.is_empty()
    assert clustering.scope["taking_part"] == Count(0, 0)
    assert clustering.scope["too_rare"] == Count(1001, 3003)


def test_two_hundred_steps_take_part_and_one_more_does_not() -> None:
    counts = {"A" * 200: 3, "A" * 199 + "B": 2, "A" * 201: 9}
    clustering = checked(table(counts))

    # By number: 199 times A and then B is after both, and 200 steps come before 201.
    assert left_out(clustering, "too_long") == [2]
    assert clustering.scope["too_long"] == Count(1, 9)
    assert clustering.members.rows() == [
        (threshold, *row) for threshold in THRESHOLDS for row in ((1, 1, 0), (3, 1, 1))
    ]


def test_a_variant_that_is_too_long_and_rare_is_counted_once_as_too_long() -> None:
    clustering = checked(table({"AB": 5, "AC": 5, "AD": 1, "ABCD": 1}), 2, 3)

    assert left_out(clustering, "too_long") == [2]
    assert left_out(clustering, "too_rare") == [4]


@pytest.mark.parametrize(
    ("counts", "max_variants", "reason", "alone"),
    [
        ({}, 1000, "too_few_variants", Count(0, 0)),
        ({"ABCDE": 2, "ABCDF": 1}, 1000, "too_few_variants", Count(0, 0)),
        ({"ABCDE": 2, "AB": 7}, 1000, "too_few_variants", Count(1, 7)),
        ({"AB": 2, "AC": 2, "AD": 2}, 2, "too_many_distinct", Count(0, 0)),
        ({"AB": 7, "AC": 2, "AD": 2}, 2, "too_many_distinct", Count(1, 7)),
    ],
)
def test_there_are_no_clusters_without_two_variants(
    counts: dict[str, int], max_variants: int, reason: str, alone: Count
) -> None:
    clustering = checked(table(counts), max_variants, max_steps=4)

    assert clustering.unavailable == reason
    assert clustering.scope["alone"] == alone
    assert clustering.scope["taking_part"] == Count(0, 0)
    assert clustering.members.is_empty()
    assert clustering.members.schema == MEMBER_SCHEMA


def test_columns_and_budgets_are_checked() -> None:
    variants = table({"AB": 1, "AC": 1})
    with pytest.raises(ValueError, match="missing variant columns: cases"):
        cluster(variants.drop("cases"), 1000, 200, no_progress)
    for budgets in ((0, 200), (1000, 0)):
        with pytest.raises(ValueError, match="at least 1"):
            cluster(variants, *budgets, no_progress)


# --- progress ------------------------------------------------------------------------------


def test_progress_is_called_for_every_variant_that_takes_part() -> None:
    calls: list[None] = []
    cluster(
        table({"AB": 5, "AC": 5, "AD": 5, "AE": 1}), 3, 200, progress=lambda: calls.append(None)
    )
    assert len(calls) == 3


def test_an_exception_from_progress_ends_the_computation() -> None:
    """That is how a worker that lost its lease stops."""

    def lost() -> None:
        raise RuntimeError("lease lost")

    with pytest.raises(RuntimeError, match="lease lost"):
        cluster(table({"AB": 1, "AC": 1}), 1000, 200, progress=lost)


# --- the canonical form and the checksum ---------------------------------------------------

GROUPING = "0" * 64  # stands for the checksum of the grouping

# Computed with the standard library from the rows of the test below, before the engine first
# gave this clustering: ADR-0040's method, the columns' names and then one JSON array a row.
PINNED = "0399fefbec95d75ec06e6342ba484a2430fc53660d86fc370ff98583e2755adc"


def test_the_checksum_is_pinned() -> None:
    """A changed value means that every stored clustering would be computed differently.

    If the change is intended, raise ALGORITHM_VERSION (a rule changed) or SCHEMA_VERSION (the
    table or this form changed), and only then pin the new value.
    """
    clustering = checked(variants_of("clusters"), max_variants=4)

    # ABC is 1, ABCD 2, ABCDD 3, ABD 4, ACBD 5, AXYD 6 and AXYZ 7; 5, 4 and 3 cases take part.
    assert clustering.members.rows() == [
        (1, 1, 2, 1),
        (1, 2, 2, 0),
        (1, 5, 5, 0),
        (2, 1, 2, 1),
        (2, 2, 2, 0),
        (2, 5, 2, 2),
        (3, 1, 2, 1),
        (3, 2, 2, 0),
        (3, 5, 2, 2),
    ]
    assert checksum(clustering, GROUPING) == PINNED


def test_the_canonical_form_holds_the_columns_of_the_data_model() -> None:
    clustering = checked(variants_of("clusters"), max_variants=4)
    written = canonical(clustering, GROUPING)

    assert list(clustering.members.columns) == [
        "max_edits",
        "variant_number",
        "representative",
        "distance",
    ]
    assert (ALGORITHM, ALGORITHM_VERSION) == ("variant-clustering", "1.0.0")
    assert list(written.pop("tables")) == ["variant_cluster_member"]
    assert written == {
        "algorithm": "variant-clustering",
        "algorithm_version": "1.0.0",
        "schema_version": 1,
        "grouping_checksum": GROUPING,
        "max_variants": 4,
        "max_steps": 200,
        "min_cases": 3,
        "unavailable": None,
        "scope": {
            "taking_part": {"variants": 3, "cases": 12},
            "too_long": {"variants": 0, "cases": 0},
            "too_rare": {"variants": 4, "cases": 6},
            "alone": {"variants": 0, "cases": 0},
        },
    }


def test_everything_that_identifies_a_clustering_changes_the_checksum() -> None:
    variants = variants_of("clusters")
    seen = {
        checksum(checked(variants), GROUPING),
        checksum(checked(variants), "1" * 64),
        checksum(checked(variants, max_variants=999), GROUPING),
        checksum(checked(variants, max_steps=199), GROUPING),
    }
    assert len(seen) == 4


# --- the invariants can fail ---------------------------------------------------------------

# By number: ABC 1, ABCD 2, ABCDEFG 3, ABD 4, ACBD 5, XY 6. With budgets of 4 variants and 6
# steps, ABCDEFG is too long, and two cases are needed, so XY is too rare. The member rows of
# each threshold are those of 1, 2, 4 and 5: ABC and ABD join ABCD, and so does ACBD from 2 on.
SOUND = {"ABCD": 5, "ACBD": 4, "ABC": 3, "ABD": 3, "ABCDEFG": 2, "XY": 1}

Corruption = Callable[[Clustering], Clustering]


def of_scope(counts: dict[Part, Count]) -> Corruption:
    return lambda c: replace(c, scope={**c.scope, **counts})


def of_member(row: int, **values: int) -> Corruption:
    def corrupt(clustering: Clustering) -> Clustering:
        rows = clustering.members.to_dicts()
        rows[row].update(values)
        return replace(clustering, members=pl.DataFrame(rows, schema=MEMBER_SCHEMA))

    return corrupt


def of_left_out(rows: list[tuple[int, str]]) -> Corruption:
    return lambda c: replace(c, left_out=pl.DataFrame(rows, schema=c.left_out.schema, orient="row"))


CORRUPTIONS: dict[str, tuple[Corruption, str]] = {
    "a variant counted twice": (of_scope({"taking_part": Count(5, 15)}), "7 variants in the scope"),
    "a case counted twice": (of_scope({"taking_part": Count(4, 16)}), "19 cases in the scope"),
    "another reason in the scope": (
        of_scope({"too_long": Count(0, 0), "too_rare": Count(2, 3)}),
        "2 parts of the scope",
    ),
    "a part of the scope lost": (
        lambda c: replace(c, scope={p: n for p, n in c.scope.items() if p != "alone"}),
        "1 parts of the scope",
    ),
    "a variant left out and not listed": (of_left_out([(3, "too_long")]), "left out are not those"),
    "another reason in the list": (
        of_left_out([(3, "too_rare"), (6, "too_rare")]),
        "left out are not those",
    ),
    "more left out than needed": (lambda c: replace(c, min_cases=4), "not the smallest count"),
    "fewer left out than needed": (lambda c: replace(c, min_cases=1), "the budget is 4"),
    "no smallest count": (lambda c: replace(c, min_cases=0), "at least 0 cases"),
    "unavailable with clusters": (
        lambda c: replace(c, unavailable="too_many_distinct"),
        "having no clusters",
    ),
    "a member lost": (lambda c: replace(c, members=c.members[1:]), "11 member rows"),
    "a member repeated": (
        lambda c: replace(c, members=pl.concat([c.members[:1], c.members])),
        "13 member rows",
    ),
    "rows out of order": (lambda c: replace(c, members=c.members.reverse()), "in order"),
    "a variant that was left out": (of_member(0, variant_number=6), "12 member rows"),
    "another threshold": (of_member(11, max_edits=4), "12 member rows"),
    "a member of a member": (of_member(0, representative=4), "1 members of a variant that is not"),
    "a member of an unknown variant": (
        of_member(0, representative=99),
        "1 members of a variant that is not",
    ),
    "a representative at a distance": (of_member(1, distance=1), "1 rows where a distance of 0"),
    "a member at no distance": (of_member(0, distance=0), "1 rows where a distance of 0"),
    "a member beyond the threshold": (
        of_member(3, representative=2, distance=2),
        "1 members further",
    ),
    "a distance that no one can try": (of_member(3, representative=2, distance=9999), "further"),
    "a distance that is too large": (of_member(8, distance=2), "1 distances to a representative"),
    "a distance that is too small": (of_member(7, distance=1), "1 distances to a representative"),
    "a member ranked before": (of_member(5, representative=5, distance=2), "1 members ranked"),
}


@pytest.fixture(scope="module")
def sound() -> Clustering:
    return checked(table(SOUND), 4, 6)


def test_the_sound_clustering_is_the_one_described_above(sound: Clustering) -> None:
    assert sound.members.rows() == [
        (1, 1, 2, 1),
        (1, 2, 2, 0),
        (1, 4, 2, 1),
        (1, 5, 5, 0),
        (2, 1, 2, 1),
        (2, 2, 2, 0),
        (2, 4, 2, 1),
        (2, 5, 2, 2),
        (3, 1, 2, 1),
        (3, 2, 2, 0),
        (3, 4, 2, 1),
        (3, 5, 2, 2),
    ]
    assert sound.left_out.rows() == [(3, "too_long"), (6, "too_rare")]


@pytest.mark.parametrize("name", CORRUPTIONS)
def test_a_corrupted_result_is_refused(name: str, sound: Clustering) -> None:
    corrupt, expected = CORRUPTIONS[name]
    found = violations(corrupt(sound), table(SOUND))

    assert any(expected in line for line in found), found


def test_clusters_that_should_not_exist_are_refused(sound: Clustering) -> None:
    unavailable = cluster(table({"AB": 1}), 4, 6, no_progress)
    assert unavailable.unavailable == "too_few_variants"
    found = violations(replace(unavailable, members=sound.members), table({"AB": 1}))
    assert any("12 member rows" in line for line in found), found


def test_variants_of_another_grouping_are_refused(sound: Clustering) -> None:
    found = violations(sound, table({**SOUND, "ABCE": 3}))
    assert any("the grouping has 7" in line for line in found), found
