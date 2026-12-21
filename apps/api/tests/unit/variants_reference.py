"""A slow, literal reading of ADR-0039, ADR-0041 and ADR-0042 (Phase 05, T3).

This is the independent reference for the variant engines: groupings, comparisons and clusters.
It is meant to be *obviously correct*, not fast. It follows the definitions word by word:

- it tries **every order** inside the instants of a case (ADR-0039), and two cases are
  order-compatible when their sets of orders share a sequence. The linear walk of the record is
  not used here: it is a claim that the tests check against this definition;
- it fills the **textbook table** of edit distances (ADR-0042), and compares every variant with
  every representative that exists so far;
- it checks every candidate form of a comparison by trying all orders (ADR-0041).

Standard library only. It imports nothing from ``pulse`` and no dataframe library. Its inputs and
outputs are plain lists and dictionaries, named as in ``data-and-api.md``:

- An **event** is ``{"case_id", "activity", "timestamp_us", "lifecycle", "position"}``: whole
  microseconds since the Unix epoch, ``lifecycle`` ``None`` when the source has none, and
  ``position`` the place in the source (the tie-break of ADR-0014). Without ``position`` the place
  in the list is used.
- :func:`group` returns the counts of ``VariantGrouping`` under their own names (``events``,
  ``steps``, ``other_events``, ``cases``, ``variants`` and ``activities`` as numbers) and the
  rows of the tables as lists: ``activity_rows``, ``variant_rows`` and ``case_rows``. A step is
  an activity *number* there, as in the tables.
- :func:`compare` returns ``VariantComparison`` members (``totals_a``, ``totals_b``, ``both``,
  ``neither``, ``classes``, ``common_unsure``, ``reads_as_change``, ``max_steps``,
  ``compared_steps``, ``limit_reached``) and ``items`` as ``VariantComparisonItem`` rows, with
  ``variant_number`` and ``could_be`` as variant numbers.
- :func:`cluster` returns ``min_cases``, ``unavailable``, ``scope``, the numbers of the variants
  that were left out (``excluded``) and the members of each threshold (``members``).
- :func:`difference` returns ``VariantDifference`` ``changes``, with step numbers counted from 1.

Inputs whose number of orders is too large are refused (:class:`TooManyOrdersError`) instead of being
run for minutes. Errors never carry a name, a case ID or any other value of a log.
"""

import csv
import json
import re
from collections.abc import Hashable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from itertools import product
from math import factorial
from pathlib import Path
from typing import Any

Event = dict[str, Any]
Grouping = dict[str, Any]
Form = tuple[tuple[int, ...], ...]

#: Most orders that one case may allow before the reference refuses it.
MAX_ORDERS = 5_000
#: Most order-dependent cases of one variant that are placed in every possible way.
MAX_MOVABLE = 16
#: The budget of ADR-0042 for the length of a difference (``PULSE_VARIANTS_CLUSTER_MAX_STEPS``).
MAX_DIFFERENCE_STEPS = 200

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_RFC3339 = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt ]([0-9]{2}):([0-9]{2}):([0-9]{2})"
    r"(?:\.([0-9]+))?(?:([Zz])|([+-])([0-9]{2}):([0-9]{2}))",
    re.ASCII,
)
_CHANGES = ("common", "only_in_a", "only_in_b", "undetermined", "not_checked")


class RefusedInputError(ValueError):
    """The reference refuses this input. Messages hold numbers, never values of a log."""


class TooManyOrdersError(RefusedInputError):
    """One case allows more orders than :data:`MAX_ORDERS`."""


class TooManyPlacementsError(RefusedInputError):
    """One variant has more movable cases than :data:`MAX_MOVABLE`."""


class InvalidCaseFilterError(RefusedInputError):
    """A filter that ADR-0041 refuses."""


class UnknownActivitiesError(RefusedInputError):
    """A filter names activities without a step. The count is the only detail."""

    def __init__(self, count: int) -> None:
        super().__init__(f"{count} unknown activities")
        self.count = count


class DifferenceTooLongError(RefusedInputError):
    """A variant has more steps than the clustering budget."""


