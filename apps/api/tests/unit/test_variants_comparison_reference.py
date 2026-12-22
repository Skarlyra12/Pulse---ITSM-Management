"""The variant comparison engine against the independent reference (Phase 05, check after T8).

The reference (``variants_reference``) is a slow, literal reading of ADR-0039 and ADR-0041: it
decides the outcome of every case, tries every order inside every instant and compares every
candidate form. The engine is Polars and walks the forms. They are given the same grouping, the
same two filters and the same limit, and every part of the answer has to be the same: the
outcomes' totals, the class of every variant, ``could_be``, the unsure mark, the display order,
the compared steps and whether the limit was reached (AC-6, AC-7).

The engine is handed the outcomes that the reference gives, as the product hands it the outcomes
of its SQL: it does not decide them. The grouping it reads is the one of the grouping engine.

Three kinds of logs, all from fixed seeds or committed files:

- random logs with ties, repeated activities, events that are not steps, cases without a step and
  names outside ASCII, with random filters (periods with offsets, conditions on the first and the
  last step, both written in shuffled order with duplicates), at four limits each: none that
  matters, none at all, exactly what the check needs and one less;
- the committed datasets and the fifteen hand-calculated fixtures, with filters that are made
  from their own data, and the seven recorded comparisons;
- mirror (exchanged sides) and self-comparison, on the engine and on the reference.
"""

import json
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import polars as pl
import pytest
from test_variants_grouping_reference import FOLDERS, engine_frame, random_log
from variants_reference import (
    Event,
    UnknownActivitiesError,
    case_form,
    case_outcomes,
    compare,
    compatible,
    freeze,
    group,
    normalise_filter,
    read_events,
)
from variants_reference import reads_as_change as reference_reads_as_change

from pulse.modules.variants.engine import Grouping
from pulse.modules.variants.engine import group as group_events
from pulse.modules.variants.engine.comparison import CHANGES, ITEM_SCHEMA, Comparison, violations
from pulse.modules.variants.engine.comparison import compare as compare_engine
from pulse.modules.variants.engine.filters import CaseFilter, reads_as_change

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "variant-fixtures"
UNLIMITED = 5_000_000
ROUNDS = 40
WIDE_ROUNDS = 5
PERMUTED_TRIES = 400  # logs looked at with the reference alone
PERMUTED_CHECKED = 8  # of those, the ones with the engine
GENERATOR_ROUNDS = 600  # the reference alone, to see that the logs have what they are meant to

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
OFFSETS = (0, 0, 60, -300, 330, 840, -720)

type Outcomes = tuple[dict[str, str], dict[str, str]]


# --- the engine's input, and both results as plain values ---------------------------------------


