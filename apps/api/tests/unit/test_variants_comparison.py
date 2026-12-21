"""The comparison engine against hand-calculated logs: normalised filters, order-compatible
cases, the classes with their limit, the display order, the checksum and the invariants
(ADR-0039, ADR-0040, ADR-0041).

Expected values are worked out by hand from the events, never copied from the engine. A
filter's outcome is SQL in the product; here it is written out case by case from ADR-0041.
"""

import csv
import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from itertools import combinations, pairwise, permutations, product
from pathlib import Path
from typing import Any, NamedTuple

import polars as pl
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pulse.modules.variants.engine import Grouping, canonical_json, group
from pulse.modules.variants.engine.comparison import (
    ALGORITHM,
    ALGORITHM_VERSION,
    ITEM_SCHEMA,
    Comparison,
    ComparisonTotals,
    RowTotals,
    SideTotals,
    canonical,
    checksum,
    compare,
    violations,
)
from pulse.modules.variants.engine.filters import (
    CaseFilter,
    InvalidCaseFilterError,
    microseconds,
    reads_as_change,
)
from pulse.modules.variants.engine.order import Form, compatible, form_of
from pulse.synthetic.generator import generate

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "variant-fixtures"
START = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
LIMIT = 5_000_000
MARCH_2 = 1_772_409_600_000_000  # 2026-03-02T00:00:00Z
DAY = 86_400_000_000

# case, activity, lifecycle, timestamp; the source position is the place in the list
Event = tuple[str, str, str | None, datetime]