# --- time and input ---------------------------------------------------------------------------


def to_microseconds(text: str) -> int:
    """An RFC 3339 time with an offset, in whole microseconds since the Unix epoch, UTC.

    Refused: a time without an offset, and more than six fractional digits (rounding them would
    move a boundary).
    """
    match = _RFC3339.fullmatch(text)
    if match is None:
        raise InvalidCaseFilterError("not an RFC 3339 time with an offset")
    year, month, day, hour, minute, second, fraction, zulu, sign, off_h, off_m = match.groups()
    if fraction is not None and len(fraction) > 6:
        raise InvalidCaseFilterError("more than six fractional digits")
    offset = timedelta(0)
    if not zulu:
        offset = timedelta(hours=int(off_h), minutes=int(off_m))
        offset = -offset if sign == "-" else offset
    try:
        moment = datetime(
            int(year),
            int(month),
            int(day),
            int(hour),
            int(minute),
            int(second),
            int((fraction or "").ljust(6, "0")),
            tzinfo=timezone(offset),
        )
    except ValueError as error:
        raise InvalidCaseFilterError("not a calendar time") from error
    return (moment - _EPOCH) // timedelta(microseconds=1)


def read_events(path: Path) -> list[Event]:
    """The events of a fixture's ``events.csv`` (``case_id,activity,timestamp,lifecycle``)."""
    with path.open(encoding="utf-8", newline="") as file:
        return [
            {
                "case_id": row["case_id"],
                "activity": row["activity"],
                "timestamp_us": to_microseconds(row["timestamp"]),
                "lifecycle": row["lifecycle"] or None,
                "position": place,
            }
            for place, row in enumerate(csv.DictReader(file))
        ]


def _bytes(text: str) -> bytes:
    return text.encode("utf-8")


# --- ADR-0039: steps, instants, forms, orders --------------------------------------------------


def is_step(lifecycle: str | None) -> bool:
    """A step is an event whose lifecycle is ``complete`` or that has none."""
    return lifecycle is None or lifecycle == "complete"


def freeze(form: Sequence[Sequence[int]]) -> Form:
    """A form as a hashable value: a tuple of instants, each a tuple of activity numbers."""
    return tuple(tuple(instant) for instant in form)


def _count_orders(instants: Sequence[Sequence[int]]) -> int:
    """How many different sequences the instants allow (a product of multinomials)."""
    total = 1
    for instant in instants:
        ways = factorial(len(instant))
        for step in set(instant):
            ways //= factorial(list(instant).count(step))
        total *= ways
    return total


def _arrangements(instant: tuple[int, ...]) -> list[tuple[int, ...]]:
    """Every different order of the steps of one instant, as a multiset: steps of one activity
    cannot be told apart, so they are not arranged among themselves."""
    if not instant:
        return [()]
    found = []
    for first in sorted(set(instant)):
        rest = list(instant)
        rest.remove(first)
        found += [(first, *tail) for tail in _arrangements(tuple(rest))]
    return found


_ORDERS: dict[Form, frozenset[tuple[int, ...]]] = {}


def orders(form: Sequence[Sequence[int]]) -> frozenset[tuple[int, ...]]:
    """Every sequence that some order inside the instants of ``form`` gives (the definition)."""
    key = freeze(form)
    if key not in _ORDERS:
        if _count_orders(key) > MAX_ORDERS:
            raise TooManyOrdersError(f"more than {MAX_ORDERS} orders in one case")
        inside = [_arrangements(instant) for instant in key]
        _ORDERS[key] = frozenset(
            tuple(step for part in choice for step in part) for choice in product(*inside)
        )
    return _ORDERS[key]


def compatible(form_a: Sequence[Sequence[int]], form_b: Sequence[Sequence[int]]) -> bool:
    """Two forms are order-compatible when some order inside their instants gives both the
    same sequence. The definition is over all orders."""
    return not orders(form_a).isdisjoint(orders(form_b))


