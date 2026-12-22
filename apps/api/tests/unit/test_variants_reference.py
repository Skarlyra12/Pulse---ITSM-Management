"""The independent reference for variants, comparisons and clusters (Phase 05, T3).

Two things are tested here: that ``variants_reference`` agrees with every hand-calculated
fixture in ``datasets/synthetic/variant-fixtures/``, and that it satisfies the general claims of
ADR-0039, ADR-0041 and ADR-0042 on random logs, with fixed seeds. The claims are the ones that
``docs/engineering/ai-engineering/phase-05/evidence/g1_spec_check.py`` checks for the records;
here they are checked against the reference, which tries every order and fills the textbook
table, so that the engines can later be checked against it.
"""

import json
import random
from collections import Counter
from itertools import combinations, pairwise, permutations, product
from math import prod
from pathlib import Path
from typing import Any

import pytest
from variants_reference import (
    DifferenceTooLongError,
    Event,
    Form,
    Grouping,
    InvalidCaseFilterError,
    TooManyOrdersError,
    UnknownActivitiesError,
    canonical,
    case_form,
    case_outcomes,
    cluster,
    compare,
    compatible,
    difference,
    distance,
    group,
    normalise_filter,
    read_events,
    to_microseconds,
)

FIXTURES = Path(__file__).parents[4] / "datasets" / "synthetic" / "variant-fixtures"
FOLDERS = sorted(path for path in FIXTURES.iterdir() if (path / "events.csv").is_file())
UNLIMITED = 10**9
ROUNDS = 1500


# --- the hand-calculated fixtures ---------------------------------------------------------------


def grouping_view(g: Grouping) -> dict[str, Any]:
    """The reference's grouping, written the way the fixtures write it: names, not numbers."""
    names = {r["number"]: r["activity"] for r in g["activity_rows"]}
    cases_of: dict[int, list[str]] = {}
    for row in g["case_rows"]:
        if row["variant_number"] is not None:
            cases_of.setdefault(row["variant_number"], []).append(row["case_id"])
    ranked = sorted(g["variant_rows"], key=lambda v: v["position"])
    return {
        "events": g["events"],
        "steps": g["steps"],
        "other_events": {r["lifecycle"]: r["events"] for r in g["other_events"]},
        "cases": g["cases"],
        "cases_with_steps": g["cases_with_steps"],
        "cases_with_other_events": g["cases_with_other_events"],
        "order_dependent": g["order_dependent_cases"],
        "activities": [r["activity"] for r in g["activity_rows"]],
        "never_a_step": g["activities_never_completed"],
        "without_steps": [r["case_id"] for r in g["case_rows"] if r["variant_number"] is None],
        "variants": [
            {
                "steps": [names[n] for n in v["steps"]],
                "number": v["number"],
                "position": v["position"],
                "rank": v["rank"],
                "tied": v["tied"],
                "cases": cases_of[v["number"]],
                "order_dependent": v["order_dependent_cases"],
            }
            for v in ranked
        ],
    }


def comparison_view(r: dict[str, Any]) -> dict[str, Any]:
    sides = (r["totals_a"], r["totals_b"])
    return {
        "selected": [s["selected"] for s in sides],
        "borderline": [s["borderline"] for s in sides],
        "without_steps": [s["without_steps"] for s in sides],
        "order_dependent": [s["order_dependent"] for s in sides],
        "both": r["both"],
        "neither": r["neither"],
        "limit_reached": r["limit_reached"],
        "reads_as_change": r["reads_as_change"],
        "common_unsure": r["common_unsure"],
        "items": [
            {
                "number": i["variant_number"],
                "change": i["change"],
                "a": i["a_cases"],
                "b": i["b_cases"],
                "a_order_dependent": i["a_order_dependent"],
                "b_order_dependent": i["b_order_dependent"],
                "could_be": i["could_be"],
                "unsure": i["unsure"],
            }
            for i in r["items"]
        ],
    }


