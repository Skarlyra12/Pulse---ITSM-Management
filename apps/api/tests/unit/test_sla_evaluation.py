"""The evaluation of an SLA rule against the hand-written fixtures, its determinism and its
invariants (ADR-0049, ADR-0050).

Expected values are worked out by hand from the records: those of the fixtures by their author,
those written here in the comment beside them. The typed values of two fixtures reach the engine
as the text forms that their author states: the engine receives text, and reading the types is
for the import and the read of events.
"""

import csv
import json
import random
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from pulse.modules.organization.engine import (
    SLA_CASE_SCHEMA,
    Evaluation,
    EvaluationTotals,
    Rule,
    RuleLimits,
    evaluate,
    evaluation_violations,
    read_rule,
)
from pulse.modules.organization.engine import events as events_module

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FIXTURES = SYNTHETIC / "sla-fixtures"
START = datetime(2026, 4, 6, 9, 0, tzinfo=UTC)
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
LIMITS = RuleLimits(max_bytes=16_384, max_field_length=4_096)

LOGS = [
    "applicability",
    "changes",
    "changes-unmarked",
    "conditions",
    "end-at-start-instant",
    "limit-boundary",
    "no-end",
    "starts",
    "tiny",
    "typed-numbers",
    "typed-other",
]


@dataclass(frozen=True)
class Event:
    """One event; its source position is its place in the list. ``attributes`` holds what the
    event records: a text, or ``None`` for a list or an object, which has no text."""

    case: str
    activity: str
    at: datetime
    lifecycle: str | None = None
    attributes: dict[str, str | None] = field(default_factory=dict)


def frame(events: list[Event], rule: Rule) -> pl.DataFrame:
    """The events with the columns that the engine's interface names."""
    rows: list[dict[str, Any]] = []
    for position, event in enumerate(events, start=1):
        row: dict[str, Any] = {
            "case_id": event.case,
            "activity": event.activity,
            "lifecycle": event.lifecycle,
            "timestamp": event.at,
            "source_sequence": position,
        }
        for index, condition in enumerate(rule.conditions):
            row[f"value_{index}"] = event.attributes.get(condition.attribute)
            row[f"recorded_{index}"] = condition.attribute in event.attributes
        rows.append(row)
    schema: dict[str, Any] = {
        "case_id": pl.String,
        "activity": pl.String,
        "lifecycle": pl.String,
        "timestamp": pl.Datetime("us", "UTC"),
        "source_sequence": pl.Int64,
    }
    for index in range(len(rule.conditions)):
        schema |= {f"value_{index}": pl.String, f"recorded_{index}": pl.Boolean}
    return pl.DataFrame(rows, schema=schema)


def nothing() -> None:
    """No lease to renew."""


def checked(events: list[Event], rule: Rule) -> Evaluation:
    """The evaluation, after its invariants held, also against the events' own counts."""
    evaluation = evaluate(frame(events, rule), rule, nothing)
    cases = len({event.case for event in events})
    assert evaluation_violations(evaluation, events=len(events), cases=cases) == []
    return evaluation


