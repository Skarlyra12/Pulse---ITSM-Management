"""A slow, literal reading of ADR-0047 and ADR-0049 (Phase 07, T6).

This is the independent reference for the organisational analysis and the SLA evaluation. It is
meant to be *obviously correct*, not fast: where a record speaks of admissible orders, it
**tries every admissible order, one by one**:

- the resource at each place is what the orders put there;
- the class of a neighbouring pair is known when every order puts the same two values there;
- the handovers have a least and a most number over the orders;
- a case returns to a resource in every order, or only in some;
- the verdict of a rule is judged in each order, and is stated when all of them agree.

It has no limits, computes no checksum and refuses no rule document: it reads valid ones only.
Standard library only, and it imports nothing from ``pulse``. It was written from the records
and the data model before the engine was opened.

A **record** is the source position of an event, from 1 (ADR-0014). Times are whole microseconds
since 1970 in UTC. The rows it returns carry the column names of the data model.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from itertools import product
from pathlib import Path
from typing import Any

#: The columns of a log that are not attributes.
STANDARD = ("case_id", "activity", "timestamp", "resource", "lifecycle")

#: The classes of a neighbouring pair (ADR-0047).
HANDOVER = "handover"
SAME = "same_resource"
NOT_RECORDED = "resource_not_recorded"
NO_ORDER = "order_not_recorded"
CLASSES = (HANDOVER, SAME, NOT_RECORDED, NO_ORDER)
#: Each class, the column that counts its pairs and the one that counts the cases with one.
CLASS_COLUMNS = (
    (HANDOVER, "handovers", "cases_with_handover"),
    (SAME, "same_resource", "cases_with_same_resource"),
    (NOT_RECORDED, "resource_not_recorded", "cases_with_resource_not_recorded"),
    (NO_ORDER, "order_not_recorded", "cases_with_order_not_recorded"),
)

_EPOCH = datetime.fromisoformat("1970-01-01T00:00:00+00:00")


class RefusedInputError(ValueError):
    """The reference refuses this input. Messages never hold a value of an input."""


def _utf8(text: str) -> bytes:
    return text.encode("utf-8")


# --- events --------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Event:
    """One event. ``attributes`` holds the recorded ones: their text form, or ``None`` for a
    value that has none (a list or an object)."""

    case_id: str
    activity: str
    lifecycle: str | None
    time_us: int
    record: int
    resource: str | None
    attributes: dict[str, str | None] = field(default_factory=dict)


def microseconds(text: str) -> int:
    moment = datetime.fromisoformat(text.strip())
    if moment.tzinfo is None:
        raise RefusedInputError("a time without an offset")
    return (moment - _EPOCH) // timedelta(microseconds=1)


def text_form(value: object) -> str | None:
    """The text that PostgreSQL writes for a value of a JSON file (ADR-0049)."""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        text = repr(value)
        if "e" in text or "n" in text:
            raise RefusedInputError("a number that this reference cannot write")
        return text
    return None


def _empty(value: object) -> bool:
    """What the import leaves out: nothing, or white space only."""
    return value is None or (isinstance(value, str) and not value.strip())


def _event(record: int, fields: dict[str, Any]) -> Event:
    resource = fields.get("resource")
    lifecycle = fields.get("lifecycle")
    return Event(
        case_id=str(fields["case_id"]).strip(),
        activity=str(fields["activity"]).strip(),
        lifecycle=None if _empty(lifecycle) else str(lifecycle).strip().lower(),
        time_us=microseconds(str(fields["timestamp"])),
        record=record,
        resource=None if _empty(resource) else str(resource).strip(),
        attributes={
            name: text_form(value)
            for name, value in fields.items()
            if name not in STANDARD and not _empty(value)
        },
    )


def read_log(path: Path) -> list[Event]:
    """The events of a CSV file, or of a JSON list of objects."""
    if path.suffix == ".json":
        rows = json.loads(path.read_text(encoding="utf-8"))
        return [_event(record, row) for record, row in enumerate(rows, 1)]
    with path.open(encoding="utf-8", newline="") as file:
        return [_event(record, row) for record, row in enumerate(csv.DictReader(file), 1)]


def cases_of(events: Sequence[Event]) -> list[tuple[str, list[Event]]]:
    """The events of each case, the cases in the byte order of their IDs."""
    found: dict[str, list[Event]] = {}
    for event in events:
        found.setdefault(event.case_id, []).append(event)
    return sorted(found.items(), key=lambda item: _utf8(item[0]))


def is_step(event: Event) -> bool:
    """A completed activity (ADR-0039)."""
    return event.lifecycle is None or event.lifecycle == "complete"


def instants_of(events: Sequence[Event]) -> list[list[Event]]:
    """The steps of a case by instant, in time order; inside one, in source order."""
    steps = sorted((e for e in events if is_step(e)), key=lambda e: (e.time_us, e.record))
    instants: list[list[Event]] = []
    for step in steps:
        if not instants or instants[-1][0].time_us != step.time_us:
            instants.append([])
        instants[-1].append(step)
    return instants


# --- every admissible order ----------------------------------------------------------------------


def arrangements(values: Sequence[str | None]) -> Iterator[tuple[str | None, ...]]:
    """Every different order of the values of one instant, which is a multiset."""
    if not values:
        yield ()
        return
    rest = list(values)
    taken: set[str | None] = set()
    for index, value in enumerate(rest):
        if value in taken:
            continue
        taken.add(value)
        for tail in arrangements(rest[:index] + rest[index + 1 :]):
            yield (value, *tail)


def admissible_orders(
    instants: Sequence[Sequence[str | None]],
) -> Iterator[tuple[str | None, ...]]:
    """Every sequence that keeps the time order of the instants, one value for each step.

    Two orders that put equal values everywhere are one here: nothing below can tell them apart.
    """
    for choice in product(*[list(arrangements(instant)) for instant in instants]):
        yield tuple(value for part in choice for value in part)


def holds_return(order: Sequence[str | None], resource: str) -> bool:
    """A step by the resource, a later one by another recorded resource, and it again."""
    been = False
    left = False
    for value in order:
        if value == resource:
            if left:
                return True
            been = True
        elif value is not None and been:
            left = True
    return False


@dataclass(frozen=True)
class CaseOrders:
    """What every admissible order of the resources of one case gives."""

    places: tuple[frozenset[str | None], ...]
    pairs: tuple[frozenset[tuple[str | None, str | None]], ...]
    least: int
    most: int
    #: The handovers from one resource to another that every order holds at least.
    least_between: dict[tuple[str, str], int]
    returns_in_every: frozenset[str]
    returns_in_some: frozenset[str]


def try_every_order(instants: Sequence[Sequence[str | None]]) -> CaseOrders:
    size = sum(len(instant) for instant in instants)
    present = {value for instant in instants for value in instant if value is not None}
    places: list[set[str | None]] = [set() for _ in range(size)]
    pairs: list[set[tuple[str | None, str | None]]] = [set() for _ in range(max(size - 1, 0))]
    least: int | None = None
    most = 0
    least_between: dict[tuple[str, str], int] | None = None
    in_every = set(present)
    in_some: set[str] = set()
    for order in admissible_orders(instants):
        for place, value in enumerate(order):
            places[place].add(value)
        handed: dict[tuple[str, str], int] = {}
        for place in range(size - 1):
            first, second = order[place], order[place + 1]
            pairs[place].add((first, second))
            if first is not None and second is not None and first != second:
                handed[first, second] = handed.get((first, second), 0) + 1
        total = sum(handed.values())
        least = total if least is None else min(least, total)
        most = max(most, total)
        if least_between is None:
            least_between = handed
        else:
            least_between = {
                pair: min(count, handed[pair])
                for pair, count in least_between.items()
                if pair in handed
            }
        here = {resource for resource in present if holds_return(order, resource)}
        in_every &= here
        in_some |= here
    return CaseOrders(
        places=tuple(frozenset(values) for values in places),
        pairs=tuple(frozenset(values) for values in pairs),
        least=least or 0,
        most=most,
        least_between=least_between or {},
        returns_in_every=frozenset(in_every),
        returns_in_some=frozenset(in_some),
    )


def pair_class(seen: frozenset[tuple[str | None, str | None]]) -> str:
    """The class of a pair of neighbouring places, from what every order puts there."""
    if len(seen) != 1:
        return NO_ORDER
    ((first, second),) = seen
    if first is None or second is None:
        return NOT_RECORDED
    return SAME if first == second else HANDOVER


# --- ADR-0047: the organisational analysis -------------------------------------------------------


@dataclass(frozen=True)
class Analysis:
    """Rows under the column names of the data model, and what only the orders know."""

    totals: dict[str, Any]
    resources: list[dict[str, Any]]
    pairs: list[dict[str, Any]]
    cases: list[dict[str, Any]]
    handovers: list[dict[str, Any]]
    cases_of_class: dict[str, list[str]]
    #: Per case: the least and the most handovers over its orders.
    least_and_most: dict[str, tuple[int, int]]
    #: Over all cases: what every order holds at least, per ordered pair of resource numbers.
    least_between: dict[tuple[int, int], int]


def numbers_of(cases: Sequence[tuple[str, list[Event]]]) -> dict[str, int]:
    """Resources numbered by first appearance: by case, then instant, then name."""
    number: dict[str, int] = {}
    for _, events in cases:
        for instant in instants_of(events):
            new = {s.resource for s in instant if s.resource is not None} - set(number)
            for name in sorted(new, key=_utf8):
                number[name] = len(number) + 1
    return number


def _return_class(steps: Sequence[Event], orders: CaseOrders) -> str | None:
    if not steps:
        return None
    if all(step.resource is None for step in steps):
        return "no_resource"
    if orders.returns_in_every:
        return "returns"
    return NO_ORDER if orders.returns_in_some else "none"


def _places(orders: CaseOrders) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for place, values in enumerate(orders.places, 1):
        if len(values) == 1:
            (value,) = values
            rows.append({"place": place, "resource": value, "recorded": True})
        else:
            rows.append({"place": place, "recorded": False, "possible": set(values)})
    return rows


def _case_row(
    case_id: str, events: Sequence[Event], orders: CaseOrders, number: dict[str, int]
) -> dict[str, Any]:
    steps = [event for instant in instants_of(events) for event in instant]
    classes = [pair_class(seen) for seen in orders.pairs]
    only_some = orders.returns_in_some - orders.returns_in_every
    return {
        "case_id": case_id,
        "steps": len(steps),
        "attributed_steps": sum(step.resource is not None for step in steps),
        "other_events": len(events) - len(steps),
        "other_event_records": sorted(e.record for e in events if not is_step(e)),
        "resources": sorted({number[s.resource] for s in steps if s.resource is not None}),
        "places": _places(orders),
        "neighbouring": [
            {"places": [place, place + 1], "class": name} for place, name in enumerate(classes, 1)
        ],
        "handovers": classes.count(HANDOVER),
        "same_resource": classes.count(SAME),
        "resource_not_recorded": classes.count(NOT_RECORDED),
        "order_not_recorded": classes.count(NO_ORDER),
        "returns": _return_class(steps, orders),
        "returned_to": sorted(number[name] for name in orders.returns_in_every),
        "may_return_to": sorted(number[name] for name in only_some),
    }


def _handover_rows(
    case_id: str,
    instants: Sequence[Sequence[Event]],
    orders: CaseOrders,
    number: dict[str, int],
) -> list[dict[str, Any]]:
    """One row per pair of class ``handover``, with its two records: the last step of the
    earlier instant and the first of the later one, each by source position."""
    of_place = [index for index, instant in enumerate(instants) for _ in instant]
    rows: list[dict[str, Any]] = []
    for index, seen in enumerate(orders.pairs):
        if pair_class(seen) != HANDOVER:
            continue
        ((first, second),) = seen
        assert first is not None
        assert second is not None
        earlier, later = of_place[index], of_place[index + 1]
        assert earlier < later, "a handover inside one instant"
        rows.append(
            {
                "case_id": case_id,
                "place": index + 1,
                "from_number": number[first],
                "to_number": number[second],
                "from_record": max(step.record for step in instants[earlier]),
                "to_record": min(step.record for step in instants[later]),
            }
        )
    return rows


def _resource_rows(
    number: dict[str, int],
    events: Sequence[Event],
    cases: Sequence[dict[str, Any]],
    handovers: Sequence[dict[str, Any]],
    pairs: Sequence[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            "number": own,
            "name": name,
            "steps": sum(is_step(e) and e.resource == name for e in events),
            "cases": sum(own in row["resources"] for row in cases),
            "handovers_out": sum(row["from_number"] == own for row in handovers),
            "handovers_in": sum(row["to_number"] == own for row in handovers),
            "partners": sum(own in (row["a"], row["b"]) for row in pairs),
            "cases_returned_to": sum(own in row["returned_to"] for row in cases),
            "cases_may_return_to": sum(own in row["may_return_to"] for row in cases),
        }
        for name, own in number.items()
    ]


def _pair_rows(
    cases: Sequence[dict[str, Any]], handovers: Sequence[dict[str, Any]]
) -> list[dict[str, Any]]:
    """One row per pair of resources with a common case, ``a`` below ``b``."""
    together: dict[tuple[int, int], int] = {}
    for row in cases:
        for a in row["resources"]:
            for b in row["resources"]:
                if a < b:
                    together[a, b] = together.get((a, b), 0) + 1
    directed: dict[tuple[int, int], int] = {}
    for row in handovers:
        key = (row["from_number"], row["to_number"])
        directed[key] = directed.get(key, 0) + 1
    return [
        {
            "a": a,
            "b": b,
            "handovers_ab": directed.get((a, b), 0),
            "handovers_ba": directed.get((b, a), 0),
            "handovers": directed.get((a, b), 0) + directed.get((b, a), 0),
            "cases": count,
        }
        for (a, b), count in sorted(together.items())
    ]


def _totals(
    events: Sequence[Event],
    cases: Sequence[dict[str, Any]],
    resources: int,
    pairs: Sequence[dict[str, Any]],
) -> dict[str, Any]:
    others: dict[str, int] = {}
    for event in events:
        if not is_step(event):
            assert event.lifecycle is not None
            others[event.lifecycle] = others.get(event.lifecycle, 0) + 1
    with_steps = [row for row in cases if row["steps"]]
    totals: dict[str, Any] = {
        "events": len(events),
        "steps": sum(row["steps"] for row in cases),
        "attributed_steps": sum(row["attributed_steps"] for row in cases),
        "other_events": others,
        "cases": len(cases),
        "cases_without_steps": len(cases) - len(with_steps),
        "cases_with_other_events": sum(row["other_events"] > 0 for row in cases),
        "cases_without_resource": sum(row["returns"] == "no_resource" for row in cases),
        "cases_with_unattributed_step": sum(
            row["steps"] > row["attributed_steps"] for row in cases
        ),
        "resources": resources,
        "pairs": len(pairs),
        "handover_pairs": sum(
            (row["handovers_ab"] > 0) + (row["handovers_ba"] > 0) for row in pairs
        ),
        "cases_returning": sum(row["returns"] == "returns" for row in cases),
        "cases_return_order_not_recorded": sum(row["returns"] == NO_ORDER for row in cases),
        "cases_not_returning": sum(row["returns"] == "none" for row in cases),
    }
    for _, column, cases_column in CLASS_COLUMNS:
        totals[column] = sum(row[column] for row in cases)
        totals[cases_column] = sum(row[column] > 0 for row in cases)
    return totals


def analyse(events: Sequence[Event]) -> Analysis:
    cases = cases_of(events)
    number = numbers_of(cases)
    case_rows: list[dict[str, Any]] = []
    handovers: list[dict[str, Any]] = []
    least_and_most: dict[str, tuple[int, int]] = {}
    least_between: dict[tuple[int, int], int] = {}
    for case_id, own in cases:
        instants = instants_of(own)
        orders = try_every_order([[step.resource for step in instant] for instant in instants])
        case_rows.append(_case_row(case_id, own, orders, number))
        handovers.extend(_handover_rows(case_id, instants, orders, number))
        least_and_most[case_id] = (orders.least, orders.most)
        for (first, second), count in orders.least_between.items():
            key = (number[first], number[second])
            least_between[key] = least_between.get(key, 0) + count
    pairs = _pair_rows(case_rows, handovers)
    totals = _totals(events, case_rows, len(number), pairs)
    cases_of_class = {
        name: [row["case_id"] for row in case_rows if row[column] > 0]
        for name, column, _ in CLASS_COLUMNS
    }
    return Analysis(
        totals=totals,
        resources=_resource_rows(number, events, case_rows, handovers, pairs),
        pairs=pairs,
        cases=case_rows,
        handovers=handovers,
        cases_of_class=cases_of_class,
        least_and_most=least_and_most,
        least_between=least_between,
    )


# --- ADR-0049: the SLA evaluation ----------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    """A valid rule document. ``conditions`` are ``(attribute, values)``."""

    conditions: tuple[tuple[str, frozenset[str]], ...]
    start: str
    end: str
    within_us: int


def rule_of(body: bytes | str) -> Rule:
    document = json.loads(body)
    return Rule(
        conditions=tuple(
            (condition["attribute"], frozenset(condition["values"]))
            for condition in document["applies_to"]
        ),
        start=document["start"]["activity"],
        end=document["end"]["activity"],
        within_us=document["within_seconds"] * 1_000_000,
    )


def canonical_document(body: bytes) -> bytes:
    """The document without its name: keys sorted, no white space, conditions and values in
    byte order (ADR-0049, "Identity")."""
    document = json.loads(body)
    del document["name"]
    document["applies_to"] = sorted(
        (
            {"attribute": c["attribute"], "values": sorted(c["values"], key=_utf8)}
            for c in document["applies_to"]
        ),
        key=lambda c: _utf8(c["attribute"]),
    )
    text = json.dumps(document, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return text.encode("utf-8")


def verdict_in_one_order(
    order: Sequence[str | None], times: Sequence[int], last_us: int, rule: Rule
) -> tuple[str, str | None]:
    """The verdict of a case when its steps happened in exactly this order.

    ``times`` is the time of each place, and ``last_us`` that of the case's latest event."""
    begin = order.index(rule.start)
    for place in range(begin + 1, len(order)):
        if order[place] == rule.end:
            if times[place] - times[begin] <= rule.within_us:
                return "met", None
            return "breached", "end_recorded"
    if last_us - times[begin] > rule.within_us:
        return "breached", "end_not_recorded"
    return "open", None