def clustering_view(r: dict[str, Any], g: Grouping) -> dict[str, Any]:
    """Variants are named by position in the fixtures."""
    place = {v["number"]: v["position"] for v in g["variant_rows"]}

    def positions(numbers: list[int]) -> list[int]:
        return sorted(place[n] for n in numbers)

    return {
        "max_variants": r["max_variants"],
        "max_steps": r["max_steps"],
        "min_cases": r["min_cases"],
        "too_long": positions(r["excluded"]["too_long"]),
        "too_rare": positions(r["excluded"]["too_rare"]),
        "alone": positions(r["excluded"]["alone"]),
        "unavailable": r["unavailable"],
        "members": {
            str(t): {
                str(place[m["variant_number"]]): [place[m["representative"]], m["distance"]]
                for m in members
            }
            for t, members in r["members"].items()
        },
    }


def operations(changes: list[dict[str, Any]]) -> list[str]:
    """A difference, written the way the fixtures write it."""
    texts = {
        "keep": lambda c: f"keep {c['from_activity']}",
        "replace": lambda c: f"replace {c['from_activity']} {c['to_activity']}",
        "remove": lambda c: f"remove {c['from_activity']}",
        "add": lambda c: f"add {c['to_activity']}",
    }
    return [texts[c["op"]](c) for c in changes]


def differences(expected: dict[str, Any], actual: dict[str, Any], where: str) -> list[str]:
    """What the fixture says by hand, against what the reference says. A key of the fixture that
    the reference has no answer for is a difference too, so that nothing is skipped silently."""
    missing = {k: None for k in expected if k not in actual}
    found = {**actual, **missing}
    return [
        f"{where}.{key}: by hand {value!r}, reference {found[key]!r}"
        for key, value in expected.items()
        if found[key] != value
    ]


def check_fixture(folder: Path) -> list[str]:
    expected = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
    g = group(read_events(folder / "events.csv"))
    name = folder.name
    found: list[str] = []
    if "grouping" in expected:
        found += differences(expected["grouping"], grouping_view(g), f"{name}.grouping")
    if "compatible" in expected:
        forms = forms_of(g)
        pairs = [[a, b] for a, b in combinations(forms, 2) if compatible(forms[a], forms[b])]
        found += differences({"pairs": expected["compatible"]}, {"pairs": pairs}, name)
    for n, f in enumerate(expected.get("filters", [])):
        outcome = case_outcomes(g, f["given"])
        actual: dict[str, Any] = {
            o: [c for c, result in outcome.items() if result == o]
            for o in ("selected", "borderline", "without_steps", "out")
        }
        actual["canonical"] = canonical(normalise_filter(f["given"]))
        wanted = {k: v for k, v in f.items() if k != "given"}
        found += differences(wanted, actual, f"{name}.filters[{n}]")
    for n, c in enumerate(expected.get("comparisons", [])):
        by_hand = {k: v for k, v in c.items() if k not in ("a", "b", "max_steps")}
        view = comparison_view(compare(g, c["a"], c["b"], c["max_steps"]))
        found += differences(by_hand, view, f"{name}.comparisons[{n}]")
    for n, c in enumerate(expected.get("clusterings", [])):
        result = cluster(g["variant_rows"], c["max_variants"], c["max_steps"])
        if "members" in c:
            assert result["unavailable"] is None
            assert result["excluded"]["alone"] == []
        found += differences(c, clustering_view(result, g), f"{name}.clusterings[{n}]")
    for a, b, changes in expected.get("differences", []):
        found += differences(
            {"list": changes}, {"list": operations(difference(a, b)["changes"])}, name
        )
    if "positions" in expected:
        names = {r["number"]: r["activity"] for r in g["activity_rows"]}
        spelled = {
            str(v["position"]): "".join(names[n] for n in v["steps"]) for v in g["variant_rows"]
        }
        found += differences({"positions": expected["positions"]}, {"positions": spelled}, name)
    return found