def grouped(events: list[Event]) -> Grouping:
    return group(
        pl.DataFrame(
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
    )


def fixture(name: str) -> Grouping:
    with (FIXTURES / name / "events.csv").open(newline="") as handle:
        return grouped(
            [
                (
                    row["case_id"],
                    row["activity"],
                    row["lifecycle"] or None,
                    datetime.fromisoformat(row["timestamp"]).astimezone(UTC),
                )
                for row in csv.DictReader(handle)
            ]
        )


def expected_of(name: str) -> dict[str, Any]:
    expected: dict[str, Any] = json.loads((FIXTURES / name / "expected.json").read_text())
    return expected


def outcome(
    steps: list[str], instants: list[int] | None, started_us: int, case_filter: CaseFilter
) -> str:
    """ADR-0041's five rules, in their order."""
    start, end = case_filter.from_us, case_filter.to_us
    if (start is not None and started_us < start) or (end is not None and started_us >= end):
        return "out"
    if not steps:
        return "without_steps"
    sizes = instants or [1] * len(steps)
    borderline = False
    for tied, named in (
        (set(steps[: sizes[0]]), case_filter.starts_with),
        (set(steps[-sizes[-1] :]), case_filter.ends_with),
    ):
        if named is None:
            continue
        if not tied & set(named):
            return "out"
        borderline = borderline or not tied <= set(named)
    return "borderline" if borderline else "selected"


def outcomes(grouping: Grouping, case_filter: CaseFilter) -> dict[str, str]:
    names = dict(grouping.activities.select("number", "activity").iter_rows())
    sequences = dict(grouping.variants.select("number", "steps").iter_rows())
    return {
        case_id: outcome(
            [names[step] for step in sequences.get(number, [])], instants, started_us, case_filter
        )
        for case_id, number, started_us, instants in grouping.cases.select(
            "case_id", "variant_number", "started_us", "instants"
        ).iter_rows()
    }


def cases_of(grouping: Grouping, a: CaseFilter, b: CaseFilter) -> pl.DataFrame:
    return grouping.cases.select("variant_number", "instants").with_columns(
        pl.Series("a", list(outcomes(grouping, a).values()), dtype=pl.String),
        pl.Series("b", list(outcomes(grouping, b).values()), dtype=pl.String),
    )


def checked(grouping: Grouping, a: CaseFilter, b: CaseFilter, max_steps: int = LIMIT) -> Comparison:
    """The comparison, after its invariants held."""
    cases = cases_of(grouping, a, b)
    comparison = compare(grouping.variants, cases, max_steps)
    assert violations(comparison, grouping.variants, cases, grouping.totals.cases) == []
    return comparison


def period(start: str | None, end: str | None, **conditions: Any) -> CaseFilter:
    return CaseFilter.parse({"period": {"from": start, "to": end}, **conditions})


def day(number: int, days: int = 1, **conditions: Any) -> CaseFilter:
    """Whole days of March 2026, in UTC."""
    first = datetime(2026, 3, number, tzinfo=UTC)
    return period(first.isoformat(), (first + timedelta(days=days)).isoformat(), **conditions)


def classes(comparison: Comparison) -> dict[int, str]:
    return dict(comparison.items.select("variant_number", "change").iter_rows())


# --- filters -------------------------------------------------------------------------------

FILTERS = expected_of("filters")["filters"]


@pytest.mark.parametrize("expected", FILTERS)
def test_a_filter_has_the_canonical_form_and_outcomes_of_the_fixture(
    expected: dict[str, Any],
) -> None:
    case_filter = CaseFilter.parse(expected["given"])

    assert canonical_json(case_filter.canonical()).decode() == expected["canonical"]
    by_outcome: dict[str, list[str]] = {
        name: [] for name in ("selected", "borderline", "without_steps", "out")
    }
    for case_id, found in outcomes(fixture("filters"), case_filter).items():
        by_outcome[found].append(case_id)
    assert by_outcome == {name: expected[name] for name in by_outcome}


def test_the_exact_canonical_json() -> None:
    """Sorted keys, no whitespace, UTF-8 and no escapes, null for whatever is absent."""
    full = CaseFilter.parse(
        {"period": {"from": "2026-03-01T00:00:00Z", "to": None}, "ends_with": ["Close"]}
    )
    assert canonical_json(full.canonical()) == (
        b'{"ends_with":["Close"],"period":{"from_us":1772323200000000,"to_us":null},'
        b'"starts_with":null,"version":1}'
    )
    assert canonical_json(CaseFilter.parse({}).canonical()) == (
        b'{"ends_with":null,"period":null,"starts_with":null,"version":1}'
    )
    accented = CaseFilter.parse({"starts_with": ["Prüfen"]}).canonical()
    assert canonical_json(accented) == (
        '{"ends_with":null,"period":null,"starts_with":["Prüfen"],"version":1}'.encode()
    )


def test_a_period_open_at_both_ends_is_no_period() -> None:
    assert period(None, None) == CaseFilter.parse({"period": None}) == CaseFilter()
    assert period(None, None).canonical()["period"] is None


@pytest.mark.parametrize(
    "written",
    [
        "2026-03-02T00:00:00Z",
        "2026-03-02t00:00:00z",
        "2026-03-02T00:00:00+00:00",
        "2026-03-02T00:00:00-00:00",
        "2026-03-02T00:00:00.0Z",
        "2026-03-02T00:00:00.000000Z",
        "2026-03-02T01:00:00+01:00",
        "2026-03-01T18:30:00-05:30",
        "2026-03-02T05:45:00.000+05:45",
    ],
)
def test_one_instant_has_one_form_whatever_its_offset(written: str) -> None:
    assert microseconds(written) == MARCH_2
    assert period(written, None) == period("2026-03-02T00:00:00Z", None)


def test_times_are_exact_to_the_microsecond() -> None:
    """The last digits of these would be lost in a 64-bit floating-point number of seconds."""
    assert microseconds("1970-01-01T00:00:00Z") == 0
    assert microseconds("1969-12-31T23:59:59.999999Z") == -1
    assert microseconds("2026-03-02T00:00:00.000001Z") == MARCH_2 + 1
    assert microseconds("2026-03-02T00:00:00.1Z") == MARCH_2 + 100_000
    assert microseconds("9999-12-31T23:59:59.999999Z") == 253_402_300_799_999_999
    assert microseconds("0001-01-01T00:00:00.000001Z") == -62_135_596_800_000_000 + 1


def test_names_have_no_order_and_no_duplicates() -> None:
    """Z (5A), é in two bytes (C3 A9), ﬁ in three (EF AC 81), and 𝄞 in four (F0 9D 84 9E).
    UTF-16 order would put 𝄞 before ﬁ."""
    in_order = ("Z", "é", "ﬁ", "𝄞")
    for given_order in permutations(in_order):
        written = CaseFilter.parse({"starts_with": [*given_order, "Z"], "ends_with": ["Z", "Z"]})
        assert written.starts_with == in_order
        assert written.ends_with == ("Z",)


def test_names_are_matched_exactly() -> None:
    """Neither case, nor spaces, nor the two ways to write é are made equal."""
    names = ["close", "Close", "Close ", "\u00e9", "e\u0301"]
    assert len(CaseFilter.parse({"ends_with": names}).ends_with or ()) == 5


@pytest.mark.parametrize(
    ("refused", "message"),
    [
        ({"period": {"from": "2026-03-02T00:00:00"}}, "no offset"),
        ({"period": {"to": "2026-03-02T00:00:00.000001"}}, "no offset"),
        ({"period": {"from": "2026-03-02T00:00:00.0000001Z"}}, "six fractional digits"),
        ({"period": {"from": "2026-03-02T00:00:00.0000000Z"}}, "six fractional digits"),
        ({"period": {"from": "2026-03-02"}}, "RFC 3339"),
        ({"period": {"from": "2026-03-02T00:00Z"}}, "RFC 3339"),
        ({"period": {"from": "2026-03-02T00:00:00+0100"}}, "RFC 3339"),
        ({"period": {"from": "2026-03-02T00:00:00Z\n"}}, "RFC 3339"),
        ({"period": {"from": ""}}, "RFC 3339"),
        ({"period": {"from": 1772409600.5}}, "RFC 3339"),
        ({"period": {"from": MARCH_2}}, "RFC 3339"),
        ({"period": {"from": "2026-02-30T00:00:00Z"}}, "does not exist"),
        ({"period": {"from": "2026-03-02T23:59:60Z"}}, "does not exist"),
        ({"period": {"from": "2026-03-02T00:00:00+24:00"}}, "does not exist"),
        ({"period": {"from": "2026-03-02T00:00:00+01:60"}}, "does not exist"),
        ({"period": {"from": "0001-01-01T00:00:00+01:00"}}, "does not exist"),
        (
            {"period": {"from": "2026-03-02T00:00:00Z", "to": "2026-03-02T00:00:00Z"}},
            "before its end",
        ),
        (
            {"period": {"from": "2026-03-02T01:00:00+01:00", "to": "2026-03-02T00:00:00Z"}},
            "before its end",
        ),
        (
            {"period": {"from": "2026-03-03T00:00:00Z", "to": "2026-03-02T00:00:00Z"}},
            "before its end",
        ),
        ({"period": {"since": "2026-03-02T00:00:00Z"}}, "no other"),
        ({"period": "2026-03"}, "no other"),
        ({"starts_with": []}, "empty list"),
        ({"ends_with": []}, "empty list"),
        ({"ends_with": "Close"}, "a list"),
        ({"ends_with": [1]}, "not text"),
        ({"ends_with": ["\ud800"]}, "valid Unicode"),
        ({"end_with": ["Close"]}, "not known"),
    ],
)
def test_a_filter_without_a_normalised_form_is_refused(
    refused: dict[str, Any], message: str
) -> None:
    with pytest.raises(InvalidCaseFilterError, match=message):
        CaseFilter.parse(refused)


def test_a_refusal_never_repeats_what_was_submitted() -> None:
    for refused in (
        {"period": {"from": "secret"}},
        {"ends_with": ["secret\ud800"]},
        {"secret": 1},
        {"period": {"secret": 1}},
    ):
        with pytest.raises(InvalidCaseFilterError) as raised:
            CaseFilter.parse(refused)
        assert "secret" not in str(raised.value)


def test_a_stored_filter_is_read_back_only_in_its_canonical_form() -> None:
    for expected in FILTERS:
        stored = json.loads(expected["canonical"])
        assert CaseFilter.from_canonical(stored) == CaseFilter.parse(expected["given"])
    stored = day(2, ends_with=["A", "B"]).canonical()
    refused: list[dict[str, Any]] = [
        {"version": 2},
        {"ends_with": ["B", "A"]},
        {"ends_with": []},
        {"period": {"from_us": float(MARCH_2), "to_us": None}},
        {"period": {"from_us": None, "to_us": None}},
        {"period": {"from_us": MARCH_2, "to_us": "later"}},
        {"period": {"from_us": True, "to_us": None}},
        {"period": "2026-03"},
        {"period": []},
        {"more": None},
    ]
    for changed in refused:
        with pytest.raises(InvalidCaseFilterError):
            CaseFilter.from_canonical({**stored, **changed})
    with pytest.raises(InvalidCaseFilterError):
        CaseFilter.from_canonical(None)


def test_a_filter_is_checked_however_it_is_made() -> None:
    first, last = -62_135_596_800_000_000, 253_402_300_799_999_999
    assert CaseFilter(from_us=first, to_us=last).from_us == first
    wrong: list[Any] = [first - 1, last + 1, float(MARCH_2), str(MARCH_2), True]
    for time in wrong:
        with pytest.raises(InvalidCaseFilterError):
            CaseFilter(from_us=time)
        with pytest.raises(InvalidCaseFilterError):
            CaseFilter(from_us=first, to_us=time)
    for given_filter in (None, "Close", ["Close"], 1):
        with pytest.raises(InvalidCaseFilterError, match="named parts"):
            CaseFilter.parse(given_filter)


def test_only_adjoining_or_separate_periods_in_order_read_as_change() -> None:
    assert reads_as_change(day(2), day(3))
    assert reads_as_change(day(2), day(5))
    boundary = "2026-03-03T00:00:00Z"
    assert reads_as_change(period(None, boundary), period(boundary, None))
    assert reads_as_change(day(2, ends_with=["A", "B"]), day(3, ends_with=["B", "A", "A"]))
    assert not reads_as_change(day(3), day(2))
    assert not reads_as_change(day(2, days=2), day(3))
    assert not reads_as_change(day(2), CaseFilter())
    assert not reads_as_change(CaseFilter(), day(2))
    assert not reads_as_change(period("2026-03-02T00:00:00Z", None), day(3))
    assert not reads_as_change(day(2, ends_with=["A"]), day(3))
    assert not reads_as_change(day(2, starts_with=["A"]), day(3, ends_with=["A"]))


# --- order-compatible cases ----------------------------------------------------------------


def forms_of(grouping: Grouping) -> dict[str, Form]:
    sequences = dict(grouping.variants.select("number", "steps").iter_rows())
    return {
        case_id: form_of(sequences[number], instants)
        for case_id, number, instants in grouping.cases.select(
            "case_id", "variant_number", "instants"
        ).iter_rows()
    }


@pytest.mark.parametrize("name", ["same-instant", "could-be-several", "first-candidate-fails"])
def test_exactly_the_pairs_of_the_fixture_are_compatible(name: str) -> None:
    """In ``same-instant``, T1 agrees with T3 and with T7, which do not agree: the relation is
    not transitive."""
    forms = forms_of(fixture(name))
    pairs = [
        [one, other]
        for one, other in combinations(forms, 2)
        if compatible(forms[one], forms[other])
    ]

    assert pairs == expected_of(name)["compatible"]
    for one, other in product(forms, repeat=2):
        assert compatible(forms[one], forms[other]) == (
            one == other or sorted([one, other]) in pairs
        )


def test_a_form_is_the_sequence_cut_at_its_instants() -> None:
    assert form_of([3, 1, 2, 2], [2, 2]) == ((1, 3), (2, 2))
    assert form_of([3, 1, 2, 2], None) == ((3,), (1,), (2,), (2,))
    assert form_of([], None) == ()
    for sizes in ([2, 1], [2, 3], [5, -1], [4, 0], []):
        with pytest.raises(ValueError, match="do not make up"):
            form_of([3, 1, 2, 2], sizes)


def test_forms_ascend_instant_by_instant() -> None:
    """Each instant as its sorted list, a list before any longer one that begins with it."""
    ascending: list[Form] = [
        ((1,), (1,), (2, 3)),
        ((1,), (2,), (1,), (3,)),
        ((1, 2), (3,), (1,)),
        ((1, 2, 3), (1,)),
        ((1, 3), (1, 2)),
        ((2,), (1,), (1,), (3,)),
        ((10,), (1,)),
    ]
    assert all(before < after for before, after in pairwise(ascending))


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ((), (), True),
        (((1,),), (), False),
        (((1, 2),), ((1,),), False),
        (((1, 2),), ((1, 2),), True),
        (((1, 2),), ((1, 1),), False),
        # 1 2 2 3 fits both, and so does 1 2 3 2; with 3 second, nothing does
        (((1, 2), (2, 3)), ((1,), (2, 2), (3,)), True),
        (((1, 2), (2, 3)), ((1,), (2, 3), (2,)), True),
        (((1, 2), (2, 3)), ((1,), (3,), (2, 2)), False),
        # 2 3 1 4 fits both; with 4 second, nothing does
        (((1, 2, 3), (4,)), ((2,), (3,), (1, 4)), True),
        (((1, 2, 3), (4,)), ((2,), (4,), (1, 3)), False),
    ],
)
def test_the_walk_on_small_forms(a: Form, b: Form, expected: bool) -> None:
    assert compatible(a, b) is expected
    assert compatible(b, a) is expected