def case_form(row: dict[str, Any], variant: dict[str, Any]) -> list[list[int]]:
    """The form of a case, read from stored rows only: the variant's steps are cut by the case's
    ``instants``; without ``instants`` there is one step per instant. Each instant is sorted."""
    steps = variant["steps"]
    if row["instants"] is None:
        return [[step] for step in steps]
    form: list[list[int]] = []
    start = 0
    for size in row["instants"]:
        form.append(sorted(steps[start : start + size]))
        start += size
    return form


def _read_case(case_id: str, events: list[Event], number: dict[str, int]) -> dict[str, Any]:
    ordered = sorted(events, key=lambda e: (e["timestamp_us"], e["position"]))
    steps = [e for e in ordered if is_step(e["lifecycle"])]
    sequence = tuple(number[e["activity"]] for e in steps)
    instants: list[list[int]] = []
    last: int | None = None
    for e in steps:
        if e["timestamp_us"] != last:
            instants.append([])
            last = e["timestamp_us"]
        instants[-1].append(number[e["activity"]])
    order_dependent = len(orders(instants)) > 1
    return {
        "case_id": case_id,
        "sequence": sequence,
        "started_us": min(e["timestamp_us"] for e in ordered),
        "ended_us": max(e["timestamp_us"] for e in ordered),
        "other_events": len(ordered) - len(steps),
        "order_dependent": order_dependent,
        "instants": [len(i) for i in instants] if order_dependent else None,
        # What the log recorded, without the convention (ADR-0039).
        "form": [sorted(i) for i in instants] if order_dependent else [[n] for n in sequence],
    }


def group(events: Sequence[Event]) -> Grouping:
    """ADR-0039: steps, sequences, variants, ranking, order-dependent cases and counts."""
    rows = [{**event, "position": event.get("position", n)} for n, event in enumerate(events)]
    names = sorted({row["activity"] for row in rows}, key=_bytes)
    number = {name: n for n, name in enumerate(names, 1)}
    by_case: dict[str, list[Event]] = {}
    for row in rows:
        by_case.setdefault(row["case_id"], []).append(row)
    found = [_read_case(c, by_case[c], number) for c in sorted(by_case, key=_bytes)]

    members: dict[tuple[int, ...], list[dict[str, Any]]] = {}
    for case in found:
        if case["sequence"]:
            members.setdefault(case["sequence"], []).append(case)

    def by_name(sequence: tuple[int, ...]) -> list[bytes]:
        return [_bytes(names[n - 1]) for n in sequence]

    in_number_order = sorted(members, key=by_name)
    in_rank_order = sorted(members, key=lambda s: (-len(members[s]), by_name(s)))
    variant_number = {s: n for n, s in enumerate(in_number_order, 1)}
    position = {s: n for n, s in enumerate(in_rank_order, 1)}
    counts = {s: len(m) for s, m in members.items()}
    all_steps = [r for r in rows if is_step(r["lifecycle"])]
    others = [r for r in rows if not is_step(r["lifecycle"])]
    lifecycles = sorted({r["lifecycle"] for r in others}, key=_bytes)
    activity_rows = [
        {
            "number": number[name],
            "activity": name,
            "steps": sum(r["activity"] == name for r in all_steps),
            "other_events": sum(r["activity"] == name for r in others),
        }
        for name in names
    ]
    return {
        "events": len(rows),
        "steps": len(all_steps),
        "other_events": [
            {"lifecycle": value, "events": sum(r["lifecycle"] == value for r in others)}
            for value in lifecycles
        ],
        "cases": len(found),
        "cases_with_steps": sum(bool(c["sequence"]) for c in found),
        "cases_with_other_events": sum(c["other_events"] > 0 for c in found),
        "order_dependent_cases": sum(c["order_dependent"] for c in found),
        "variants": len(members),
        "activities": len(names),
        "activities_never_completed": [r["activity"] for r in activity_rows if r["steps"] == 0],
        "activity_rows": activity_rows,
        "variant_rows": [
            {
                "number": variant_number[s],
                "position": position[s],
                "rank": 1 + sum(c > counts[s] for c in counts.values()),
                "tied": sum(c == counts[s] for c in counts.values()) > 1,
                "cases": counts[s],
                "order_dependent_cases": sum(c["order_dependent"] for c in members[s]),
                "step_count": len(s),
                "first_activity": s[0],
                "last_activity": s[-1],
                "steps": list(s),
            }
            for s in in_number_order
        ],
        "case_rows": [
            {
                "case_id": c["case_id"],
                "variant_number": variant_number[c["sequence"]] if c["sequence"] else None,
                "started_us": c["started_us"],
                "ended_us": c["ended_us"],
                "other_events": c["other_events"],
                "order_dependent": c["order_dependent"],
                "instants": c["instants"],
                "form": c["form"],
            }
            for c in found
        ],
    }