def engine_input(grouping: Grouping, outcomes: Outcomes) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The variants and the cases of the grouping engine, with the outcomes of the reference."""
    cases = grouping.cases.select("case_id", "variant_number", "instants").with_columns(
        pl.col("case_id").replace_strict(outcomes[0], return_dtype=pl.String).alias("a"),
        pl.col("case_id").replace_strict(outcomes[1], return_dtype=pl.String).alias("b"),
    )
    return grouping.variants.select("number", "position", "steps"), cases.drop("case_id")


def engine_result(
    grouping: Grouping, outcomes: Outcomes, limit: int, rng: random.Random | None = None
) -> Comparison:
    """The engine's comparison, once its own invariants hold. With ``rng``, the rows of both
    tables are handed over in a shuffled order."""
    variants, cases = engine_input(grouping, outcomes)
    if rng is not None:
        variants = variants.sample(fraction=1.0, shuffle=True, seed=rng.randrange(2**31))
        cases = cases.sample(fraction=1.0, shuffle=True, seed=rng.randrange(2**31))
    comparison = compare_engine(variants, cases, limit)
    assert violations(comparison, variants, cases, grouping.totals.cases) == []
    return comparison


def engine_view(c: Comparison) -> dict[str, Any]:
    totals = c.totals
    return {
        "totals_a": totals.a.canonical(),
        "totals_b": totals.b.canonical(),
        "both": totals.both,
        "neither": totals.neither,
        "classes": {change: totals.classes[change].canonical() for change in CHANGES},
        "common_unsure": totals.common_unsure.canonical(),
        "max_steps": c.max_steps,
        "compared_steps": c.compared_steps,
        "limit_reached": c.limit_reached,
        "items": [dict(row) for row in c.items.iter_rows(named=True)],
    }


def reference_view(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "totals_a": r["totals_a"],
        "totals_b": r["totals_b"],
        "both": r["both"],
        "neither": r["neither"],
        "classes": {
            row["change"]: {k: row[k] for k in ("variants", "a_cases", "b_cases")}
            for row in r["classes"]
        },
        "common_unsure": r["common_unsure"],
        "max_steps": r["max_steps"],
        "compared_steps": r["compared_steps"],
        "limit_reached": r["limit_reached"],
        "items": [{name: row[name] for name in ITEM_SCHEMA} for row in r["items"]],
    }


def shortened(value: Any) -> str:
    text = repr(value)
    return text if len(text) <= 300 else text[:300] + "..."


type Filters = tuple[dict[str, Any], dict[str, Any]]


def outcomes_of(reference_grouping: dict[str, Any], given: Filters) -> Outcomes:
    return case_outcomes(reference_grouping, given[0]), case_outcomes(reference_grouping, given[1])


def differences(
    events: list[Event], given: Filters, limit: int, rng: random.Random | None = None
) -> list[str]:
    """Where the engine and the reference differ on these events, filters and limit."""
    reference_grouping = group(events)
    engine = engine_result(
        group_events(engine_frame(events)), outcomes_of(reference_grouping, given), limit, rng
    )
    ours = engine_view(engine)
    theirs = reference_view(compare(reference_grouping, given[0], given[1], limit))
    return [
        f"{key}: engine {shortened(ours[key])}, reference {shortened(theirs[key])}"
        for key in ours
        if ours[key] != theirs[key]
    ]


def still_differs(events: list[Event], given: Filters, limit: int) -> bool:
    try:
        return bool(differences(events, given, limit))
    except UnknownActivitiesError:  # a filter that names an activity that is gone shows nothing
        return False


def smallest(events: list[Event], given: Filters, limit: int) -> list[Event]:
    """Events removed one at a time while the two sides still differ: the report of a failure."""
    current = list(events)
    shrunk = True
    while shrunk:
        shrunk = False
        for place in range(len(current)):
            trial = current[:place] + current[place + 1 :]
            if trial and still_differs(trial, given, limit):
                current, shrunk = trial, True
                break
    return current


def assert_agree(
    events: list[Event], given: Filters, limit: int, rng: random.Random | None = None
) -> None:
    found = differences(events, given, limit, rng)
    if found:
        raise AssertionError(
            f"{found[:3]}\nfilters: {given}, limit {limit}\n"
            f"smallest log that shows it: {smallest(events, given, limit)}"
        )


# --- random logs and filters -------------------------------------------------------------------


# --- random logs and filters ---


def written(moment_us: int, rng: random.Random) -> str:
    """The time with an offset of the kind that people write, in another zone than UTC."""
    zone = timezone(timedelta(minutes=rng.choice(OFFSETS)))
    moment = (EPOCH + timedelta(microseconds=moment_us)).astimezone(zone)
    return moment.isoformat(timespec="microseconds").replace("+00:00", rng.choice(["Z", "+00:00"]))


def listed(names: list[str], rng: random.Random) -> list[str]:
    """Some of the names, with a duplicate, in a shuffled order."""
    chosen = rng.sample(names, rng.randrange(1, len(names) + 1))
    chosen += rng.sample(chosen, 1)
    rng.shuffle(chosen)
    return chosen


def random_filter(events: list[Event], steps_of: list[str], rng: random.Random) -> dict[str, Any]:
    """A filter of this log: a period between times of the log, and conditions on the first and
    the last step. Any part may be missing."""
    given: dict[str, Any] = {}
    times = sorted({e["timestamp_us"] for e in events})
    if rng.random() < 0.5:
        low, high = rng.choice(times) - rng.choice((0, 1)), rng.choice(times) + 1
        if rng.random() < 0.2:
            given["period"] = {"from": written(low, rng), "to": None}
        elif low < high:
            given["period"] = {"from": written(low, rng), "to": written(high, rng)}
    if steps_of and rng.random() < 0.5:
        given["starts_with"] = listed(steps_of, rng)
    if steps_of and rng.random() < 0.5:
        given["ends_with"] = listed(steps_of, rng)
    return given


def random_filters(events: list[Event], rng: random.Random) -> Filters:
    steps_of = sorted({e["activity"] for e in events if e["lifecycle"] in (None, "complete")})
    times = sorted({e["timestamp_us"] for e in events})
    if rng.random() < 0.4 and len(times) > 1:
        # Two adjoining periods, as a comparison of before and after is made.
        middle = rng.choice(times[1:])
        shared = {"starts_with": listed(steps_of, rng)} if steps_of and rng.random() < 0.5 else {}
        return (
            {**shared, "period": {"from": written(times[0] - 1, rng), "to": written(middle, rng)}},
            {**shared, "period": {"from": written(middle, rng), "to": written(times[-1] + 1, rng)}},
        )
    return random_filter(events, steps_of, rng), random_filter(events, steps_of, rng)


def limits_of(events: list[Event], given: Filters, rng: random.Random) -> list[int]:
    """No limit that matters, none at all, exactly the steps that the checks need, one less, and
    a random part of them."""
    spent = compare(group(events), given[0], given[1], UNLIMITED)["compared_steps"]
    return sorted({UNLIMITED, 0, spent, max(spent - 1, 0), rng.randrange(spent + 1)})


def tied_log(rng: random.Random) -> list[Event]:
    """Many cases that put two or three steps of two or three activities at one instant, so that
    both sides meet in the same variants and many cases depend on the order."""
    names = rng.sample(["A", "B", "é", "日本"], rng.randrange(2, 4))
    events: list[Event] = []
    for number in range(rng.randrange(12, 31)):
        at = rng.randrange(0, 40)
        for _ in range(rng.randrange(1, 4)):
            for _ in range(rng.choice((1, 2, 2, 3, 3))):
                events.append(
                    {
                        "case_id": f"t{number:02}",
                        "activity": rng.choice(names),
                        "timestamp_us": at,
                        "lifecycle": rng.choice((None, None, None, "complete", "start")),
                        "position": len(events),
                    }
                )
            at += rng.choice((1, 3, 10))
    return events


def permuted_log(rng: random.Random) -> tuple[list[Event], Filters]:
    """Cases that run the same three activities in any order, cut into instants in any way: early
    cases and late ones, with the filters of the two periods. A variant of one period can be
    explained by several forms that are the variants of the other, which is where ``could_be``
    has a first match to choose."""
    names = rng.sample(["A", "B", "C", "é", "日本"], 3)
    events: list[Event] = []
    for number in range(rng.randrange(10, 25)):
        at = rng.randrange(0, 20) if number % 2 == 0 else rng.randrange(30, 50)
        order = rng.sample(names, 3)
        cut = rng.choice(([3], [1, 2], [2, 1], [1, 1, 1], [1, 1, 1], [1, 2], [2, 1]))
        place = 0
        for size in cut:
            for name in order[place : place + size]:
                events.append(
                    {
                        "case_id": f"p{number:02}",
                        "activity": name,
                        "timestamp_us": at,
                        "lifecycle": None,
                        "position": len(events),
                    }
                )
            place += size
            at += rng.choice((1, 3))
    middle = written(25, rng)
    return events, (
        {"period": {"from": None, "to": middle}},
        {"period": {"from": middle, "to": None}},
    )


def forms_that_match_apart(reference_grouping: dict[str, Any], given: Filters) -> int:
    """Variants of one side whose first form and last form are explained by different variants of
    the other side: how many, by the reference's own definitions."""
    outcomes = outcomes_of(reference_grouping, given)
    variants = {v["number"]: v for v in reference_grouping["variant_rows"]}
    rows = [r for r in reference_grouping["case_rows"] if r["variant_number"] is not None]
    count = 0
    for item in compare(reference_grouping, given[0], given[1], UNLIMITED)["items"]:
        if item["change"] != "undetermined":
            continue
        mine, far = outcomes[0 if item["a_cases"] else 1], outcomes[1 if item["a_cases"] else 0]
        forms = {
            freeze(case_form(r, variants[r["variant_number"]]))
            for r in rows
            if r["variant_number"] == item["variant_number"] and mine[r["case_id"]] == "selected"
        }
        pool: dict[Any, int] = {}
        for r in rows:
            if far[r["case_id"]] in ("selected", "borderline"):
                form = freeze(case_form(r, variants[r["variant_number"]]))
                pool[form] = min(pool.get(form, r["variant_number"]), r["variant_number"])
        firsts = []
        for form in sorted(forms):
            steps = sorted(s for instant in form for s in instant)
            for candidate in sorted(pool):
                if sorted(s for i in candidate for s in i) == steps and compatible(form, candidate):
                    firsts.append(pool[candidate])
                    break
        count += len(firsts) > 1 and firsts[0] != firsts[-1]
    return count