def sequences_of(form: Form) -> set[tuple[int, ...]]:
    """Every sequence that some order inside the instants gives: the definition itself."""
    return {
        tuple(step for instant in chosen for step in instant)
        for chosen in product(*(set(permutations(instant)) for instant in form))
    }


@st.composite
def cut_sequences(draw: st.DrawFn, steps: list[int]) -> Form:
    form = []
    while steps:
        size = draw(st.integers(1, min(4, len(steps))))
        form.append(tuple(sorted(steps[:size])))
        steps = steps[size:]
    return tuple(form)


@given(st.data())
@settings(max_examples=500, deadline=None)
def test_the_walk_agrees_with_the_definition_over_all_orders(data: st.DataObject) -> None:
    steps = data.draw(st.lists(st.integers(1, 3), max_size=6))
    a = data.draw(cut_sequences(steps))
    b = data.draw(cut_sequences(data.draw(st.permutations(steps))))

    assert compatible(a, b) == bool(sequences_of(a) & sequences_of(b))
    assert compatible(b, a) == compatible(a, b)
    assert compatible(a, a)


# --- comparisons ---------------------------------------------------------------------------

NAMED = {
    "comparisons",
    "undetermined-per-case",
    "could-be-several",
    "two-candidates",
    "first-candidate-fails",
    "common-by-order",
    "one-order-one-form",
}
COMPARISONS = [
    pytest.param(name, expected, id=f"{name}-{number}")
    for name in sorted(path.parent.name for path in FIXTURES.glob("*/expected.json"))
    for number, expected in enumerate(expected_of(name).get("comparisons", []), start=1)
]