def verdict_over_every_order(events: Sequence[Event], rule: Rule) -> tuple[str, str | None]:
    """The verdict that every admissible order gives, or ``undetermined`` for the order."""
    instants = instants_of(events)
    times = [step.time_us for instant in instants for step in instant]
    last_us = max(event.time_us for event in events)
    found = {
        verdict_in_one_order(order, times, last_us, rule)
        for order in admissible_orders([[s.activity for s in instant] for instant in instants])
    }
    if len(found) == 1:
        return found.pop()
    return "undetermined", "order"


def _meets(step: Event, rule: Rule) -> bool:
    return all(step.attributes.get(name) in values for name, values in rule.conditions)


def _applies(firsts: Sequence[Event], rule: Rule) -> tuple[str, str | None] | None:
    """``None`` when the rule applies; otherwise the verdict and its detail."""
    holds = [_meets(step, rule) for step in firsts]
    if all(holds):
        return None
    if any(holds):
        return "undetermined", "attribute"
    other = any(
        name in step.attributes and step.attributes[name] not in values
        for step in firsts
        for name, values in rule.conditions
    )
    return "not_applicable", "other_value" if other else "attribute_not_recorded"


def _changed(events: Sequence[Event], firsts: Sequence[Event], rule: Rule) -> bool:
    """A later event records a condition's attribute with a text form that the start did not
    record, or as a list or an object."""
    start_us = firsts[0].time_us
    for name, _ in rule.conditions:
        at_start = {step.attributes[name] for step in firsts if name in step.attributes}
        for event in events:
            if event.time_us <= start_us or name not in event.attributes:
                continue
            value = event.attributes[name]
            if value is None or value not in at_start:
                return True
    return False