def any_log(rng: random.Random, number: int) -> list[Event]:
    """Ordinary random logs, wide ones and logs with many ties, in turn."""
    if number % 2 == 1:
        return tied_log(rng)
    return random_log(rng, wide=number % 6 == 0)


def test_variants_whose_forms_are_explained_by_different_variants_give_the_same_could_be() -> None:
    """The engine takes the first match of the first form. A log in which a variant has several
    forms that different variants explain is where another choice shows."""
    rng = random.Random(20261236)  # noqa: S311
    checked = 0
    for _ in range(PERMUTED_TRIES):
        log, given = permuted_log(rng)
        if not forms_that_match_apart(group(log), given):
            continue
        for limit in (UNLIMITED, 6):
            assert_agree(log, given, limit, rng)
        checked += 1
        if checked == PERMUTED_CHECKED:
            break
    assert checked == PERMUTED_CHECKED


def test_random_logs_with_fixed_seeds_give_the_same_comparison() -> None:
    rng = random.Random(20261231)  # noqa: S311
    compared = 0
    for number in range(ROUNDS):  # a limit at 0, at what is used and one less come with each
        log = any_log(rng, number)
        given = random_filters(log, rng)
        for limit in limits_of(log, given, rng):
            assert_agree(log, given, limit, rng)
            compared += 1
    # Limits that fall together (a log that checks nothing) count once.
    assert compared >= ROUNDS * 3 // 2