def test_every_named_fixture_has_a_comparison() -> None:
    assert {str(case.values[0]) for case in COMPARISONS} >= NAMED


@pytest.mark.parametrize(("name", "expected"), COMPARISONS)
def test_the_engine_gives_the_comparison_of_the_fixture(
    name: str, expected: dict[str, Any]
) -> None:
    a, b = CaseFilter.parse(expected["a"]), CaseFilter.parse(expected["b"])
    grouping = fixture(name)
    comparison = checked(grouping, a, b, expected["max_steps"])
    totals = comparison.totals

    for total in ("selected", "borderline", "without_steps", "order_dependent"):
        assert [getattr(totals.a, total), getattr(totals.b, total)] == expected[total]
    assert [totals.both, totals.neither] == [expected["both"], expected["neither"]]
    assert comparison.limit_reached is expected["limit_reached"]
    if "common_unsure" in expected:
        assert totals.common_unsure == RowTotals(**expected["common_unsure"])
    if "reads_as_change" in expected:
        assert reads_as_change(a, b) is expected["reads_as_change"]
    assert [
        {
            "number": row["variant_number"],
            "change": row["change"],
            "a": row["a_cases"],
            "b": row["b_cases"],
            "a_order_dependent": row["a_order_dependent"],
            "b_order_dependent": row["b_order_dependent"],
            "could_be": row["could_be"],
            "unsure": row["unsure"],
        }
        for row in comparison.items.iter_rows(named=True)
    ] == expected["items"]
    assert comparison.items.schema == ITEM_SCHEMA


@pytest.mark.parametrize(("name", "expected"), COMPARISONS)
def test_exchanged_sides_give_the_mirror_image(name: str, expected: dict[str, Any]) -> None:
    """Checks are made in ranking position, not side by side, so even the limit agrees."""
    a, b = CaseFilter.parse(expected["a"]), CaseFilter.parse(expected["b"])
    grouping = fixture(name)
    one = checked(grouping, a, b, expected["max_steps"])
    other = checked(grouping, b, a, expected["max_steps"])

    exchanged = {"only_in_a": "only_in_b", "only_in_b": "only_in_a"}
    assert [
        (place, number, exchanged.get(change, change), b_cases, a_cases, b_dep, a_dep, *rest)
        for place, number, change, a_cases, b_cases, a_dep, b_dep, *rest in one.items.iter_rows()
    ] == other.items.rows()
    assert (one.compared_steps, one.limit_reached) == (other.compared_steps, other.limit_reached)


# --- empty and overlapping sides -----------------------------------------------------------

NOTHING = SideTotals(selected=0, borderline=0, without_steps=0, out=11, order_dependent=0)
NO_ROWS = RowTotals(0, 0, 0)
NO_CLASSES = dict.fromkeys(
    ("common", "only_in_a", "only_in_b", "undetermined", "not_checked"), NO_ROWS
)


def test_two_empty_sides_have_no_rows() -> None:
    comparison = checked(fixture("comparisons"), day(10), day(11), max_steps=0)

    assert comparison.totals == ComparisonTotals(NOTHING, NOTHING, 0, 11, NO_CLASSES, NO_ROWS)
    assert comparison.items.is_empty()
    assert comparison.items.schema == ITEM_SCHEMA
    assert (comparison.compared_steps, comparison.limit_reached) == (0, False)


@pytest.mark.parametrize("empty_side", ["a", "b"])
def test_one_empty_side_leaves_the_ranking_and_nothing_to_check(empty_side: str) -> None:
    """The variants of 3 March by position: 3, 6, 1, 7, 8. Shares do not exist, so the two
    cases of variant 6 do not put it first."""
    a, b = (day(10), day(3)) if empty_side == "a" else (day(3), day(10))
    comparison = checked(fixture("comparisons"), a, b, max_steps=0)

    assert list(classes(comparison)) == [3, 6, 1, 7, 8]
    only = "only_in_b" if empty_side == "a" else "only_in_a"
    assert set(classes(comparison).values()) == {only}
    assert (comparison.compared_steps, comparison.limit_reached) == (0, False)


def test_a_log_without_a_step_has_totals_and_no_rows() -> None:
    grouping = grouped([("c1", "A", "start", START), ("c2", "B", "start", START)])
    comparison = checked(grouping, day(2), day(3))

    assert comparison.totals.a == SideTotals(0, 0, 2, 0, 0)
    assert comparison.totals.b == SideTotals(0, 0, 0, 2, 0)
    assert (comparison.totals.both, comparison.totals.neither) == (0, 2)
    assert comparison.items.is_empty()


def test_an_empty_log_can_be_compared() -> None:
    comparison = checked(grouped([]), CaseFilter(), CaseFilter())

    assert comparison.totals.a == comparison.totals.b == SideTotals(0, 0, 0, 0, 0)
    assert comparison.items.is_empty()


def test_overlapping_sides() -> None:
    """A is both days (11 cases), B only the second (6). The six are on both sides.

    Difference in share, as 6a - 11b: variant 6: 12 - 22, variant 3: 18 - 11, then 6 for each of
    the variants 2, 4 and 5 (one case in A), and -5 for each of 1, 7 and 8 (one on both sides).
    Variants 2 and 5 are checked against 8 and 7, over 2 and 3 steps.
    """
    comparison = checked(fixture("comparisons"), day(2, days=2), day(3))

    assert (comparison.totals.both, comparison.totals.neither) == (6, 0)
    assert comparison.items.rows() == [
        (1, 6, "common", 2, 2, 0, 0, None, False),
        (2, 3, "common", 3, 1, 0, 0, None, False),
        (3, 2, "undetermined", 1, 0, 1, 0, 8, False),
        (4, 4, "only_in_a", 1, 0, 0, 0, None, False),
        (5, 5, "undetermined", 1, 0, 1, 0, 7, False),
        (6, 1, "common", 1, 1, 1, 1, None, False),
        (7, 7, "common", 1, 1, 0, 0, None, False),
        (8, 8, "common", 1, 1, 0, 0, None, False),
    ]
    assert comparison.compared_steps == 5