def test_there_are_fifteen_fixtures() -> None:
    assert len(FOLDERS) == 15


@pytest.mark.parametrize("folder", FOLDERS, ids=lambda folder: folder.name)
def test_reference_agrees_with_the_hand_calculated_fixture(folder: Path) -> None:
    assert check_fixture(folder) == []


def test_fixture_differences_are_detected() -> None:
    """The comparison above would pass vacuously if it never compared: a wrong value fails."""
    wrong = {"cases": 99, "steps": 0, "never_a_step": ["Nothing"], "unknown_key": 1}
    folder = FIXTURES / "same-instant"
    g = group(read_events(folder / "events.csv"))
    assert len(differences(wrong, grouping_view(g), "x")) == 4


# --- the claims of the records, on random logs, with fixed seeds ------------------------


def random_log(rng: random.Random, cases: int) -> list[Event]:
    """Small logs with many shared instants, other lifecycles and repeated activities."""
    events: list[Event] = []
    for number in range(cases):
        at = rng.choice((0, 100))
        for _ in range(rng.randrange(1, 5)):
            at += rng.choice((0, 0, 1))
            events.append(
                {
                    "case_id": f"{number:02}",
                    "activity": rng.choice("ABC"),
                    "timestamp_us": at,
                    "lifecycle": rng.choice((None, None, "complete", "start")),
                    "position": len(events),
                }
            )
    return events


def rewritten(events: list[Event], rng: random.Random) -> list[Event]:
    """The same events in another written order: only same-instant order can change."""
    places = rng.sample(range(len(events)), len(events))
    return [{**e, "position": p} for e, p in zip(events, places, strict=True)]


def walk(a: Form, b: Form) -> bool:
    """The linear walk of ADR-0039, which has to agree with the definition over all orders."""
    if sum(map(len, a)) != sum(map(len, b)):
        return False
    left, right = [Counter(i) for i in a], [Counter(i) for i in b]
    while left and right:
        small, large = (left, right) if left[0].total() <= right[0].total() else (right, left)
        if small[0] - large[0]:
            return False
        large[0] = large[0] - small[0]
        small.pop(0)
        if not large[0]:
            large.pop(0)
    return not left and not right


def forms_of(g: Grouping) -> dict[str, Form]:
    variants = {v["number"]: v for v in g["variant_rows"]}
    return {
        r["case_id"]: tuple(tuple(i) for i in case_form(r, variants[r["variant_number"]]))
        for r in g["case_rows"]
        if r["variant_number"] is not None
    }


def check_item(
    g: Grouping, item: dict[str, Any], outcome: list[dict[str, str]], forms: dict[str, Form]
) -> None:
    """One row of a comparison, against the words of ADR-0041 and not against the reference's
    own code: the class, "unsure", and the variant that "could be"."""
    rows = {r["case_id"]: r for r in g["case_rows"]}
    cases = [c for c, r in rows.items() if r["variant_number"] == item["variant_number"]]
    selected = [[c for c in cases if outcome[s][c] == "selected"] for s in (0, 1)]
    assert (item["a_cases"], item["b_cases"]) == (len(selected[0]), len(selected[1]))
    if selected[0] and selected[1]:
        assert item["change"] == "common"
        assert item["could_be"] is None
        # Unsure, unless each side has a case in it that is not order-dependent, or both sides
        # have exactly the same cases in it.
        each_side_certain = all(any(not rows[c]["order_dependent"] for c in s) for s in selected)
        same_cases = selected[0] == selected[1]
        assert item["unsure"] == (not each_side_certain and not same_cases)
        return
    assert not item["unsure"]
    mine = 0 if selected[0] else 1
    across = [
        d
        for d, r in rows.items()
        if r["variant_number"] is not None and outcome[1 - mine][d] in ("selected", "borderline")
    ]
    unexplained = any(not any(walk(forms[c], forms[d]) for d in across) for c in selected[mine])
    if unexplained:
        assert item["change"] == ("only_in_a", "only_in_b")[mine]
        assert item["could_be"] is None
        return
    assert item["change"] == "undetermined"
    named = [d for d in across if rows[d]["variant_number"] == item["could_be"]]
    assert any(walk(forms[c], forms[d]) for c in selected[mine] for d in named)