def test_wide_random_logs_with_ties_give_the_same_comparison() -> None:
    rng = random.Random(20261232)  # noqa: S311
    for _ in range(WIDE_ROUNDS):
        log = random_log(rng, wide=True)
        given = random_filters(log, rng)
        for limit in limits_of(log, given, rng):
            assert_agree(log, given, limit, rng)


def test_the_random_logs_have_what_they_are_meant_to_have() -> None:
    """The generator is not vacuous: every kind of result occurs, in many comparisons."""
    rng = random.Random(20261231)  # noqa: S311
    seen: Counter[str] = Counter()
    for round_number in range(GENERATOR_ROUNDS):
        log = any_log(rng, round_number)
        given = random_filters(log, rng)
        reference_grouping = group(log)
        outcomes = outcomes_of(reference_grouping, given)
        in_variant: dict[int, list[str]] = {}
        for row in reference_grouping["case_rows"]:
            in_variant.setdefault(row["variant_number"], []).append(row["case_id"])
        result = compare(reference_grouping, given[0], given[1], UNLIMITED)
        one_less = max(result["compared_steps"] - 1, 0)
        short = compare(reference_grouping, given[0], given[1], one_less)
        for item in [*result["items"], *short["items"]]:
            seen[f"variants that are {item['change']}"] += 1
            seen["variants with a could_be"] += item["could_be"] is not None
            if item["change"] == "common":
                certain_on_both = (
                    item["a_cases"] > item["a_order_dependent"]
                    and item["b_cases"] > item["b_order_dependent"]
                )
                seen["unsure common variants"] += item["unsure"]
                seen["common variants certain because both sides have a certain case"] += (
                    certain_on_both
                )
                seen["common variants certain because both sides have the same cases"] += (
                    not item["unsure"] and not certain_on_both
                )
            if item["change"] == "undetermined":
                other = outcomes[1] if item["a_cases"] else outcomes[0]
                held = [other[c] for c in in_variant[item["could_be"]]]
                seen["undetermined variants explained only by a borderline case"] += (
                    "selected" not in held
                )
                seen["undetermined variants that could be another variant"] += (
                    item["could_be"] != item["variant_number"]
                )
                seen["a could_be that is the variant itself"] += (
                    item["could_be"] == item["variant_number"]
                )
        seen["comparisons"] += 1
        seen["borderline cases"] += result["totals_a"]["borderline"] > 0
        seen["cases without a step"] += result["totals_a"]["without_steps"] > 0
        seen["cases out of a period"] += result["totals_b"]["out"] > 0
        seen["filters that read as a change"] += result["reads_as_change"]
        seen["a limit that was reached"] += short["limit_reached"]
        seen["a side with no selected case"] += 0 in (
            result["totals_a"]["selected"],
            result["totals_b"]["selected"],
        )
        seen["a comparison that checked something"] += result["compared_steps"] > 0
    needed = {
        "variants that are common": 200,
        "variants that are only_in_a": 100,
        "variants that are only_in_b": 100,
        "variants that are undetermined": 100,
        "variants that are not_checked": 30,
        "unsure common variants": 100,
        "common variants certain because both sides have a certain case": 30,
        "common variants certain because both sides have the same cases": 30,
        "undetermined variants explained only by a borderline case": 30,
        "undetermined variants that could be another variant": 30,
        "a could_be that is the variant itself": 30,
        "logs with forms that different variants explain": 30,
        "variants with a could_be": 100,
        "borderline cases": 100,
        "cases without a step": 20,
        "cases out of a period": 100,
        "filters that read as a change": 30,
        "a limit that was reached": 30,
        "a side with no selected case": 20,
        "a comparison that checked something": 100,
    }
    for _ in range(PERMUTED_TRIES):
        log, given = permuted_log(rng)
        seen["logs with forms that different variants explain"] += bool(
            forms_that_match_apart(group(log), given)
        )
    lacking = {feature: seen[feature] for feature, count in needed.items() if seen[feature] < count}
    assert lacking == {}, dict(seen)