def test_a_selection_against_itself_has_nothing_unsure() -> None:
    for name in sorted(NAMED):
        comparison = checked(fixture(name), CaseFilter(), CaseFilter(), max_steps=0)
        assert set(classes(comparison).values()) == {"common"}
        assert comparison.totals.common_unsure == NO_ROWS
        assert not comparison.limit_reached


# --- the limit -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("max_steps", "spent", "not_checked"),
    [
        (LIMIT, 13, []),
        (13, 13, []),
        (12, 11, [8]),
        (11, 11, [8]),
        # After 1 and 2, the three steps of 5 do not fit. The two of 8 would, but no more
        # checks are made.
        (7, 5, [5, 7, 8]),
        (2, 0, [1, 2, 5, 7, 8]),
        (0, 0, [1, 2, 5, 7, 8]),
    ],
)
def test_where_the_limit_is_reached(max_steps: int, spent: int, not_checked: list[int]) -> None:
    """Two adjoining days. By position, the variants 1, 2, 5, 7 and 8 need one check each, of
    3, 2, 3, 3 and 2 steps: 13 in all. The variants 4 and 6 have no candidate and are decided
    for nothing."""
    comparison = checked(fixture("comparisons"), day(2), day(3), max_steps)

    found = classes(comparison)
    assert sorted(number for number in found if found[number] == "not_checked") == not_checked
    assert (found[4], found[6], found[3]) == ("only_in_a", "only_in_b", "common")
    assert comparison.compared_steps == spent
    assert comparison.limit_reached is bool(not_checked)
    assert comparison.max_steps == max_steps


def test_a_limit_of_zero_is_not_reached_when_no_check_is_needed() -> None:
    comparison = checked(fixture("common-by-order"), day(2), day(3), max_steps=0)

    assert classes(comparison) == {1: "common", 2: "common"}
    assert (comparison.compared_steps, comparison.limit_reached) == (0, False)


# --- what goes in --------------------------------------------------------------------------


def test_input_that_is_not_a_grouping_with_outcomes_is_refused() -> None:
    grouping = fixture("comparisons")
    cases = cases_of(grouping, day(2), day(3))

    with pytest.raises(ValueError, match="position, instants"):
        compare(grouping.variants.drop("position"), cases.drop("instants"), LIMIT)
    with pytest.raises(ValueError, match="negative"):
        compare(grouping.variants, cases, -1)
    for wrong in ("Selected", None):
        changed = cases.with_columns(pl.lit(wrong, dtype=pl.String).alias("b"))
        with pytest.raises(ValueError, match="11 cases without a known outcome"):
            compare(grouping.variants, changed, LIMIT)


@pytest.mark.parametrize("name", sorted(NAMED))
def test_wider_whole_numbers_give_the_same_result(name: str) -> None:
    """A frame read from the database can hold every number as Int64."""
    grouping = fixture(name)
    cases = cases_of(grouping, day(2), day(3))
    wide_variants = grouping.variants.with_columns(
        pl.col("number", "position").cast(pl.Int64), pl.col("steps").cast(pl.List(pl.Int64))
    )
    wide_cases = cases.with_columns(
        pl.col("variant_number").cast(pl.Int64), pl.col("instants").cast(pl.List(pl.Int64))
    )
    expected = compare(grouping.variants, cases, LIMIT)

    for variants, compared in (
        (wide_variants, wide_cases),
        (wide_variants, cases),
        (grouping.variants, wide_cases),
    ):
        comparison = compare(variants, compared, LIMIT)
        assert violations(comparison, variants, compared, cases.height) == []
        assert comparison.items.equals(expected.items)
        assert comparison.items.schema == ITEM_SCHEMA
        assert comparison.totals == expected.totals


# --- the order of the export ---------------------------------------------------------------


def generated(scenario: str, cases: int, unit: str) -> list[Event]:
    """A generated log with its clock cut to a unit, so that a coarse one shares instants."""
    events = generate(scenario, cases, 7).events
    clock = pl.Series([event.timestamp for event in events]).dt.truncate(unit).to_list()
    return [
        (event.case_id, event.activity, event.lifecycle, at)
        for event, at in zip(events, clock, strict=True)
    ]


LOGS = [("itsm", "1us"), ("itsm", "1d"), ("high-cardinality", "1h"), ("high-cardinality", "1d")]


@pytest.mark.parametrize(("scenario", "unit"), LOGS)
def test_the_order_of_the_rows_never_changes_the_checksum(scenario: str, unit: str) -> None:
    grouping = grouped(generated(scenario, 2_000, unit))
    middle = int(grouping.cases.get_column("started_us").sort()[1_000])
    a, b = CaseFilter(to_us=middle), CaseFilter(from_us=middle)
    cases = cases_of(grouping, a, b)
    for limit in (LIMIT, 1_000):
        comparison = checked(grouping, a, b, limit)
        for seed in (1, 2):
            shuffled = compare(
                grouping.variants.sample(fraction=1.0, shuffle=True, seed=seed),
                cases.sample(fraction=1.0, shuffle=True, seed=seed),
                limit,
            )
            assert shuffled.items.equals(comparison.items)
            assert checksum(shuffled, a, b, "0" * 64) == checksum(comparison, a, b, "0" * 64)