# --- ADR-0041: filters, outcomes, comparisons -----------------------------------------------------


def _names(given: dict[str, Any], key: str) -> list[str] | None:
    value = given.get(key)
    if value is None:
        return None
    if not isinstance(value, list) or not value or not all(isinstance(n, str) for n in value):
        raise InvalidCaseFilterError(f"{key} has to be a list of one name or more")
    return sorted(set(value), key=_bytes)


def normalise_filter(given: dict[str, Any]) -> dict[str, Any]:
    """The canonical object of ADR-0041, with times in whole microseconds."""
    if set(given) - {"period", "starts_with", "ends_with"}:
        raise InvalidCaseFilterError("unknown member")
    period = given.get("period")
    ends: dict[str, int | None] = {"from_us": None, "to_us": None}
    if period is not None:
        if set(period) - {"from", "to"}:
            raise InvalidCaseFilterError("unknown member")
        for key, name in (("from_us", "from"), ("to_us", "to")):
            if period.get(name) is not None:
                ends[key] = to_microseconds(period[name])
        begin, end = ends["from_us"], ends["to_us"]
        if begin is not None and end is not None and begin >= end:
            raise InvalidCaseFilterError("from has to be before to")
    return {
        "version": 1,
        "period": None if set(ends.values()) == {None} else ends,
        "starts_with": _names(given, "starts_with"),
        "ends_with": _names(given, "ends_with"),
    }


def canonical(value: Any) -> str:
    """Canonical JSON (ADR-0019): sorted keys, no whitespace, UTF-8."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _check_known(grouping: Grouping, allowed: dict[str, Any]) -> None:
    with_steps = {r["activity"] for r in grouping["activity_rows"] if r["steps"] > 0}
    named = {name for key in ("starts_with", "ends_with") for name in allowed[key] or []}
    if named - with_steps:
        raise UnknownActivitiesError(len(named - with_steps))


def _outcome(
    row: dict[str, Any],
    form: list[list[int]],
    allowed: dict[str, Any],
    numbers: dict[str, int],
) -> str:
    """ADR-0041, in its order: out of the period, no step, a step condition out, borderline."""
    period = allowed["period"] or {"from_us": None, "to_us": None}
    if period["from_us"] is not None and row["started_us"] < period["from_us"]:
        return "out"
    if period["to_us"] is not None and row["started_us"] >= period["to_us"]:
        return "out"
    if row["variant_number"] is None:
        return "without_steps"
    answers: list[str] = []
    for key, instant in (("starts_with", form[0]), ("ends_with", form[-1])):
        if allowed[key] is not None:
            named = [step in {numbers[n] for n in allowed[key]} for step in instant]
            answers.append("selected" if all(named) else "borderline" if any(named) else "out")
    if "out" in answers:
        return "out"
    return "borderline" if "borderline" in answers else "selected"


@dataclass
class _Side:
    """One side of a comparison: the filter, the form of each case, and each case's outcome."""

    allowed: dict[str, Any]
    forms: dict[str, list[list[int]]]
    outcomes: dict[str, str]

    def cases(self, *outcomes: str) -> set[str]:
        return {c for c, o in self.outcomes.items() if o in outcomes}


def _side(grouping: Grouping, given: dict[str, Any]) -> _Side:
    allowed = normalise_filter(given)
    _check_known(grouping, allowed)
    numbers = {r["activity"]: r["number"] for r in grouping["activity_rows"]}
    variants = {v["number"]: v for v in grouping["variant_rows"]}
    forms: dict[str, list[list[int]]] = {}
    outcomes: dict[str, str] = {}
    for row in grouping["case_rows"]:
        form: list[list[int]] = []
        if row["variant_number"] is not None:
            form = case_form(row, variants[row["variant_number"]])
            forms[row["case_id"]] = form
        outcomes[row["case_id"]] = _outcome(row, form, allowed, numbers)
    return _Side(allowed, forms, outcomes)