def evaluate_case(case_id: str, events: Sequence[Event], rule: Rule) -> dict[str, Any]:
    row: dict[str, Any] = {
        "case_id": case_id,
        "verdict": "no_start",
        "detail": None,
        "start_record": None,
        "start_us": None,
        "end_record": None,
        "end_us": None,
        "elapsed_us": None,
        "last_record": None,
        "end_at_start_instant": False,
        "attribute_changed": False,
    }
    instants = instants_of(events)
    started = [
        index
        for index, instant in enumerate(instants)
        if any(step.activity == rule.start for step in instant)
    ]
    if not started:
        return row
    here = instants[started[0]]
    firsts = [step for step in here if step.activity == rule.start]
    start = min(firsts, key=lambda step: step.record)
    row["start_record"], row["start_us"] = start.record, start.time_us
    row["end_at_start_instant"] = any(step.activity == rule.end for step in here)
    outside = _applies(firsts, rule)
    if outside is not None:
        row["verdict"], row["detail"] = outside
        if row["verdict"] == "not_applicable":
            row["attribute_changed"] = _changed(events, firsts, rule)
        return row
    row["attribute_changed"] = _changed(events, firsts, rule)
    row["verdict"], row["detail"] = verdict_over_every_order(events, rule)
    decided_by_a_later_end = row["detail"] == "end_recorded" or (
        row["verdict"] == "met" and not row["end_at_start_instant"]
    )
    if decided_by_a_later_end:
        later = next(
            [step for step in instant if step.activity == rule.end]
            for instant in instants[started[0] + 1 :]
            if any(step.activity == rule.end for step in instant)
        )
        end = min(later, key=lambda step: step.record)
        row["end_record"], row["end_us"] = end.record, end.time_us
        row["elapsed_us"] = end.time_us - start.time_us
    if row["detail"] == "end_not_recorded":
        latest = max(event.time_us for event in events)
        row["last_record"] = min(e.record for e in events if e.time_us == latest)
    return row