@pytest.mark.parametrize(("scenario", "unit"), LOGS)
def test_the_same_process_exported_in_another_order_has_nothing_new(
    scenario: str, unit: str
) -> None:
    """The second export has the same cases a year later, with the events of an instant the
    other way round. Whatever is not common can be explained by the order."""
    events = generated(scenario, 300, unit)
    later = [
        (f"later-{case}", activity, lifecycle, at + timedelta(days=365))
        for case, activity, lifecycle, at in reversed(events)
    ]
    boundary = (events[0][3] + timedelta(days=364)).isoformat()
    comparison = checked(grouped(events + later), period(None, boundary), period(boundary, None))

    found = set(classes(comparison).values())
    assert found <= {"common", "undetermined"}
    if unit != "1us":
        assert "undetermined" in found


# --- random logs against the record, one case and one order at a time ----------------------


class Case(NamedTuple):
    number: int
    form: Form
    dependent: bool
    a: str
    b: str

    def outcome(self, side: str) -> str:
        return self.a if side == "a" else self.b


def on_one_side(cases: Iterable[Case]) -> bool:
    remaining = list(cases)
    in_a = any(case.a == "selected" for case in remaining)
    return in_a != any(case.b == "selected" for case in remaining)


def by_the_record(cases: list[Case], ranking: list[int], limit: int) -> tuple[list[Any], int, bool]:
    """ADR-0041 as it is written, with every order tried and without anything shared."""
    spent, reached = 0, False
    rows: list[tuple[Any, ...]] = []
    change: str
    could_be: int | None
    size = {side: sum(c.outcome(side) == "selected" for c in cases) for side in ("a", "b")}
    for number in ranking:
        members = [case for case in cases if case.number == number]
        a = [case for case in members if case.a == "selected"]
        b = [case for case in members if case.b == "selected"]
        if not a and not b:
            continue
        change, could_be, unsure = "common", None, False
        if a and b:
            # Some of its order-dependent cases, placed elsewhere, leave it on one side only.
            moving = [case for case in members if case.dependent]
            unsure = any(
                on_one_side(case for case in members if not any(case is gone for gone in moved))
                for count in range(len(moving) + 1)
                for moved in combinations(moving, count)
            )
        else:
            side, other = ("a", "b") if a else ("b", "a")
            there = [case for case in cases if case.outcome(other) in ("selected", "borderline")]
            change = "undetermined"
            for form in sorted({case.form for case in a or b}):
                steps = sorted(step for instant in form for step in instant)
                candidates = sorted(
                    {c.form for c in there if sorted(s for i in c.form for s in i) == steps}
                )
                match = None
                for candidate in candidates:
                    if reached or spent + len(steps) > limit:
                        reached, change = True, "not_checked"
                        break
                    spent += len(steps)
                    if sequences_of(form) & sequences_of(candidate):
                        match = min(case.number for case in there if case.form == candidate)
                        break
                if change == "not_checked":
                    could_be = None
                    break
                if match is None:
                    change, could_be = f"only_in_{side}", None
                    break
                could_be = could_be or match
        dependent = [sum(case.dependent for case in selected) for selected in (a, b)]
        rows.append((number, change, len(a), len(b), *dependent, could_be, unsure))
    rows.sort(key=lambda row: -abs(row[2] * size["b"] - row[3] * size["a"]))
    return [(place, *row) for place, row in enumerate(rows, start=1)], spent, reached


@st.composite
def event_logs(draw: st.DrawFn) -> list[Event]:
    """Few activities, few instants and two days: many ties and matching steps."""
    events: list[Event] = []
    for case in range(draw(st.integers(0, 8))):
        start = START + timedelta(days=draw(st.integers(0, 1)))
        events += [
            (
                f"c{case}",
                activity,
                draw(st.sampled_from([None, None, None, "complete", "start"])),
                start + timedelta(minutes=draw(st.integers(0, 2))),
            )
            for activity in draw(st.lists(st.sampled_from("AB"), min_size=1, max_size=4))
        ]
    return draw(st.permutations(events))


CONDITIONS = st.sampled_from([None, None, None, ["A"], ["B"], ["A", "B"]])
SIDES = st.builds(
    lambda whole, starts_with, ends_with: replace(
        whole, starts_with=starts_with, ends_with=ends_with
    ),
    st.sampled_from([day(2), day(2), day(3), day(3), day(2, days=2), CaseFilter()]),
    CONDITIONS,
    CONDITIONS,
)


@given(event_logs(), SIDES, SIDES, st.sampled_from([LIMIT, LIMIT, 0, 3, 6, 10]))
@settings(max_examples=400, deadline=None)
def test_random_logs_follow_the_record(
    events: list[Event], a: CaseFilter, b: CaseFilter, limit: int
) -> None:
    grouping = grouped(events)
    comparison = checked(grouping, a, b, limit)

    sequences = dict(grouping.variants.select("number", "steps").iter_rows())
    cases = [
        Case(number, form_of(sequences[number], instants), instants is not None, in_a, in_b)
        for number, instants, in_a, in_b in cases_of(grouping, a, b).iter_rows()
        if number is not None
    ]
    ranking = grouping.variants.sort("position").get_column("number").to_list()
    rows, spent, reached = by_the_record(cases, ranking, limit)
    assert comparison.items.rows() == rows
    assert (comparison.compared_steps, comparison.limit_reached) == (spent, reached)


# --- the canonical form and the checksum ---------------------------------------------------

COLUMNS = [
    "place",
    "variant_number",
    "change",
    "a_cases",
    "b_cases",
    "a_order_dependent",
    "b_order_dependent",
    "could_be",
    "unsure",
]
GROUPING_CHECKSUM = "0" * 64
ANY = {"ends_with": None, "period": None, "starts_with": None, "version": 1}
NONE = {"variants": 0, "a_cases": 0, "b_cases": 0}