def test_claims_on_random_logs_with_fixed_seeds() -> None:
    rng = random.Random(5)  # noqa: S311
    first = {"period": {"to": "1970-01-01T00:00:00.000050+00:00"}}
    second = {"period": {"from": "1970-01-01T00:00:00.000050+00:00"}}
    for _ in range(ROUNDS):
        log = random_log(rng, rng.randrange(2, 9))
        g, other = group(log), group(rewritten(log, rng))
        some = {"ends_with": rng.sample("ABC", rng.randrange(1, 3))}
        # Two periods that share no case, or a second side that overlaps the first or equals it.
        sides = (first, rng.choice((second, second, {}, first)))
        a, b = ({**side, **(some if rng.random() < 0.5 else {})} for side in sides)
        a, b = _only_known(g, a), _only_known(g, b)
        forms = forms_of(g)
        # The linear walk is the definition over all orders, for every pair.
        for x, y in combinations(forms, 2):
            assert compatible(forms[x], forms[y]) == walk(forms[x], forms[y])
            assert walk(forms[x], forms[y]) == walk(forms[y], forms[x])
        # The form read from stored rows is the form of the log.
        for row in g["case_rows"]:
            if row["variant_number"] is not None:
                assert [sorted(i) for i in row["form"]] == [list(i) for i in forms[row["case_id"]]]
        # Neither filters nor the cases that nothing explains depend on the written order.
        for f in (a, b):
            assert case_outcomes(g, f) == case_outcomes(other, f)
        kept = [compare(x, a, b, UNLIMITED) for x in (g, other)]
        assert kept[0]["totals_a"]["selected"] == kept[1]["totals_a"]["selected"]
        assert kept[0]["totals_b"]["selected"] == kept[1]["totals_b"]["selected"]
        assert not kept[0]["limit_reached"]
        for grouping, result in zip((g, other), kept, strict=True):
            outcome = [case_outcomes(grouping, f) for f in (a, b)]
            for item in result["items"]:
                check_item(grouping, item, outcome, forms_of(grouping))
            check_totals(grouping, result, outcome)
        check_order_bound(g, other, kept)
        check_mirror(g, a, b, kept[0])
        check_limit(g, a, b, kept[0], rng.randrange(12))
        check_clusters_and_differences(g)


def check_order_bound(g: Grouping, other: Grouping, kept: list[dict[str, Any]]) -> None:
    """What another export of the same events proves, and no more: in any row, a side's number of
    cases differs between two written orders by at most that side's order-dependent cases.
    ``other`` is the same log written in another order. The logs have the same activities, so a
    variant has the same steps, and the same number, in both.

    It does not bound the error against the true order: rewriting never changes a filter's
    outcome, and a borderline case can be selected under its true order. That is
    ``check_true_orders``."""
    for s, key in enumerate(("totals_a", "totals_b")):
        counts = [
            {i["variant_number"]: (i["a_cases"], i["b_cases"])[s] for i in result["items"]}
            for result in kept
        ]
        by_steps = [
            {tuple(v["steps"]): counts[k].get(v["number"], 0) for v in x["variant_rows"]}
            for k, x in enumerate((g, other))
        ]
        bound = kept[0][key]["order_dependent"]
        for steps in set(by_steps[0]) | set(by_steps[1]):
            assert abs(by_steps[0].get(steps, 0) - by_steps[1].get(steps, 0)) <= bound