def case_outcomes(grouping: Grouping, given: dict[str, Any]) -> dict[str, str]:
    """The outcome of every case under a filter: selected, borderline, without_steps or out."""
    return _side(grouping, given).outcomes


def reads_as_change(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """ "New" and "disappeared" are allowed only when both filters have a period, A's ends no later
    than B's begins, and their step conditions are equal (or absent in both)."""
    if a["starts_with"] != b["starts_with"] or a["ends_with"] != b["ends_with"]:
        return False
    end = (a["period"] or {}).get("to_us")
    begin = (b["period"] or {}).get("from_us")
    return end is not None and begin is not None and end <= begin


def _unsure(selected: list[tuple[bool, bool, bool]]) -> bool:
    """A common variant is unsure when placing some of its order-dependent cases elsewhere would
    leave it on one side only. ``selected`` has, for each case of the variant that is selected on
    some side, (selected in A, selected in B, order-dependent). Every placement is tried."""
    fixed = [c for c in selected if not c[2]]
    movable = [c for c in selected if c[2]]
    if len(movable) > MAX_MOVABLE:
        raise TooManyPlacementsError(
            f"more than {MAX_MOVABLE} order-dependent cases in one variant"
        )
    for stays in product((True, False), repeat=len(movable)):
        here = [*fixed, *(c for c, kept in zip(movable, stays, strict=True) if kept)]
        if any(c[0] for c in here) != any(c[1] for c in here):
            return True
    return False


def _steps(form: Sequence[Sequence[int]]) -> list[int]:
    return sorted(step for instant in form for step in instant)


@dataclass
class _Budget:
    """The limit on compared steps, and how much of it has been used."""

    limit: int
    spent: int = 0
    reached: bool = False

    def pay(self, cost: int) -> bool:
        """One check costs ``cost``. When it would exceed the limit, it is not made, and no
        later check is made either."""
        if self.reached or self.spent + cost > self.limit:
            self.reached = True
            return False
        self.spent += cost
        return True


def _decide(
    mine: list[str],
    across: dict[Form, list[str]],
    forms: dict[str, list[list[int]]],
    numbers: dict[str, int],
    budget: _Budget,
) -> tuple[str, int | None]:
    """The class of a variant that has selected cases on one side only, and, when it is
    undetermined, the variant that it could be. ``mine`` are its cases on that side, ``across``
    the cases of the other side that are selected or borderline, by form."""
    could_be = None
    for form in sorted({freeze(forms[c]) for c in mine}):
        candidates = sorted(f for f in across if _steps(f) == _steps(form))
        if not candidates:
            return "one_sided", None
        match = None
        for candidate in candidates:
            if not budget.pay(len(_steps(form))):
                return "not_checked", None
            if compatible(form, candidate):
                match = candidate
                break
        if match is None:
            return "one_sided", None
        if could_be is None:
            could_be = min(numbers[c] for c in across[match])
    return "undetermined", could_be


def compare(
    grouping: Grouping, filter_a: dict[str, Any], filter_b: dict[str, Any], max_steps: int
) -> dict[str, Any]:
    """ADR-0041: the classes of the variants of two filters, with every check made by trying all
    the orders of both forms."""
    sides = [_side(grouping, filter_a), _side(grouping, filter_b)]
    selected = [side.cases("selected") for side in sides]
    pool = [side.cases("selected", "borderline") for side in sides]
    rows = {r["case_id"]: r for r in grouping["case_rows"]}
    numbers = {c: r["variant_number"] for c, r in rows.items()}
    in_variant: dict[int, list[str]] = {}
    for case_id, row in rows.items():
        if row["variant_number"] is not None:
            in_variant.setdefault(row["variant_number"], []).append(case_id)
    budget = _Budget(max_steps)

    items: list[dict[str, Any]] = []
    for variant in sorted(grouping["variant_rows"], key=lambda v: v["position"]):
        everyone = in_variant[variant["number"]]
        mine = [sorted(c for c in everyone if c in side) for side in selected]
        if not mine[0] and not mine[1]:
            continue
        change = "common"
        could_be: int | None = None
        unsure = False
        if not mine[0] or not mine[1]:
            one_sided = "only_in_a" if mine[0] else "only_in_b"
            near, far = (mine[0], 1) if mine[0] else (mine[1], 0)
            across: dict[Form, list[str]] = {}
            for c in sorted(pool[far]):
                across.setdefault(freeze(sides[0].forms[c]), []).append(c)
            change, could_be = _decide(near, across, sides[0].forms, numbers, budget)
            change = one_sided if change == "one_sided" else change
        else:
            unsure = _unsure(
                [
                    (c in selected[0], c in selected[1], rows[c]["order_dependent"])
                    for c in everyone
                    if c in selected[0] or c in selected[1]
                ]
            )
        items.append(
            {
                "variant_number": variant["number"],
                "position": variant["position"],
                "change": change,
                "a_cases": len(mine[0]),
                "b_cases": len(mine[1]),
                "a_order_dependent": sum(rows[c]["order_dependent"] for c in mine[0]),
                "b_order_dependent": sum(rows[c]["order_dependent"] for c in mine[1]),
                "unsure": unsure,
                "could_be": could_be,
            }
        )

    total_a, total_b = len(selected[0]), len(selected[1])

    def gap(item: dict[str, Any]) -> tuple[int, int]:
        return -abs(item["a_cases"] * total_b - item["b_cases"] * total_a), item["position"]

    if total_a and total_b:
        items.sort(key=gap)
    for place, item in enumerate(items, 1):
        item["place"] = place
    unsure_items = [i for i in items if i["unsure"]]
    return {
        "totals_a": _totals(sides[0], rows),
        "totals_b": _totals(sides[1], rows),
        "both": len(selected[0] & selected[1]),
        "neither": len(set(rows) - selected[0] - selected[1]),
        "classes": [
            {
                "change": name,
                "variants": sum(i["change"] == name for i in items),
                "a_cases": sum(i["a_cases"] for i in items if i["change"] == name),
                "b_cases": sum(i["b_cases"] for i in items if i["change"] == name),
            }
            for name in _CHANGES
        ],
        "common_unsure": {
            "variants": len(unsure_items),
            "a_cases": sum(i["a_cases"] for i in unsure_items),
            "b_cases": sum(i["b_cases"] for i in unsure_items),
        },
        "reads_as_change": reads_as_change(sides[0].allowed, sides[1].allowed),
        "max_steps": max_steps,
        "compared_steps": budget.spent,
        "limit_reached": budget.reached,
        "items": items,
    }


def _totals(side: _Side, rows: dict[str, dict[str, Any]]) -> dict[str, int]:
    return {
        "selected": len(side.cases("selected")),
        "borderline": len(side.cases("borderline")),
        "without_steps": len(side.cases("without_steps")),
        "out": len(side.cases("out")),
        "order_dependent": sum(rows[c]["order_dependent"] for c in side.cases("selected")),
    }


# --- ADR-0042: distance, difference, clusters -------------------------------------------


def _table(a: Sequence[Hashable], b: Sequence[Hashable]) -> list[list[int]]:
    """The textbook table: ``D[i][j]`` is the distance between ``a[i:]`` and ``b[j:]``. An
    operation adds, removes or replaces one step, and a swap of two steps costs two."""
    d = [[0] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a), -1, -1):
        for j in range(len(b), -1, -1):
            if i == len(a) or j == len(b):
                d[i][j] = (len(a) - i) + (len(b) - j)
            else:
                same = 0 if a[i] == b[j] else 1
                d[i][j] = min(d[i + 1][j] + 1, d[i][j + 1] + 1, d[i + 1][j + 1] + same)
    return d