# Two results written out by hand: 2 March against 3 March, in the fixture with every class,
# with exactly the steps it needs; and 3 March against every case, with an unsure variant.
TWO_DAYS: dict[str, Any] = {
    "filter_a": {**ANY, "period": {"from_us": MARCH_2, "to_us": MARCH_2 + DAY}},
    "filter_b": {**ANY, "period": {"from_us": MARCH_2 + DAY, "to_us": MARCH_2 + 2 * DAY}},
    "max_steps": 13,
    "compared_steps": 13,
    "limit_reached": False,
    "totals": {
        "a": {
            "selected": 5,
            "borderline": 0,
            "without_steps": 0,
            "out": 6,
            "order_dependent": 2,
        },
        "b": {
            "selected": 6,
            "borderline": 0,
            "without_steps": 0,
            "out": 5,
            "order_dependent": 1,
        },
        "both": 0,
        "neither": 0,
        "classes": {
            "common": {"variants": 1, "a_cases": 2, "b_cases": 1},
            "only_in_a": {"variants": 1, "a_cases": 1, "b_cases": 0},
            "only_in_b": {"variants": 1, "a_cases": 0, "b_cases": 2},
            "undetermined": {"variants": 5, "a_cases": 2, "b_cases": 3},
            "not_checked": NONE,
        },
        "common_unsure": NONE,
    },
    "items": [
        (1, 6, "only_in_b", 0, 2, 0, 0, None, False),
        (2, 3, "common", 2, 1, 0, 0, None, False),
        (3, 2, "undetermined", 1, 0, 1, 0, 8, False),
        (4, 4, "only_in_a", 1, 0, 0, 0, None, False),
        (5, 5, "undetermined", 1, 0, 1, 0, 7, False),
        (6, 1, "undetermined", 0, 1, 0, 1, 3, False),
        (7, 7, "undetermined", 0, 1, 0, 0, 5, False),
        (8, 8, "undetermined", 0, 1, 0, 0, 2, False),
    ],
}
DAY_AGAINST_ALL: dict[str, Any] = {
    "filter_a": {**ANY, "period": {"from_us": MARCH_2 + DAY, "to_us": MARCH_2 + 2 * DAY}},
    "filter_b": ANY,
    "max_steps": 0,
    "compared_steps": 0,
    "limit_reached": False,
    "totals": {
        "a": {
            "selected": 3,
            "borderline": 0,
            "without_steps": 0,
            "out": 3,
            "order_dependent": 2,
        },
        "b": {
            "selected": 6,
            "borderline": 0,
            "without_steps": 0,
            "out": 0,
            "order_dependent": 3,
        },
        "both": 3,
        "neither": 0,
        "classes": {
            "common": {"variants": 2, "a_cases": 3, "b_cases": 6},
            "only_in_a": NONE,
            "only_in_b": NONE,
            "undetermined": NONE,
            "not_checked": NONE,
        },
        "common_unsure": {"variants": 1, "a_cases": 1, "b_cases": 2},
    },
    "items": [
        (1, 1, "common", 2, 4, 1, 2, None, False),
        (2, 2, "common", 1, 2, 1, 1, None, True),
    ],
}

# Computed from the rows above with the standard library, before the engine first ran.
PINNED_TWO_DAYS = "8baa1e231cc54628d5e537474810268d62b708f38fa0ee65a45925dd09d88517"
PINNED_DAY_AGAINST_ALL = "3861a20a977a106250d9167addfaa44b274cc13af410f4fd7f755d7b84453a8a"


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def checksum_by_hand(written: dict[str, Any]) -> str:
    """ADR-0040's method, from the rows written above and without the engine."""
    lines = "".join(compact(row) + "\n" for row in written["items"])
    digest = hashlib.sha256((compact(COLUMNS) + lines).encode()).hexdigest()
    content = {
        "algorithm": "variant-comparison",
        "algorithm_version": "1.0.0",
        "schema_version": 1,
        "grouping_checksum": GROUPING_CHECKSUM,
        "tables": {"variant_comparison_item": digest},
        **{name: value for name, value in written.items() if name != "items"},
    }
    return hashlib.sha256(compact(content).encode()).hexdigest()


@pytest.mark.parametrize(
    ("name", "a", "b", "written", "pinned"),
    [
        ("comparisons", day(2), day(3), TWO_DAYS, PINNED_TWO_DAYS),
        ("common-by-order", day(3), CaseFilter(), DAY_AGAINST_ALL, PINNED_DAY_AGAINST_ALL),
    ],
    ids=["two-days", "day-against-all"],
)
def test_the_checksum_is_pinned(
    name: str, a: CaseFilter, b: CaseFilter, written: dict[str, Any], pinned: str
) -> None:
    """A changed value means that every stored comparison would be computed differently, and
    computing one again would fail its job (ADR-0040).

    If the change is intended, raise ALGORITHM_VERSION (a rule changed) or SCHEMA_VERSION (the
    table or this form changed), and only then pin the new value.
    """
    comparison = checked(fixture(name), a, b, written["max_steps"])

    assert (ALGORITHM, ALGORITHM_VERSION) == ("variant-comparison", "1.0.0")
    assert comparison.items.rows() == written["items"]
    content = canonical(comparison, a, b, GROUPING_CHECKSUM)
    for part in ("filter_a", "filter_b", "max_steps", "compared_steps", "limit_reached", "totals"):
        assert content[part] == written[part]
    assert checksum_by_hand(written) == pinned
    assert checksum(comparison, a, b, GROUPING_CHECKSUM) == pinned


def test_the_items_have_the_columns_of_the_data_model() -> None:
    assert list(ITEM_SCHEMA) == COLUMNS


def test_the_checksum_covers_everything_the_record_lists() -> None:
    comparison = checked(fixture("comparisons"), day(2), day(3))
    totals = comparison.totals
    seen = {
        checksum(comparison, day(2), day(3), GROUPING_CHECKSUM),
        checksum(comparison, day(4), day(3), GROUPING_CHECKSUM),
        checksum(comparison, day(2), day(4), GROUPING_CHECKSUM),
        checksum(comparison, day(2), day(3), "1" * 64),
        *(
            checksum(changed, day(2), day(3), GROUPING_CHECKSUM)
            for changed in (
                replace(comparison, max_steps=LIMIT + 1),
                replace(comparison, compared_steps=12),
                replace(comparison, limit_reached=True),
                replace(comparison, totals=replace(totals, neither=1)),
                replace(comparison, totals=replace(totals, common_unsure=RowTotals(1, 0, 0))),
                *(
                    replace(comparison, items=edited(comparison.items, 2, **{column: value}))
                    for column, value in (
                        ("place", 9),
                        ("variant_number", 9),
                        ("change", "common"),
                        ("a_cases", 9),
                        ("b_cases", 9),
                        ("a_order_dependent", 9),
                        ("b_order_dependent", 9),
                        ("could_be", None),
                        ("unsure", True),
                    )
                ),
            )
        ),
    }

    assert len(seen) == 4 + 5 + 9