def selects(given: dict[str, Any], started_us: int, sequence: tuple[str, ...]) -> bool:
    """Whether a filter selects a case whose true sequence of steps is ``sequence``."""
    period = given.get("period") or {}
    if "from" in period and started_us < to_microseconds(period["from"]):
        return False
    if "to" in period and started_us >= to_microseconds(period["to"]):
        return False
    first, last = given.get("starts_with"), given.get("ends_with")
    return (first is None or sequence[0] in first) and (last is None or sequence[-1] in last)


def check_true_orders(
    g: Grouping, sides: tuple[dict[str, Any], ...], result: dict[str, Any]
) -> list[int]:
    """The bound of a row against every true order, not only against another written one.

    Each case is tried in every order of the steps inside its instants. For a side and a
    sequence, "could" counts the cases that are a selected case of that row under some order,
    "must" those that are under every order. Neither may differ from the written count by more
    than the side's order-dependent cases plus its borderline cases. Returns the largest
    difference of each side.
    """
    names = {row["number"]: row["activity"] for row in g["activity_rows"]}
    steps = {v["number"]: tuple(names[n] for n in v["steps"]) for v in g["variant_rows"]}
    forms, started = forms_of(g), {r["case_id"]: r["started_us"] for r in g["case_rows"]}
    worst = []
    for s, given in enumerate(sides):
        written = {
            steps[i["variant_number"]]: (i["a_cases"], i["b_cases"])[s] for i in result["items"]
        }
        could: Counter[tuple[str, ...]] = Counter()
        must: Counter[tuple[str, ...]] = Counter()
        for case, form in forms.items():
            choices = [set(permutations(instant)) for instant in form]
            assert prod(len(c) for c in choices) <= 1000, "the cap on the size of a random log"
            true = {
                tuple(names[n] for part in choice for n in part) for choice in product(*choices)
            }
            chosen = {t for t in true if selects(given, started[case], t)}
            could.update(chosen)
            if len(true) == 1:
                must.update(chosen)
        totals = result[("totals_a", "totals_b")[s]]
        bound = totals["order_dependent"] + totals["borderline"]
        errors = [0]
        for sequence in set(could) | set(written):
            count = written.get(sequence, 0)
            errors += [could[sequence] - count, count - must[sequence]]
        assert max(errors) <= bound, (given, max(errors), totals)
        worst.append(max(errors))
    return worst


def test_the_order_bound_holds_against_every_true_order() -> None:
    rng = random.Random(23)  # noqa: S311
    middle = "1970-01-01T00:00:00.000050+00:00"
    needs_borderline = 0
    for _ in range(ROUNDS):
        log = random_log(rng, rng.randrange(2, 9))
        g = group(log)
        # A filter may only name activities with a step.
        known = [r["activity"] for r in g["activity_rows"] if r["steps"] > 0]
        sides = []
        for period in ({"to": middle}, rng.choice(({"from": middle}, {"to": middle}))):
            given: dict[str, Any] = {"period": period}
            for key in ("starts_with", "ends_with"):
                if known and rng.random() < 0.5:
                    count = rng.randrange(1, min(len(known), 2) + 1)
                    given[key] = rng.sample(known, count)
            sides.append(given)
        result = compare(g, sides[0], sides[1], UNLIMITED)
        worst = check_true_orders(g, tuple(sides), result)
        totals = (result["totals_a"], result["totals_b"])
        needs_borderline += any(
            error > t["order_dependent"] for error, t in zip(worst, totals, strict=True)
        )
    assert needs_borderline, "no random log needed the borderline cases: the check is too weak"