def instant(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


def micros(at: datetime) -> int:
    return (at - EPOCH) // timedelta(microseconds=1)


def expected_of(name: str) -> dict[str, Any]:
    text = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = json.loads(text)
    return expected


def without_reason(expected: dict[str, Any]) -> dict[str, Any]:
    """An expectation without the ``why`` that its author wrote beside its values."""
    return {name: value for name, value in expected.items() if name != "why"}


def read_csv(path: Path) -> list[Event]:
    """A CSV log. An empty cell is an attribute that the event does not record."""
    with path.open(newline="", encoding="utf-8") as handle:
        return [
            Event(
                row["case_id"],
                row["activity"],
                instant(row["timestamp"]),
                row["lifecycle"] or None,
                {name: row[name] for name in ("priority", "category") if row[name]},
            )
            for row in csv.DictReader(handle)
        ]


def read_typed(path: Path, text_forms: list[dict[str, Any]]) -> list[Event]:
    """A JSON log, whose values are those that the expectation states, never the file's own."""
    stated: dict[int, dict[str, str | None]] = {
        form["record"]: {"priority": form["text_form"]} for form in text_forms if form["recorded"]
    }
    return [
        Event(
            row["case_id"],
            row["activity"],
            instant(row["timestamp"]),
            row["lifecycle"],
            stated.get(record, {}),
        )
        for record, row in enumerate(json.loads(path.read_text(encoding="utf-8")), start=1)
    ]


def fixture_events(name: str) -> list[Event]:
    expected = expected_of(name)
    path = FIXTURES / name / expected["events_file"]
    if path.suffix == ".json":
        return read_typed(path, expected["text_forms"])
    return read_csv(path)


def rule_of(name: str, file: str) -> Rule:
    return read_rule((FIXTURES / name / file).read_bytes(), LIMITS)


def evaluations() -> list[tuple[str, str]]:
    return [
        (name, evaluation["rule_file"])
        for name in LOGS
        for evaluation in expected_of(name)["evaluations"]
    ]


# --- the hand-written fixtures -------------------------------------------------------------


def test_every_fixture_is_read_by_the_tests_below() -> None:
    folders = sorted(folder.name for folder in FIXTURES.iterdir() if folder.is_dir())

    assert [name for name in folders if name != "rules"] == LOGS
    for name, file in evaluations():
        assert (FIXTURES / name / file).is_file()
    read = {file for name, file in evaluations() if name == "tiny"}
    assert read == {path.name for path in (FIXTURES / "tiny").glob("rule*.json")}


@pytest.mark.parametrize("name", ["typed-numbers", "typed-other"])
def test_the_stated_text_forms_name_the_events_that_record_the_attribute(name: str) -> None:
    rows = json.loads((FIXTURES / name / "events.json").read_text(encoding="utf-8"))
    recording = {record for record, row in enumerate(rows, 1) if row.get("priority") is not None}

    assert recording == {
        form["record"] for form in expected_of(name)["text_forms"] if form["recorded"]
    }


@pytest.mark.parametrize(("name", "file"), evaluations())
def test_a_fixture_has_its_expected_evaluation(name: str, file: str) -> None:
    events, rule = fixture_events(name), rule_of(name, file)
    (expected,) = [one for one in expected_of(name)["evaluations"] if one["rule_file"] == file]
    evaluation = checked(events, rule)
    totals = evaluation.totals

    assert asdict(totals) == without_reason(expected["totals"])
    assert without_reason(expected["groups"]) == {
        "no_start": totals.no_start,
        "does_not_apply": totals.not_applicable,
        "applicability_not_recorded": totals.undetermined_attribute,
        "applies": totals.applicable,
    }
    assert without_reason(expected["compliance"]) == {
        "met": totals.met,
        "decided": totals.decided,
        "applicable": totals.applicable,
        "at_least": totals.met,
        "at_most": totals.met_at_most,
        "may_belong": totals.undetermined_attribute,
    }
    rows = evaluation.cases.to_dicts()
    instants = {
        row["case_id"]: (row.pop("start_us"), row.pop("end_us"))  # these follow from the records
        for row in rows
    }
    assert rows == [without_reason(case) for case in expected["cases"]]
    for row in rows:
        assert instants[row["case_id"]] == tuple(
            None if record is None else micros(events[record - 1].at)
            for record in (row["start_record"], row["end_record"])
        )


@pytest.mark.parametrize(
    ("unit", "met", "breached", "undetermined"), [("second", 3, 3, 0), ("day", 0, 0, 6)]
)
def test_the_committed_log_has_the_measured_counts(
    unit: str, met: int, breached: int, undetermined: int
) -> None:
    # ADR-0049: "P1 resolved within 4 hours" applies to 6 of 100 ITSM cases, 93 record another
    # priority and 1 none. With dates only, a start and an end share an instant in all 6.
    events = read_csv(SYNTHETIC / "itsm-small" / "events.csv")
    if unit == "day":
        events = dates_only(events)
    totals = checked(events, rule_of("tiny", "rule-p1-within-4h.json")).totals

    assert (totals.cases, totals.applicable) == (100, 6)
    assert (totals.not_applicable_other_value, totals.not_applicable_not_recorded) == (93, 1)
    assert (totals.met, totals.breached, totals.undetermined_order) == (met, breached, undetermined)


# --- no order that the log does not record -------------------------------------------------


def dates_only(events: list[Event]) -> list[Event]:
    return [
        replace(event, at=event.at.replace(hour=0, minute=0, second=0, microsecond=0))
        for event in events
    ]


def rewritten(events: list[Event], seed: int) -> list[Event]:
    """The same log with another order of the events inside every instant of a case."""
    places: dict[tuple[str, datetime], list[int]] = {}
    for place, event in enumerate(events):
        places.setdefault((event.case, event.at), []).append(place)
    source = random.Random(seed)  # noqa: S311 - repeatable, not a secret
    changed = list(events)
    for held in places.values():
        others = held[::-1] if seed == 0 else source.sample(held, len(held))
        for place, other in zip(held, others, strict=True):
            changed[place] = events[other]
    return changed


RECORDS = ["start_record", "end_record", "last_record"]


@pytest.mark.parametrize("seed", [0, 1, 2])
@pytest.mark.parametrize(("name", "file"), evaluations())
def test_the_order_written_inside_an_instant_changes_nothing_but_records(
    name: str, file: str, seed: int
) -> None:
    events, rule = fixture_events(name), rule_of(name, file)
    before, after = checked(events, rule), checked(rewritten(events, seed), rule)

    assert after.totals == before.totals
    assert after.cases.drop(RECORDS).equals(before.cases.drop(RECORDS))


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_the_order_written_inside_a_day_changes_nothing_but_records(seed: int) -> None:
    events = dates_only(read_csv(SYNTHETIC / "itsm-small" / "events.csv"))
    rule = rule_of("tiny", "rule-p1-within-4h.json")
    assert rewritten(events, seed) != events
    before, after = checked(events, rule), checked(rewritten(events, seed), rule)

    assert after.totals == before.totals
    assert after.cases.drop(RECORDS).equals(before.cases.drop(RECORDS))


# --- determinism ---------------------------------------------------------------------------


@pytest.mark.parametrize(("name", "file"), evaluations())
def test_the_order_of_the_input_rows_does_not_matter(name: str, file: str) -> None:
    rule = rule_of(name, file)
    events = frame(fixture_events(name), rule)
    wanted = evaluate(events, rule, nothing).checksum()

    for seed in (1, 2, 3):
        shuffled = events.sample(fraction=1.0, shuffle=True, seed=seed)
        assert evaluate(shuffled, rule, nothing).checksum() == wanted


def tiny() -> Evaluation:
    return checked(fixture_events("tiny"), rule_of("tiny", "rule-all-within-3h.json"))


def test_the_checksum_covers_what_the_data_model_names() -> None:
    evaluation = tiny()
    canonical = evaluation.canonical()

    assert list(canonical.pop("tables")) == ["sla_case"]
    assert canonical == {
        "algorithm": "sla",
        "algorithm_version": "1.0.0",
        "schema_version": 1,
        "config": {
            "applies": "attributes_of_the_start",
            "clock": "wall_clock_utc",
            "end": "first_after_start",
            "open": "events_of_the_case",
            "orders": "all_admissible_orders",
            "start": "first",
            "steps": "completed_activities",
        },
        "rule_checksum": rule_of("tiny", "rule-all-within-3h.json").checksum,
        **asdict(evaluation.totals),
    }
    for changed in (
        cells(0, end_record=5)(evaluation),
        total(events=25)(evaluation),
        replace(evaluation, rule_checksum="0" * 64),
    ):
        assert changed.checksum() != evaluation.checksum()


def test_the_checksum_of_itsm_tiny() -> None:
    # The SHA-256, taken with shasum, of the canonical bytes that were written by hand from the
    # rows and totals of the fixture's expectations and the rules of ADR-0050 and ADR-0040. It
    # changes only with the algorithm version or the schema version.
    pinned = "620d58e9109d66647720a8ebd94a19f3e97da774f913f387b0912856a5599432"

    assert tiny().checksum() == pinned


def test_a_log_without_events_has_an_empty_evaluation() -> None:
    evaluation = checked([], rule_of("conditions", "rule.json"))

    assert set(asdict(evaluation.totals).values()) == {0}
    assert evaluation.cases.is_empty()
    assert dict(evaluation.cases.schema) == SLA_CASE_SCHEMA


def test_the_table_has_the_columns_of_the_data_model() -> None:
    assert dict(tiny().cases.schema) == SLA_CASE_SCHEMA


def test_a_missing_column_is_named_and_no_attribute_is() -> None:
    rule = rule_of("conditions", "rule.json")

    with pytest.raises(ValueError, match=r"^missing event columns: value_1, recorded_1$"):
        evaluate(frame([], rule).drop("value_1", "recorded_1"), rule, nothing)


def test_progress_is_called_for_every_part_of_the_events(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(events_module, "PROGRESS_EVERY", 5)
    rule = rule_of("tiny", "rule-all-within-3h.json")
    calls: list[None] = []

    evaluate(frame(fixture_events("tiny"), rule), rule, lambda: calls.append(None))

    assert len(calls) >= 24 / 5


# --- the invariants ------------------------------------------------------------------------

Corrupt = Callable[[Evaluation], Evaluation]

RULE = read_rule(
    b'{"format":"pulse-sla-rule","version":1,"name":"P1 within an hour",'
    b'"applies_to":[{"attribute":"priority","values":["P1"]}],'
    b'"start":{"activity":"A"},"end":{"activity":"B"},"within_seconds":3600}',
    LIMITS,
)


def event(
    case: str, activity: str, minute: int, priority: str | None = None, *, step: bool = True
) -> Event:
    at = START + timedelta(minutes=minute)
    attributes: dict[str, str | None] = {} if priority is None else {"priority": priority}
    return Event(case, activity, at, "complete" if step else "start", attributes)


def rich() -> Evaluation:
    """Each of the nine outcomes once, and a change on both sides."""
    return checked(
        [
            event("E1", "A", 0, "P1"),
            event("E1", "B", 30, "P2"),
            event("E2", "A", 0, "P1"),
            event("E2", "B", 90),
            event("E3", "A", 0, "P1"),
            event("E3", "X", 90),
            event("E4", "A", 0, "P1"),
            event("E4", "X", 10, step=False),
            event("E5", "A", 0, "P1"),
            event("E5", "B", 0),
            event("E6", "A", 0, "P1"),
            event("E6", "A", 0, "P2"),
            event("E7", "A", 0, "P3"),
            event("E7", "X", 10, "P1"),
            event("E8", "A", 0),
            event("E9", "B", 0),
        ],
        RULE,
    )


def test_the_corrupted_evaluation_is_the_one_described() -> None:
    evaluation = rich()

    assert evaluation.totals == EvaluationTotals(16, 15, 9, *[1] * 11)
    rows = evaluation.cases.select("verdict", "detail", "start_record", "end_record", "last_record")
    assert rows.rows() == [
        ("met", None, 1, 2, None),
        ("breached", "end_recorded", 3, 4, None),
        ("breached", "end_not_recorded", 5, None, 6),
        ("open", None, 7, None, None),
        ("undetermined", "order", 9, None, None),
        ("undetermined", "attribute", 11, None, None),
        ("not_applicable", "other_value", 13, None, None),
        ("not_applicable", "attribute_not_recorded", 15, None, None),
        ("no_start", None, None, None, None),
    ]


def cells(row: int, **values: object) -> Corrupt:
    """Other values in one row of the cases."""

    def corrupt(evaluation: Evaluation) -> Evaluation:
        rows = evaluation.cases.to_dicts()
        assert any(rows[row][column] != value for column, value in values.items())
        rows[row] |= values
        return replace(evaluation, cases=pl.DataFrame(rows, schema=evaluation.cases.schema))

    return corrupt


def total(**values: int) -> Corrupt:
    def corrupt(evaluation: Evaluation) -> Evaluation:
        return replace(evaluation, totals=replace(evaluation.totals, **values))

    return corrupt


def turned(evaluation: Evaluation) -> Evaluation:
    return replace(evaluation, cases=evaluation.cases.reverse())


CORRUPTIONS: list[tuple[Corrupt, str]] = [
    (total(met=2), "cases of the four groups"),
    (total(steps=17), "more steps than events"),
    (total(changed_applicable=6), "more changed cases than cases on a side"),
    (total(changed_not_applicable=3), "more changed cases than cases on a side"),
    (turned, "cases repeated or out of byte order"),
    (cells(0, verdict="late"), "cases without a verdict of the record"),
    (cells(3, detail="order"), "cases without a verdict of the record"),
    (cells(8, start_record=1), "cases whose start does not agree with their verdict"),
    (cells(3, start_us=None), "cases whose start does not agree with their verdict"),
    (cells(0, end_record=None), "cases whose end does not agree with their verdict"),
    (cells(0, elapsed_us=1), "cases whose elapsed time is not the end less the start"),
    (
        cells(1, end_us=micros(START) + 1, elapsed_us=1),
        "cases whose elapsed time contradicts their verdict",
    ),
    (cells(2, last_record=None), "cases whose last record does not agree with their verdict"),
    (cells(3, last_record=8), "cases whose last record does not agree with their verdict"),
    (
        cells(3, end_at_start_instant=True),
        "cases whose end at the start's instant contradicts their verdict",
    ),
    (
        cells(4, end_at_start_instant=False),
        "cases whose end at the start's instant contradicts their verdict",
    ),
    (cells(8, attribute_changed=True), "cases that carry the mark of a change without a side"),
    (cells(5, attribute_changed=True), "cases that carry the mark of a change without a side"),
]


@pytest.mark.parametrize(("corrupt", "line"), CORRUPTIONS)
def test_each_invariant_catches_the_corruption_it_guards(corrupt: Corrupt, line: str) -> None:
    lines = evaluation_violations(corrupt(rich()), events=16, cases=9)

    assert any(line in found for found in lines), lines


COUNTED = [one.name for one in fields(EvaluationTotals) if one.name not in ("events", "steps")]


@pytest.mark.parametrize("name", COUNTED)
def test_every_total_is_held_against_its_rows(name: str) -> None:
    evaluation = rich()
    more = getattr(evaluation.totals, name) + 1
    lines = evaluation_violations(total(**{name: more})(evaluation), events=16, cases=9)

    assert any(found.startswith(f"total {name}:") for found in lines), lines


def test_an_evaluation_is_held_against_the_counts_of_its_dataset() -> None:
    assert evaluation_violations(rich(), events=17, cases=10) == [
        "events of the dataset: 16 stated, 17 counted",
        "cases of the dataset: 9 stated, 10 counted",
    ]


def test_no_line_of_a_violation_holds_a_value_of_the_log() -> None:
    evaluation = cells(0, case_id="E9", verdict="late", elapsed_us=1)(rich())
    lines = evaluation_violations(evaluation, events=17, cases=10)

    assert lines
    assert not any(value in line for line in lines for value in ("E9", "late", "P1", "priority"))
