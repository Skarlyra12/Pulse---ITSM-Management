"""The organisation reference against the hand-worked fixtures of T1, the tables of ADR-0047
and ADR-0049 and the counts of the budgets (Phase 07, T6).

Every expected value comes from a fixture or is typed here from a record. Nothing here calls
the engine: that is test_organization_reference_engine.py.
"""

import json
import random
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from organization_reference import (
    Analysis,
    Event,
    Rule,
    analyse,
    canonical_document,
    evaluate,
    read_log,
    rule_of,
)

DATA = Path(__file__).parents[4] / "datasets" / "synthetic"
ORGANIZATION = DATA / "organization-fixtures"
SLA = DATA / "sla-fixtures"
ORGANIZATION_FIXTURES = sorted(p.parent.name for p in ORGANIZATION.glob("*/expected.json"))
SLA_FIXTURES = sorted(p.parent.name for p in SLA.glob("*/expected.json"))
ACCEPTED_RULES = sorted(p.parent.name for p in SLA.glob("rules/accepted-*/expected.json"))

_MINUTE = 60_000_000


def without_why(value: Any) -> Any:
    """A fixture without the words that explain it."""
    if isinstance(value, dict):
        return {key: without_why(item) for key, item in value.items() if key != "why"}
    if isinstance(value, list):
        return [without_why(item) for item in value]
    return value


def expected_of(path: Path) -> dict[str, Any]:
    found: dict[str, Any] = without_why(json.loads(path.read_text(encoding="utf-8")))
    return found


def organization_log(name: str) -> list[Event]:
    expected = expected_of(ORGANIZATION / name / "expected.json")
    return read_log(ORGANIZATION / name / expected.get("events_file", "events.csv"))


def accepted_rule(name: str) -> dict[str, Any]:
    found: dict[str, Any] = expected_of(SLA / "rules" / name / "expected.json")["accepted"]
    return found


#: The accepted rules whose fixture writes the canonical document out; the others are too long.
WRITTEN_OUT = [name for name in ACCEPTED_RULES if "document" in accepted_rule(name)]


def test_the_fixtures_are_all_here() -> None:
    assert len(ORGANIZATION_FIXTURES) == 10
    assert len(SLA_FIXTURES) == 11
    assert len(ACCEPTED_RULES) == 10
    assert len(WRITTEN_OUT) == 6


# --- the organisational fixtures -----------------------------------------------------------------