def test_a_borderline_case_can_move_a_row_although_nothing_is_order_dependent() -> None:
    # Both sides keep the cases of 2 March that end with D.
    #   b1  A, B, C, D     selected: the last instant holds D only
    #   b2  A, N, D        selected
    #   b3  A, B, D        selected
    #   b4  A, {B, C}, {N, D}   borderline: the last instant holds N and D, only one is named
    # So 3 selected, 1 borderline, and no selected case is order-dependent. b4 is written
    # A B C N D and is in no row. Had it run A B C N D with D last, or A C B N D, that row
    # would hold 1 case instead of 0: an error of 1, more than 0 and at most 0 + 1.
    day = "2026-03-02T"
    base = to_microseconds(day + "09:00:00Z")
    written = {
        "b1": [("A", 0), ("B", 1), ("C", 2), ("D", 3)],
        "b2": [("A", 0), ("N", 1), ("D", 2)],
        "b3": [("A", 0), ("B", 1), ("D", 2)],
        "b4": [("A", 0), ("B", 1), ("C", 1), ("N", 2), ("D", 2)],
    }
    g = group([event(case, name, base + at) for case, run in written.items() for name, at in run])
    given = {
        "period": {"from": day + "00:00:00Z", "to": "2026-03-03T00:00:00Z"},
        "ends_with": ["D"],
    }
    result = compare(g, given, given, UNLIMITED)

    totals = result["totals_b"]
    assert (totals["selected"], totals["borderline"], totals["order_dependent"]) == (3, 1, 0)
    worst = check_true_orders(g, (given, given), result)
    assert worst == [1, 1]
    # A bound of the order-dependent cases alone is false here.
    assert worst[1] > totals["order_dependent"]


def check_mirror(g: Grouping, a: dict[str, Any], b: dict[str, Any], free: dict[str, Any]) -> None:
    """Swapping the sides mirrors the outcome; a filter against itself has no difference."""
    swap = {"only_in_a": "only_in_b", "only_in_b": "only_in_a"}
    mirror = compare(g, b, a, UNLIMITED)
    assert {
        (i["variant_number"], swap.get(i["change"], i["change"]), i["b_cases"], i["a_cases"])
        for i in mirror["items"]
    } == {(i["variant_number"], i["change"], i["a_cases"], i["b_cases"]) for i in free["items"]}
    assert all(i["change"] == "common" for i in compare(g, a, a, UNLIMITED)["items"])


def check_limit(
    g: Grouping, a: dict[str, Any], b: dict[str, Any], free: dict[str, Any], limit: int
) -> None:
    """A limit only ever turns an answer into "not checked", and is never exceeded."""
    limited = compare(g, a, b, limit)
    unlimited = {i["variant_number"]: i["change"] for i in free["items"]}
    assert limited["compared_steps"] <= limit
    for item in limited["items"]:
        assert item["change"] in (unlimited[item["variant_number"]], "not_checked")
    not_checked = any(i["change"] == "not_checked" for i in limited["items"])
    assert limited["limit_reached"] == not_checked


def _only_known(g: Grouping, given: dict[str, Any]) -> dict[str, Any]:
    """A filter may only name activities with a step (ADR-0041): drop the others."""
    known = [r["activity"] for r in g["activity_rows"] if r["steps"] > 0]
    names = [n for n in given.get("ends_with", []) if n in known]
    rest = {k: v for k, v in given.items() if k != "ends_with"}
    return {**rest, "ends_with": names} if names else rest