def distance(a: Sequence[Hashable], b: Sequence[Hashable]) -> int:
    """The smallest number of operations that turns ``a`` into ``b`` (Levenshtein, unit costs)."""
    return _table(a, b)[0][0]


def difference(
    a: Sequence[Hashable], b: Sequence[Hashable], max_steps: int = MAX_DIFFERENCE_STEPS
) -> dict[str, Any]:
    """The one shortest list of operations of ADR-0042, from ``a`` to ``b``, in order."""
    if len(a) > max_steps or len(b) > max_steps:
        raise DifferenceTooLongError(f"more than {max_steps} steps")
    d = _table(a, b)
    i = j = 0
    changes: list[dict[str, Any]] = []
    while i < len(a) or j < len(b):
        both = i < len(a) and j < len(b)
        if both and a[i] == b[j] and d[i][j] == d[i + 1][j + 1]:
            op = "keep"
        elif both and d[i][j] == 1 + d[i + 1][j + 1]:
            op = "replace"
        elif i < len(a) and d[i][j] == 1 + d[i + 1][j]:
            op = "remove"
        else:
            op = "add"
        reads_first = op != "add"
        reads_second = op != "remove"
        changes.append(
            {
                "op": op,
                "from_step": i + 1 if reads_first else None,
                "from_activity": a[i] if reads_first else None,
                "to_step": j + 1 if reads_second else None,
                "to_activity": b[j] if reads_second else None,
            }
        )
        i += 1 if reads_first else 0
        j += 1 if reads_second else 0
    return {"distance": d[0][0], "changes": changes}