@dataclass(frozen=True)
class Evaluation:
    totals: dict[str, int]
    cases: list[dict[str, Any]]


def evaluate(events: Sequence[Event], rule: Rule) -> Evaluation:
    cases = [evaluate_case(case_id, own, rule) for case_id, own in cases_of(events)]

    def count(verdict: str, detail: str | None = None) -> int:
        return sum(
            row["verdict"] == verdict and (detail is None or row["detail"] == detail)
            for row in cases
        )

    changed = [row["verdict"] for row in cases if row["attribute_changed"]]
    totals = {
        "events": len(events),
        "steps": sum(is_step(event) for event in events),
        "cases": len(cases),
        "no_start": count("no_start"),
        "not_applicable_other_value": count("not_applicable", "other_value"),
        "not_applicable_not_recorded": count("not_applicable", "attribute_not_recorded"),
        "met": count("met"),
        "breached_end_recorded": count("breached", "end_recorded"),
        "breached_end_not_recorded": count("breached", "end_not_recorded"),
        "open": count("open"),
        "undetermined_order": count("undetermined", "order"),
        "undetermined_attribute": count("undetermined", "attribute"),
        "changed_applicable": sum(verdict != "not_applicable" for verdict in changed),
        "changed_not_applicable": sum(verdict == "not_applicable" for verdict in changed),
    }
    return Evaluation(totals=totals, cases=cases)