def check_totals(g: Grouping, result: dict[str, Any], outcome: list[dict[str, str]]) -> None:
    """Every case is accounted for, and the rows add up to the sides (and follow the order)."""
    for totals, side in zip((result["totals_a"], result["totals_b"]), outcome, strict=True):
        parts = (totals["selected"], totals["borderline"], totals["without_steps"], totals["out"])
        assert sum(parts) == g["cases"] == len(side)
        for name, key in (("selected", 0), ("borderline", 1), ("without_steps", 2), ("out", 3)):
            assert sum(o == name for o in side.values()) == parts[key]
    assert [sum(i[k] for i in result["items"]) for k in ("a_cases", "b_cases")] == [
        result["totals_a"]["selected"],
        result["totals_b"]["selected"],
    ]
    selected_a, selected_b = ({c for c, o in side.items() if o == "selected"} for side in outcome)
    assert result["both"] == len(selected_a & selected_b)
    assert result["neither"] == g["cases"] - len(selected_a | selected_b)
    total_a, total_b = result["totals_a"]["selected"], result["totals_b"]["selected"]
    if total_a and total_b:
        gaps = [abs(i["a_cases"] * total_b - i["b_cases"] * total_a) for i in result["items"]]
        assert gaps == sorted(gaps, reverse=True)
        for x, y in pairwise(result["items"]):
            if abs(x["a_cases"] * total_b - x["b_cases"] * total_a) == abs(
                y["a_cases"] * total_b - y["b_cases"] * total_a
            ):
                assert x["position"] < y["position"]
    else:
        positions = [i["position"] for i in result["items"]]
        assert positions == sorted(positions)
    assert [i["place"] for i in result["items"]] == list(range(1, len(result["items"]) + 1))
    assert sum(c["variants"] for c in result["classes"]) == len(result["items"])
    unsure = [i for i in result["items"] if i["unsure"]]
    assert result["common_unsure"] == {
        "variants": len(unsure),
        "a_cases": sum(i["a_cases"] for i in unsure),
        "b_cases": sum(i["b_cases"] for i in unsure),
    }


def check_clusters_and_differences(g: Grouping) -> None:
    """Clusters keep their guarantee, and only that one; a difference is a shortest list."""
    result = cluster(g["variant_rows"], 100, 100)
    by_number = {v["number"]: v for v in g["variant_rows"]}
    for threshold, members in result["members"].items():
        represented = {m["variant_number"]: m for m in members}
        for m in members:
            steps = by_number[m["variant_number"]]["steps"]
            assert distance(steps, by_number[m["representative"]]["steps"]) == m["distance"]
            assert m["distance"] <= threshold
            assert represented[m["representative"]]["distance"] == 0
            # A representative is ranked before all its members.
            ahead = by_number[m["representative"]]["position"]
            assert ahead <= by_number[m["variant_number"]]["position"]
    scope = result["scope"]
    assert sum(s["variants"] for s in scope.values()) == g["variants"]
    assert sum(s["cases"] for s in scope.values()) == g["cases_with_steps"]
    for x, y in pairwise(by_number.values()):
        changes = difference(x["steps"], y["steps"])
        shortest = distance(x["steps"], y["steps"])
        assert sum(c["op"] != "keep" for c in changes["changes"]) == shortest
        assert changes["distance"] == shortest
        assert replay(x["steps"], changes["changes"]) == y["steps"]


def replay(steps: list[int], changes: list[dict[str, Any]]) -> list[int]:
    """Apply a difference to the first sequence: it has to give the second."""
    result: list[int] = []
    position = 0
    for c in changes:
        if c["op"] in ("keep", "replace", "remove"):
            assert steps[position] == c["from_activity"]
            assert c["from_step"] == position + 1
            position += 1
        if c["op"] != "remove":
            result.append(c["to_activity"])
    assert position == len(steps)
    return result


def test_a_chain_of_nearly_alike_variants_has_members_two_operations_apart() -> None:
    """The guarantee is to the representative only: variants 2 and 3 each differ by one operation
    from variant 1 and share its cluster, but are two operations apart from each other."""
    rows: list[dict[str, Any]] = [
        {"number": 1, "position": 1, "cases": 9, "steps": [1, 1, 1]},
        {"number": 2, "position": 2, "cases": 5, "steps": [1, 1, 2]},
        {"number": 3, "position": 3, "cases": 4, "steps": [1, 2, 1]},
    ]
    members = cluster(rows, 1000, 200)["members"][1]
    assert [m["representative"] for m in members] == [1, 1, 1]
    assert distance(rows[1]["steps"], rows[2]["steps"]) == 2


# --- the reference's own behaviour ------------------------------------------------------