def _threshold(taking: Sequence[dict[str, Any]], threshold: int) -> list[dict[str, int]]:
    """One threshold, independently: each variant, in ranking position, joins the nearest
    representative within the threshold (the first in ranking position among equals), or
    becomes a representative."""
    representatives: list[dict[str, Any]] = []
    placed: list[dict[str, int]] = []
    for v in taking:
        apart = [(distance(v["steps"], r["steps"]), r["position"], r) for r in representatives]
        near = [pair for pair in apart if pair[0] <= threshold]
        if near:
            far, _, chosen = min(near, key=lambda n: (n[0], n[1]))
            placed.append(
                {
                    "variant_number": v["number"],
                    "representative": chosen["number"],
                    "distance": far,
                }
            )
        else:
            representatives.append(v)
            placed.append(
                {"variant_number": v["number"], "representative": v["number"], "distance": 0}
            )
    return placed


def _scope(rows: Sequence[dict[str, Any]]) -> dict[str, int]:
    return {"variants": len(rows), "cases": sum(v["cases"] for v in rows)}


def cluster(
    variants: Sequence[dict[str, Any]], max_variants: int, max_steps: int
) -> dict[str, Any]:
    """ADR-0042: which variants take part, and the clusters of each threshold. ``variants`` are
    rows with ``number``, ``position``, ``cases`` and ``steps``."""
    ranked = sorted(variants, key=lambda v: v["position"])
    short = [v for v in ranked if len(v["steps"]) <= max_steps]
    too_long = [v for v in ranked if len(v["steps"]) > max_steps]
    # The smallest whole number m, from 1, for which at most max_variants have m cases or more.
    m = 1
    while sum(v["cases"] >= m for v in short) > max_variants:
        m += 1
    taking_part = [v for v in short if v["cases"] >= m]
    too_rare = [v for v in short if v["cases"] < m]
    unavailable = None
    alone: list[dict[str, Any]] = []
    if len(taking_part) < 2:
        unavailable = "too_few_variants" if len(short) < 2 else "too_many_distinct"
        alone, taking_part = taking_part, []
    return {
        "max_variants": max_variants,
        "max_steps": max_steps,
        "min_cases": m,
        "unavailable": unavailable,
        "scope": {
            "taking_part": _scope(taking_part),
            "too_long": _scope(too_long),
            "too_rare": _scope(too_rare),
            "alone": _scope(alone),
        },
        "excluded": {
            "too_long": [v["number"] for v in too_long],
            "too_rare": [v["number"] for v in too_rare],
            "alone": [v["number"] for v in alone],
        },
        "members": {} if unavailable else {t: _threshold(taking_part, t) for t in (1, 2, 3)},
    }