# --- the invariants can fail ---------------------------------------------------------------


def edited(table: pl.DataFrame, row: int, **values: Any) -> pl.DataFrame:
    rows = table.to_dicts()
    rows[row].update(values)
    return pl.DataFrame(rows, schema=table.schema)


def of_items(row: int, **values: Any) -> Callable[[Comparison], Comparison]:
    return lambda c: replace(c, items=edited(c.items, row, **values))


def of_totals(**values: Any) -> Callable[[Comparison], Comparison]:
    return lambda c: replace(c, totals=replace(c.totals, **values))


def of_side_a(**values: Any) -> Callable[[Comparison], Comparison]:
    return lambda c: replace(c, totals=replace(c.totals, a=replace(c.totals.a, **values)))


# The rows of TWO_DAYS, from 0: 6 only in B, 3 common, 2 undetermined (could be 8), 4 only in A,
# 5 undetermined (could be 7), and 1, 7 and 8 undetermined.
@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (of_side_a(out=7), "outcomes of 12 cases"),
        (of_side_a(out=5, borderline=1), "outcomes differ"),
        (of_side_a(selected=4, out=7), "5 cases in the rows, 4 selected"),
        (of_side_a(order_dependent=1), "2 order-dependent cases in the rows, 1 in total"),
        (of_totals(both=1), "1 cases on both sides, 0 selected"),
        (of_totals(neither=1), "1 cases on neither side"),
        (of_totals(classes=NO_CLASSES), "totals of the classes"),
        (of_totals(common_unsure=RowTotals(1, 2, 1)), "totals of the unsure"),
        (lambda c: replace(c, items=c.items[1:]), "cases in the rows"),
        (lambda c: replace(c, items=pl.concat([c.items, c.items[7:]])), "more than one row"),
        (of_items(3, a_cases=2), "1 variants whose counts differ"),
        (of_items(2, a_order_dependent=0), "1 variants whose counts differ"),
        (of_items(1, unsure=True), "1 variants wrongly marked as unsure"),
        (of_items(0, unsure=True), "1 variants wrongly marked as unsure"),
        (of_items(7, place=9), "places are not complete"),
        (lambda c: replace(c, items=c.items.reverse()), "places are not complete"),
        (
            lambda c: replace(
                c, items=c.items.with_columns((9 - pl.col("place")).alias("place")).reverse()
            ),
            "out of the display order",
        ),
        (of_items(3, change="only_in_b"), "class contradicts"),
        (of_items(1, change="only_in_a"), "class contradicts"),
        (of_items(3, change="common"), "class contradicts"),
        (of_items(3, change="new"), "class contradicts"),
        (of_items(3, change="not_checked"), "contradict whether the limit"),
        (lambda c: replace(c, limit_reached=True), "contradict whether the limit"),
        (lambda c: replace(c, compared_steps=c.max_steps + 1), "compared steps with a limit"),
        (of_items(2, could_be=None), "wrong or missing variant"),
        (of_items(3, could_be=3), "wrong or missing variant"),
        # Variant 4 exists, but only on the same side; 99 does not exist.
        (of_items(2, could_be=4), "the other side does not hold"),
        (of_items(2, could_be=99), "the other side does not hold"),
        # Variant 7 is on the other side, with other steps.
        (of_items(2, could_be=7), "1 variants could be one that has other steps"),
    ],
)
def test_a_broken_invariant_is_found(
    change: Callable[[Comparison], Comparison], problem: str
) -> None:
    grouping = fixture("comparisons")
    cases = cases_of(grouping, day(2), day(3))
    broken = change(compare(grouping.variants, cases, LIMIT))

    found = violations(broken, grouping.variants, cases, 11)
    assert any(problem in line for line in found), found


def test_a_one_sided_variant_turned_into_undetermined_is_found_by_its_steps_alone() -> None:
    """Variant 4 (Register, Close) exists in A only. Here it is said to be possibly variant 8
    (Ship, Pack), which B holds, and the totals of the classes agree with that."""
    grouping = fixture("comparisons")
    cases = cases_of(grouping, day(2), day(3))
    comparison = compare(grouping.variants, cases, LIMIT)
    moved = {
        **comparison.totals.classes,
        "only_in_a": NO_ROWS,
        "undetermined": RowTotals(variants=6, a_cases=3, b_cases=3),
    }
    broken = of_items(3, change="undetermined", could_be=8)(of_totals(classes=moved)(comparison))

    assert violations(broken, grouping.variants, cases, 11) == [
        "1 variants could be one that has other steps"
    ]


def test_an_unmarked_unsure_variant_is_found() -> None:
    grouping = fixture("common-by-order")
    cases = cases_of(grouping, day(2), day(3))
    comparison = compare(grouping.variants, cases, LIMIT)
    broken = of_items(1, unsure=False)(comparison)

    assert "1 variants wrongly marked as unsure or not unsure" in violations(
        broken, grouping.variants, cases, 6
    )


def test_cases_that_are_not_the_groupings_are_found() -> None:
    """One case fewer than the grouping has, and a selected case of an unknown variant."""
    grouping = fixture("comparisons")
    cases = cases_of(grouping, day(2), day(3))

    fewer = cases[1:]
    found = violations(compare(grouping.variants, fewer, LIMIT), grouping.variants, fewer, 11)
    assert "10 of the 11 cases compared" in found
    known = grouping.variants.filter(pl.col("number") != 6)
    found = violations(compare(known, cases, LIMIT), known, cases, 11)
    assert "side b: 4 cases in the rows, 6 selected" in found


def test_a_borderline_case_can_be_what_a_variant_could_be() -> None:
    """A5's last step was not recorded, so it is borderline when the last step has to be Close.
    The variant is selected in A only and could be itself."""
    grouping = fixture("comparisons")
    comparison = checked(grouping, day(2), day(2, ends_with=["Close"]))

    row = comparison.items.row(by_predicate=pl.col("variant_number") == 5, named=True)
    assert (row["change"], row["could_be"]) == ("undetermined", 5)