def event(case: str, activity: str, at: int, lifecycle: str | None = None) -> Event:
    return {
        "case_id": case,
        "activity": activity,
        "timestamp_us": at,
        "lifecycle": lifecycle,
    }


def test_the_reference_refuses_inputs_with_too_many_orders() -> None:
    seven = [event("X", name, 0) for name in "ABCDEFG"]  # 5,040 orders
    with pytest.raises(TooManyOrdersError):
        group(seven)
    six = [event("X", name, 0) for name in "ABCDEF"]  # 720 orders
    assert group(six)["order_dependent_cases"] == 1
    # Repeated steps of one activity are one order, however many there are.
    assert group([event("X", "A", 0) for _ in range(40)])["order_dependent_cases"] == 0


def test_the_reference_does_not_change_its_input_or_depend_on_the_list_order() -> None:
    rng = random.Random(11)  # noqa: S311
    log = random_log(rng, 8)
    copy = [dict(e) for e in log]
    expected = group(log)
    assert log == copy
    shuffled = list(log)
    rng.shuffle(shuffled)
    assert group(shuffled) == expected
    assert group(log) == expected


@pytest.mark.parametrize(
    "given",
    [
        {"period": {"from": "2026-03-02T00:00:00"}},
        {"period": {"from": "2026-03-02T00:00:00.0000001Z"}},
        {"period": {"from": "2026-03-03T00:00:00Z", "to": "2026-03-02T00:00:00Z"}},
        {"period": {"from": "2026-03-02T00:00:00Z", "to": "2026-03-02T01:00:00+01:00"}},
        {"period": {"to": "2026-03-02"}},
        {"starts_with": []},
        {"ends_with": []},
        {"colour": ["A"]},
        {"period": {"until": "2026-03-02T00:00:00Z"}},
    ],
)
def test_filters_that_the_record_refuses_are_refused(given: dict[str, Any]) -> None:
    with pytest.raises(InvalidCaseFilterError):
        normalise_filter(given)


def test_filters_are_normalised_as_the_record_says() -> None:
    kept = normalise_filter(
        {
            "period": {"from": "2026-03-02T00:00:00.123456+01:00"},
            "ends_with": ["b", "a", "b", "é"],
        }
    )
    assert kept == {
        "version": 1,
        "period": {"from_us": 1772406000123456, "to_us": None},
        "starts_with": None,
        "ends_with": ["a", "b", "é"],
    }
    assert normalise_filter({"period": {}})["period"] is None
    assert to_microseconds("1970-01-01T00:00:00Z") == 0
    assert to_microseconds("1970-01-01T01:00:00+01:00") == 0
    assert canonical({"b": 1, "a": "é"}) == '{"a":"é","b":1}'


def test_a_filter_naming_an_activity_without_a_step_is_refused_with_a_number_only() -> None:
    g = group([event("X", "Secret", 0), event("X", "Quiet", 1, "start")])
    with pytest.raises(UnknownActivitiesError) as error:
        compare(g, {"ends_with": ["Quiet", "Missing"]}, {}, 100)
    assert error.value.count == 2
    assert "Secret" not in str(error.value)
    assert "Quiet" not in str(error.value)


def test_a_difference_longer_than_the_budget_is_refused() -> None:
    with pytest.raises(DifferenceTooLongError):
        difference(list(range(201)), [1])
    assert difference(list(range(200)), [1], 200)["distance"] == 199


def test_distance_is_a_metric_and_a_swap_costs_two() -> None:
    rng = random.Random(3)  # noqa: S311
    sequences = [tuple(rng.choices("ABC", k=rng.randrange(0, 6))) for _ in range(25)]
    for x, y in product(sequences, repeat=2):
        assert distance(x, y) == distance(y, x)
        assert (distance(x, y) == 0) == (x == y)
    for x, y, z in combinations(sequences, 3):
        assert distance(x, z) <= distance(x, y) + distance(y, z)
    assert distance("AB", "BA") == 2
    assert distance("ABCD", "ACBD") == 2