def _possible_as_sets(cases: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The values that an unrecorded place may hold have no order."""
    return [
        {
            **case,
            "places": [
                {**place, "possible": set(place["possible"])} if "possible" in place else place
                for place in case["places"]
            ],
        }
        for case in cases
    ]


@pytest.mark.parametrize("name", ORGANIZATION_FIXTURES)
def test_every_organisational_fixture(name: str) -> None:
    expected = expected_of(ORGANIZATION / name / "expected.json")

    got = analyse(organization_log(name))

    assert got.totals == expected["totals"]
    handovers = got.totals["handovers"]
    bounds = {"at_least": handovers, "at_most": handovers + got.totals["order_not_recorded"]}
    assert bounds == expected["bounds"]
    assert got.cases_of_class == expected["cases_of_class"]
    assert got.resources == expected["resources"]
    assert got.pairs == sorted(expected["pairs"], key=lambda row: (row["a"], row["b"]))
    assert got.cases == _possible_as_sets(expected["cases"])
    assert got.handovers == expected["handovers"]


def assert_bounds_hold_every_order(got: Analysis) -> None:
    """ADR-0047: the counted handovers are a lower bound, and with the unrecorded pairs an
    upper one, of what any order holds: in all, per case and per pair of resources."""
    for case in got.cases:
        least, most = got.least_and_most[case["case_id"]]
        assert case["handovers"] <= least
        assert most <= case["handovers"] + case["order_not_recorded"]
    for row in got.pairs:
        for giver, receiver, counted in (
            (row["a"], row["b"], row["handovers_ab"]),
            (row["b"], row["a"], row["handovers_ba"]),
        ):
            assert counted <= got.least_between.get((giver, receiver), 0)


@pytest.mark.parametrize("name", ORGANIZATION_FIXTURES)
def test_the_stated_bounds_hold_every_order_of_a_fixture(name: str) -> None:
    assert_bounds_hold_every_order(analyse(organization_log(name)))


# --- the SLA fixtures ----------------------------------------------------------------------------


def _groups(totals: dict[str, int]) -> dict[str, int]:
    return {
        "no_start": totals["no_start"],
        "does_not_apply": totals["not_applicable_other_value"]
        + totals["not_applicable_not_recorded"],
        "applicability_not_recorded": totals["undetermined_attribute"],
        "applies": totals["met"]
        + totals["breached_end_recorded"]
        + totals["breached_end_not_recorded"]
        + totals["open"]
        + totals["undetermined_order"],
    }


def _compliance(totals: dict[str, int]) -> dict[str, int]:
    breached = totals["breached_end_recorded"] + totals["breached_end_not_recorded"]
    return {
        "met": totals["met"],
        "decided": totals["met"] + breached,
        "applicable": _groups(totals)["applies"],
        "at_least": totals["met"],
        "at_most": totals["met"] + totals["open"] + totals["undetermined_order"],
        "may_belong": totals["undetermined_attribute"],
    }


def rows_without_instants(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The fixtures name records; the instants follow from them."""
    return [
        {key: value for key, value in row.items() if key not in ("start_us", "end_us")}
        for row in rows
    ]


@pytest.mark.parametrize("name", SLA_FIXTURES)
def test_every_sla_fixture(name: str) -> None:
    expected = expected_of(SLA / name / "expected.json")
    events = read_log(SLA / name / expected["events_file"])

    for form in expected.get("text_forms", []):
        event = events[form["record"] - 1]
        assert ("priority" in event.attributes) == form["recorded"]
        assert event.attributes.get("priority") == form["text_form"]

    for evaluation in expected["evaluations"]:
        rule = rule_of((SLA / name / evaluation["rule_file"]).read_bytes())
        got = evaluate(events, rule)

        assert got.totals == evaluation["totals"]
        assert _groups(got.totals) == evaluation["groups"]
        assert _compliance(got.totals) == evaluation["compliance"]
        assert rows_without_instants(got.cases) == evaluation["cases"]
        for row in got.cases:
            if row["elapsed_us"] is not None:
                assert row["end_us"] - row["start_us"] == row["elapsed_us"]


@pytest.mark.parametrize("name", WRITTEN_OUT)
def test_the_canonical_document_of_an_accepted_rule(name: str) -> None:
    accepted = accepted_rule(name)

    for body in sorted((SLA / "rules" / name).glob("rule*.json")):
        assert canonical_document(body.read_bytes()).decode("utf-8") == accepted["document"]


# --- the tables of ADR-0047, typed from the record -----------------------------------------------


def case_of(*instants: str) -> list[Event]:
    """One case. Each argument is an instant, each letter a step by that resource, and a dash a
    step without one."""
    events: list[Event] = []
    for place, instant in enumerate(instants):
        for letter in instant:
            events.append(
                Event(
                    case_id="C",
                    activity="Work",
                    lifecycle="complete",
                    time_us=place * _MINUTE,
                    record=len(events) + 1,
                    resource=None if letter == "-" else letter,
                )
            )
    return events


@pytest.mark.parametrize(
    ("instants", "classes", "least", "most"),
    [
        (("A", "B"), (1, 0, 0, 0), 1, 1),
        (("AA", "B"), (1, 1, 0, 0), 1, 1),
        (("A", "-", "B"), (0, 0, 2, 0), 0, 0),
        (("A", "AB"), (0, 0, 0, 2), 1, 2),
        (("A", "AB", "A"), (0, 0, 0, 3), 2, 2),
    ],
)
def test_the_table_of_neighbouring_pairs(
    instants: tuple[str, ...], classes: tuple[int, int, int, int], least: int, most: int
) -> None:
    got = analyse(case_of(*instants))
    (row,) = got.cases

    assert (
        row["handovers"],
        row["same_resource"],
        row["resource_not_recorded"],
        row["order_not_recorded"],
    ) == classes
    assert got.least_and_most["C"] == (least, most)


def test_every_order_holds_one_handover_each_way_and_none_is_counted() -> None:
    got = analyse(case_of("A", "AB", "A"))

    assert got.handovers == []
    assert got.least_between == {(1, 2): 1, (2, 1): 1}


@pytest.mark.parametrize(
    ("instants", "returns", "returned_to", "may_return_to"),
    [
        (("A", "B", "A"), "returns", [1], []),
        (("A", "B", "C", "A"), "returns", [1], []),
        (("A", "-", "A"), "none", [], []),
        (("AB", "A"), "order_not_recorded", [], [1]),
        (("AB", "AB"), "order_not_recorded", [], [1, 2]),
        (("A", "B", "A", "B"), "returns", [1, 2], []),
        (("--",), "no_resource", [], []),
    ],
)
def test_the_table_of_returns(
    instants: tuple[str, ...], returns: str, returned_to: list[int], may_return_to: list[int]
) -> None:
    (row,) = analyse(case_of(*instants)).cases

    assert row["returns"] == returns
    assert row["returned_to"] == returned_to
    assert row["may_return_to"] == may_return_to


# --- the walk of ADR-0049, typed from the record -------------------------------------------------

_WITHIN_AN_HOUR = Rule(conditions=(), start="Register", end="Resolve", within_us=60 * _MINUTE)


def _steps(*steps: tuple[str, int]) -> list[Event]:
    """One case of ``(activity, minute)`` steps."""
    return [
        Event("C", activity, "complete", minute * _MINUTE, record, None)
        for record, (activity, minute) in enumerate(steps, 1)
    ]


@pytest.mark.parametrize(
    ("steps", "verdict", "detail"),
    [
        ((("Register", 0), ("Resolve", 60)), "met", None),
        ((("Register", 0), ("Resolve", 61)), "breached", "end_recorded"),
        ((("Register", 0), ("Note", 61)), "breached", "end_not_recorded"),
        ((("Register", 0), ("Note", 60)), "open", None),
        ((("Resolve", 0), ("Register", 1)), "open", None),
        ((("Register", 0), ("Resolve", 0)), "undetermined", "order"),
        ((("Register", 0), ("Resolve", 0), ("Resolve", 30)), "met", None),
        ((("Register", 0), ("Resolve", 0), ("Resolve", 90)), "undetermined", "order"),
        ((("Resolve", 0), ("Note", 5)), "no_start", None),
    ],
)
def test_the_walk(steps: tuple[tuple[str, int], ...], verdict: str, detail: str | None) -> None:
    (row,) = evaluate(_steps(*steps), _WITHIN_AN_HOUR).cases

    assert (row["verdict"], row["detail"]) == (verdict, detail)


# --- the mark of an end at the start's instant ---------------------------------------------------


def rule_document(
    conditions: dict[str, list[str]], start: str, end: str, within_seconds: int
) -> bytes:
    """A submitted rule, its conditions in the order in which they are given."""
    return json.dumps(
        {
            "format": "pulse-sla-rule",
            "version": 1,
            "name": "A rule of the reference tests",
            "applies_to": [
                {"attribute": attribute, "values": values}
                for attribute, values in conditions.items()
            ],
            "start": {"activity": start},
            "end": {"activity": end},
            "within_seconds": within_seconds,
        }
    ).encode("utf-8")


#: ADR-0049, "Made exact after the design gate": the mark is a fact of the events, set for
#: every case with a start whatever its verdict. No fixture of T1 holds a case whose verdict
#: comes from the attribute and that has an end at the start's instant.
P1_WITHIN_AN_HOUR = rule_document({"priority": ["P1"]}, "Register", "Resolve", 3_600)


def end_at_start_events() -> list[Event]:
    """U1: two registrations at one instant, one with P1 and one without a priority, and a
    Resolve then. N1: a registration without a priority and a Resolve then. S1: no start."""
    rows: list[tuple[str, str, int, dict[str, str | None]]] = [
        ("U1", "Register", 0, {"priority": "P1"}),
        ("U1", "Register", 0, {}),
        ("U1", "Resolve", 0, {}),
        ("N1", "Register", 10, {}),
        ("N1", "Resolve", 10, {"priority": "P1"}),
        ("S1", "Resolve", 20, {"priority": "P1"}),
    ]
    return [
        Event(case_id, activity, "complete", minute * _MINUTE, record, None, attributes)
        for record, (case_id, activity, minute, attributes) in enumerate(rows, 1)
    ]


#: Written by hand, case by case in the byte order of the IDs: verdict, detail, start record
#: and the mark.
END_AT_START_EXPECTED = [
    ("N1", "not_applicable", "attribute_not_recorded", 4, True),
    ("S1", "no_start", None, None, False),
    ("U1", "undetermined", "attribute", 1, True),
]


def test_an_end_at_the_start_instant_is_marked_whatever_the_verdict() -> None:
    got = evaluate(end_at_start_events(), rule_of(P1_WITHIN_AN_HOUR))

    assert [
        (
            row["case_id"],
            row["verdict"],
            row["detail"],
            row["start_record"],
            row["end_at_start_instant"],
        )
        for row in got.cases
    ] == END_AT_START_EXPECTED
    for row in got.cases:
        assert row["end_record"] is None
        assert row["elapsed_us"] is None
        assert row["last_record"] is None
        assert row["attribute_changed"] is False


# --- the three clean committed logs, budgets section 1 -------------------------------------------

CLEAN_LOGS = ("itsm-small", "o2c-small", "onboarding-small")
CLOCKS = {"recorded": 1, "hour": 60 * _MINUTE, "day": 24 * 60 * _MINUTE}

#: Events, steps, cases; resources, steps without one; most resources in one case.
SIZES = {
    "itsm-small": (571, 571, 100, 5, 175, 4),
    "o2c-small": (736, 636, 100, 6, 130, 6),
    "onboarding-small": (812, 812, 100, 5, 0, 5),
}
#: Handovers, same resource, resource not recorded, order not recorded.
CLASS_COUNTS = {
    "recorded": ((110, 171, 190, 0), (306, 0, 230, 0), (511, 201, 0, 0)),
    "hour": ((66, 144, 128, 133), (143, 0, 99, 294), (454, 190, 0, 68)),
    "day": ((2, 11, 3, 455), (0, 0, 33, 503), (68, 53, 0, 591)),
}
#: As recorded: ordered pairs with a handover, pairs with a common case; cases that return,
#: that may, that do not.
NETWORKS = {
    "itsm-small": (11, 10, 1, 0, 99),
    "o2c-small": (5, 15, 0, 0, 100),
    "onboarding-small": (12, 10, 75, 0, 25),
}
#: The example rule of each log, then the cases it applies to, met and breached.
EXAMPLE_RULES = {
    "itsm-small": (
        rule_document({"priority": ["P1"]}, "Register incident", "Resolve", 4 * 3_600),
        (6, 3, 3),
    ),
    "o2c-small": (
        rule_document({}, "Create order", "Receive payment", 30 * 86_400),
        (100, 88, 12),
    ),
    "onboarding-small": (
        rule_document(
            {"department": ["Engineering"]}, "Sign contract", "First working day", 7 * 86_400
        ),
        (25, 25, 0),
    ),
}


def clean_log(name: str, clock: str = "recorded") -> list[Event]:
    """A committed log, its times cut to the clock."""
    unit = CLOCKS[clock]
    return [
        replace(event, time_us=event.time_us // unit * unit)
        for event in read_log(DATA / name / "events.csv")
    ]


@pytest.mark.parametrize("name", CLEAN_LOGS)
@pytest.mark.parametrize("clock", CLOCKS)
def test_the_classes_of_the_clean_logs(name: str, clock: str) -> None:
    got = analyse(clean_log(name, clock))

    assert (
        got.totals["handovers"],
        got.totals["same_resource"],
        got.totals["resource_not_recorded"],
        got.totals["order_not_recorded"],
    ) == CLASS_COUNTS[clock][CLEAN_LOGS.index(name)]
    assert_bounds_hold_every_order(got)


@pytest.mark.parametrize("name", CLEAN_LOGS)
def test_the_sizes_and_networks_of_the_clean_logs(name: str) -> None:
    got = analyse(clean_log(name))
    totals = got.totals

    assert (
        totals["events"],
        totals["steps"],
        totals["cases"],
        totals["resources"],
        totals["steps"] - totals["attributed_steps"],
        max(len(case["resources"]) for case in got.cases),
    ) == SIZES[name]
    assert (
        totals["handover_pairs"],
        totals["pairs"],
        totals["cases_returning"],
        totals["cases_return_order_not_recorded"],
        totals["cases_not_returning"],
    ) == NETWORKS[name]


@pytest.mark.parametrize("name", CLEAN_LOGS)
def test_the_example_rule_of_each_clean_log(name: str) -> None:
    body, counts = EXAMPLE_RULES[name]

    got = evaluate(clean_log(name), rule_of(body))

    groups = _groups(got.totals)
    breached = got.totals["breached_end_recorded"] + got.totals["breached_end_not_recorded"]
    assert (groups["applies"], got.totals["met"], breached) == counts
    assert not any(row["attribute_changed"] for row in got.cases)


# --- random small logs ---------------------------------------------------------------------------

SEEDS = range(20261229, 20261229 + 150)


def random_log(seed: int) -> list[Event]:
    """A few cases of at most six events, on a clock of a few minutes, so that instants are
    shared; with missing resources, repeated activities, events that are not steps, and
    attributes that change, are absent or have no text."""
    source = random.Random(seed)  # noqa: S311 - repeatable, not a secret
    rows: list[tuple[str, str, str | None, int, str | None, dict[str, str | None]]] = []
    for case in range(source.randint(1, 5)):
        minutes = source.randint(1, 5)
        for _ in range(source.randint(1, 6)):
            attributes: dict[str, str | None] = {}
            priority = source.choice(("P1", "P1", "P1", "P2", "absent", "list"))
            if priority != "absent":
                attributes["priority"] = None if priority == "list" else priority
            if source.random() < 0.8:
                attributes["category"] = source.choice(("network", "network", "access"))
            rows.append(
                (
                    f"C{case}",
                    source.choice(("Open", "Work", "Close")),
                    source.choice(("complete", "complete", "complete", None, "start", "suspend")),
                    source.randrange(minutes) * _MINUTE,
                    source.choice(("Cedar", "Amber", "Birch", None)),
                    attributes,
                )
            )
    source.shuffle(rows)  # the records follow no order of time
    return [
        Event(case_id, activity, lifecycle, time_us, record, resource, attributes)
        for record, (case_id, activity, lifecycle, time_us, resource, attributes) in enumerate(
            rows, 1
        )
    ]


#: The last rule writes its conditions in the other order than the canonical document has them.
RANDOM_RULES = (
    rule_document({}, "Open", "Close", 120),
    rule_document({"priority": ["P1"]}, "Open", "Close", 60),
    rule_document({"priority": ["P2", "P1"], "category": ["network"]}, "Open", "Close", 120),
)


def test_the_bounds_hold_every_order_of_the_random_logs() -> None:
    for seed in SEEDS:
        assert_bounds_hold_every_order(analyse(random_log(seed)))


def test_the_random_logs_reach_every_class_and_verdict() -> None:
    """Without this, an agreement on the random logs could be an agreement about nothing."""
    classes: set[str] = set()
    returns: set[str | None] = set()
    verdicts: set[tuple[str, str | None]] = set()
    marks: set[tuple[str, bool, bool]] = set()
    for seed in SEEDS:
        events = random_log(seed)
        for case in analyse(events).cases:
            classes.update(pair["class"] for pair in case["neighbouring"])
            returns.add(case["returns"])
        for body in RANDOM_RULES:
            for row in evaluate(events, rule_of(body)).cases:
                verdicts.add((row["verdict"], row["detail"]))
                marks.add((row["verdict"], row["end_at_start_instant"], row["attribute_changed"]))

    assert classes == {
        "handover",
        "same_resource",
        "resource_not_recorded",
        "order_not_recorded",
    }
    assert returns == {"returns", "order_not_recorded", "none", "no_resource", None}
    assert verdicts == {
        ("no_start", None),
        ("met", None),
        ("breached", "end_recorded"),
        ("breached", "end_not_recorded"),
        ("open", None),
        ("undetermined", "order"),
        ("undetermined", "attribute"),
        ("not_applicable", "other_value"),
        ("not_applicable", "attribute_not_recorded"),
    }
    assert ("undetermined", True, False) in marks
    assert ("not_applicable", True, False) in marks
    assert ("not_applicable", False, True) in marks
    assert ("met", False, True) in marks