# --- the committed datasets and fixtures -----------------------------------------------------


def filters_from(events: list[Event], rng: random.Random) -> list[Filters]:
    """Filters made from the log's own data: its halves in time, its commonest first and last
    steps, and a period and a condition together."""
    times = sorted({e["timestamp_us"] for e in events})
    steps = [e["activity"] for e in events if e["lifecycle"] in (None, "complete")]
    middle = times[len(times) // 2]
    first = Counter(steps).most_common(1)[0][0] if steps else None
    halves: Filters = (
        {"period": {"from": written(times[0] - 1, rng), "to": written(middle, rng)}},
        {"period": {"from": written(middle, rng), "to": written(times[-1] + 1, rng)}},
    )
    found: list[Filters] = [halves, ({}, {}), (halves[0], {})]
    if first is not None:
        found += [
            ({"starts_with": [first]}, {"ends_with": [first]}),
            ({**halves[0], "starts_with": [first]}, {**halves[1], "starts_with": [first]}),
            ({"ends_with": sorted(set(steps))}, {"starts_with": sorted(set(steps), reverse=True)}),
        ]
    return found


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda folder: folder.name)
def test_committed_datasets_and_fixtures_give_the_same_comparison(folder: Path) -> None:
    events = read_events(folder / "events.csv")
    rng = random.Random(7)  # noqa: S311
    for given in filters_from(events, rng):
        for limit in limits_of(events, given, rng)[-1:]:  # no limit that matters
            assert_agree(events, given, limit, rng)


def recorded() -> list[tuple[str, int, dict[str, Any]]]:
    return [
        (path.parent.name, number, item)
        for path in sorted(FIXTURES.glob("*/expected.json"))
        for number, item in enumerate(json.loads(path.read_text()).get("comparisons", []), 1)
    ]


@pytest.mark.parametrize(
    ("name", "number", "expected"),
    [pytest.param(*row, id=f"{row[0]}-{row[1]}") for row in recorded()],
)
def test_the_engine_and_the_reference_both_give_the_recorded_comparison(
    name: str, number: int, expected: dict[str, Any]
) -> None:
    """The two sides could agree and both be wrong: the fixtures are worked out by hand."""
    events = read_events(FIXTURES / name / "events.csv")
    given = (expected["a"], expected["b"])
    limit = expected["max_steps"]
    assert_agree(events, given, limit)
    result = compare(group(events), given[0], given[1], limit)
    assert result["limit_reached"] is expected["limit_reached"]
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
        for row in result["items"]
    ] == expected["items"]
    if "reads_as_change" in expected:
        assert result["reads_as_change"] is expected["reads_as_change"]


# --- filters: one canonical form, and the words ----------------------------------------------


def test_random_filters_have_the_canonical_form_and_the_words_of_the_reference() -> None:
    rng = random.Random(20261233)  # noqa: S311
    for _ in range(ROUNDS * 2):
        log = random_log(rng)
        one, other = random_filters(log, rng)
        for given in (one, other):
            assert CaseFilter.parse(given).canonical() == normalise_filter(given), given
        assert reads_as_change(CaseFilter.parse(one), CaseFilter.parse(other)) is (
            reference_reads_as_change(normalise_filter(one), normalise_filter(other))
        ), (one, other)


# --- mirror and self-comparison (AC-7) ----------------------------------------------------------


def mirrored(change: str) -> str:
    return {"only_in_a": "only_in_b", "only_in_b": "only_in_a"}.get(change, change)


def test_exchanged_sides_give_the_mirror_image_on_both_sides() -> None:
    rng = random.Random(20261234)  # noqa: S311
    for number in range(ROUNDS // 2):
        log = any_log(rng, number)
        one, other = random_filters(log, rng)
        limit = rng.choice((UNLIMITED, 0, 8, 25))
        grouping = group_events(engine_frame(log))
        reference_grouping = group(log)
        outcomes = outcomes_of(reference_grouping, (one, other))
        forward = engine_result(grouping, outcomes, limit)
        backward = engine_result(grouping, (outcomes[1], outcomes[0]), limit)
        ours, theirs = engine_view(forward), engine_view(backward)
        mirror = [replace_sides(row) for row in ours["items"]]
        assert mirror == theirs["items"], (log, one, other, limit)
        assert (ours["totals_a"], ours["totals_b"]) == (theirs["totals_b"], theirs["totals_a"])
        assert (ours["both"], ours["neither"]) == (theirs["both"], theirs["neither"])
        assert ours["common_unsure"] == {
            "variants": theirs["common_unsure"]["variants"],
            "a_cases": theirs["common_unsure"]["b_cases"],
            "b_cases": theirs["common_unsure"]["a_cases"],
        }
        assert (ours["compared_steps"], ours["limit_reached"]) == (
            theirs["compared_steps"],
            theirs["limit_reached"],
        )
        # And the reference is its own mirror: the check is not one-sided.
        reference_forward = compare(reference_grouping, one, other, limit)
        reference_backward = compare(reference_grouping, other, one, limit)
        assert [replace_sides(row) for row in reference_view(reference_forward)["items"]] == (
            reference_view(reference_backward)["items"]
        )


def replace_sides(row: dict[str, Any]) -> dict[str, Any]:
    """An item as it reads with the sides exchanged."""
    return row | {
        "change": mirrored(row["change"]),
        "a_cases": row["b_cases"],
        "b_cases": row["a_cases"],
        "a_order_dependent": row["b_order_dependent"],
        "b_order_dependent": row["a_order_dependent"],
    }


def test_a_filter_compared_with_itself_has_only_common_variants_and_no_check() -> None:
    rng = random.Random(20261235)  # noqa: S311
    for number in range(ROUNDS // 2):
        log = any_log(rng, number)
        one = random_filters(log, rng)[0]
        reference_grouping = group(log)
        outcome = case_outcomes(reference_grouping, one)
        result = engine_result(group_events(engine_frame(log)), (outcome, outcome), UNLIMITED)
        selected = sum(value == "selected" for value in outcome.values())
        assert set(result.items["change"].to_list()) <= {"common"}, (log, one)
        assert not any(result.items["unsure"].to_list()), (log, one)
        assert (result.totals.both, result.totals.a.selected) == (selected, selected)
        assert result.totals.neither == len(outcome) - selected
        assert (result.compared_steps, result.limit_reached) == (0, False)
        assert result.totals.a == result.totals.b
        assert result.items["a_cases"].to_list() == result.items["b_cases"].to_list()
        assert differences(log, (one, one), UNLIMITED) == []


# --- each check can fail ----------------------------------------------------------------------

LOG_WITH_A_TIE: list[Event] = [
    # c1 and c2 are in the first period, c3 to c7 in the second (from instant 15).
    # c1: B and A at one instant, then C (order-dependent). c2: D and E at one instant.
    {"case_id": "c1", "activity": "B", "timestamp_us": 5, "lifecycle": None, "position": 0},
    {"case_id": "c1", "activity": "A", "timestamp_us": 5, "lifecycle": None, "position": 1},
    {"case_id": "c1", "activity": "C", "timestamp_us": 9, "lifecycle": None, "position": 2},
    {"case_id": "c2", "activity": "D", "timestamp_us": 2, "lifecycle": None, "position": 3},
    {"case_id": "c2", "activity": "E", "timestamp_us": 2, "lifecycle": None, "position": 4},
    # c3: A, B, C in turn. c4: D and E at one instant. c5: C alone. c6: a start event only.
    {"case_id": "c3", "activity": "A", "timestamp_us": 20, "lifecycle": None, "position": 5},
    {"case_id": "c3", "activity": "B", "timestamp_us": 21, "lifecycle": None, "position": 6},
    {"case_id": "c3", "activity": "C", "timestamp_us": 22, "lifecycle": None, "position": 7},
    {"case_id": "c4", "activity": "D", "timestamp_us": 40, "lifecycle": None, "position": 8},
    {"case_id": "c4", "activity": "E", "timestamp_us": 40, "lifecycle": None, "position": 9},
    {"case_id": "c5", "activity": "C", "timestamp_us": 30, "lifecycle": None, "position": 10},
    {"case_id": "c6", "activity": "A", "timestamp_us": 31, "lifecycle": "start", "position": 11},
]
FIRST: dict[str, Any] = {
    "period": {"from": "1970-01-01T00:00:00Z", "to": "1970-01-01T00:00:00.000015Z"}
}
SECOND: dict[str, Any] = {"period": {"from": "1970-01-01T00:00:00.000015Z", "to": None}}


def spoilable() -> Comparison:
    """Undetermined both ways with a could_be, one-sided, common and unsure, a case without a
    step, and checks that cost steps: every part of a result is there to be spoiled."""
    reference_grouping = group(LOG_WITH_A_TIE)
    outcomes = outcomes_of(reference_grouping, (FIRST, SECOND))
    return engine_result(group_events(engine_frame(LOG_WITH_A_TIE)), outcomes, UNLIMITED)


def test_a_log_that_both_sides_agree_on_is_reported_as_agreeing() -> None:
    assert differences(LOG_WITH_A_TIE, (FIRST, SECOND), UNLIMITED) == []
    result = spoilable()
    assert sorted(result.items["change"].to_list()) == [
        "common",
        "only_in_b",
        "undetermined",
        "undetermined",
    ]
    assert result.totals.common_unsure.variants == 1
    assert result.items["could_be"].null_count() == 2
    assert (result.compared_steps, result.totals.b.without_steps) == (6, 1)


@pytest.mark.parametrize(
    "spoil",
    [
        lambda c: replace(c, compared_steps=c.compared_steps + 1),
        lambda c: replace(c, limit_reached=not c.limit_reached),
        lambda c: replace(c, max_steps=c.max_steps - 1),
        lambda c: replace(c, items=c.items.with_columns(pl.col("could_be") + 1)),
        lambda c: replace(c, items=c.items.with_columns(pl.col("place").reverse())),
        lambda c: replace(c, items=c.items.with_columns(pl.col("unsure").not_())),
        lambda c: replace(c, items=c.items.with_columns(pl.lit("only_in_a").alias("change"))),
        lambda c: replace(c, items=c.items.with_columns(pl.col("b_cases") + 1)),
        lambda c: replace(c, items=c.items.with_columns(pl.col("a_order_dependent") + 1)),
        lambda c: replace(c, totals=replace(c.totals, both=c.totals.both + 1)),
        lambda c: replace(c, totals=replace(c.totals, neither=c.totals.neither + 1)),
        lambda c: replace(
            c, totals=replace(c.totals, a=replace(c.totals.a, borderline=c.totals.a.borderline + 1))
        ),
        lambda c: replace(
            c,
            totals=replace(c.totals, common_unsure=replace(c.totals.common_unsure, variants=0)),
        ),
    ],
    ids=[
        "compared steps",
        "limit flag",
        "limit",
        "could be",
        "display order",
        "unsure mark",
        "class",
        "count",
        "order-dependent count",
        "both",
        "neither",
        "outcome total",
        "unsure total",
    ],
)
def test_a_spoiled_comparison_is_reported(spoil: Callable[[Comparison], Comparison]) -> None:
    ours = engine_view(spoil(spoilable()))
    theirs = reference_view(compare(group(LOG_WITH_A_TIE), FIRST, SECOND, UNLIMITED))
    assert any(ours[key] != theirs[key] for key in ours)
