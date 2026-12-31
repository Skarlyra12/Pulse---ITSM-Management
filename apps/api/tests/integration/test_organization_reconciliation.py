"""Every figure of a stored analysis and evaluation, reconciled through the API (Phase 07, T6;
AC-2, AC-6, AC-7).

Three things are held against each other, and all of them are read through the API: a figure, the
list that the data model's section 4 says it opens, and the events of the dataset. The reference of
this task (``organization_reference``, written from the records before the engine was opened) says
what each row of each list has to be for those events.

At the end stand three things that the tests of the computations leave open: the bound on the pairs
summed over the cases through the job, the timeout of the reads of the SLA rules, and every read of
the module in demo mode.

The counts of a resource are recorded steps and cases: no measure of productivity, utilisation or
individual performance, and a return is by itself neither rework nor inefficiency.
"""

import csv
import json
import sys
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text
from test_conformance_models import PROBLEM
from test_discovery import SYNTHETIC, import_dataset  # noqa: F401  # a fixture
from test_ingestion_api import MAPPING
from test_organization import (
    ANALYSES,
    CASES,
    EVENTS,
    HANDOVERS,
    JOB,
    PAIRS,
    RESOURCES,
    RESULT,
    Env,
    analysed,
    environment,
    get,
    imported,
    of_fixture,
    pages,
    requested,
    run,
    stored_count,
)
from test_sla import CASES as SLA_CASES
from test_sla import RESULTS as SLA_RESULT
from test_sla import evaluated
from test_sla import of_fixture as sla_fixture
from test_sla_rules import DATASET_SLA, RULE, RULES, TINY_RULES, imported_rule

from pulse.config import Mode, Settings
from pulse.leasing import Outcome
from pulse.modules.organization.pipeline import FAILURE_TEXTS

sys.path.append(str(Path(__file__).parents[1] / "unit"))  # where the reference lives

from organization_reference import (
    Event,
    analyse,
    evaluate,
    is_step,
    microseconds,
    rule_of,
    text_form,
)

pytestmark = pytest.mark.integration

Import = Callable[..., uuid.UUID]

RECORD_MEMBERS = ("start_record", "end_record", "last_record")
# What names a result or the file that it was computed from: not a count.
IDENTITY = ("id", "dataset_id", "created_at", "dataset_fingerprint", "checksum")


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


def rule_body(
    name: str, conditions: dict[str, list[str]], start: str, end: str, within: int
) -> bytes:
    document = {
        "format": "pulse-sla-rule",
        "version": 1,
        "name": name,
        "applies_to": [{"attribute": a, "values": v} for a, v in conditions.items()],
        "start": {"activity": start},
        "end": {"activity": end},
        "within_seconds": within,
    }
    return json.dumps(document).encode()


@dataclass(frozen=True)
class Log:
    """One dataset and the rules it is evaluated under."""

    load: Callable[[Import], uuid.UUID]
    rules: list[bytes]


def tiny_rules() -> list[bytes]:
    return [path.read_bytes() for path in sorted(TINY_RULES.glob("rule-*.json"))]


LOGS: dict[str, Log] = {
    "itsm-tiny": Log(
        lambda load: load(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING), tiny_rules()
    ),
    "itsm-small": Log(
        lambda load: imported(load, "itsm-small"),
        [rule_body("P1", {"priority": ["P1"]}, "Register incident", "Resolve", 14_400)],
    ),
    "o2c-small": Log(
        lambda load: imported(load, "o2c-small"),
        [rule_body("Paid", {}, "Create order", "Receive payment", 2_592_000)],
    ),
    "onboarding-small": Log(
        lambda load: imported(load, "onboarding-small"),
        [
            rule_body(
                "Engineering",
                {"department": ["Engineering"]},
                "Sign contract",
                "First working day",
                604_800,
            )
        ],
    ),
    # Two fixtures with shared instants. In the second, two starts of one case differ.
    "one-instant": Log(
        lambda load: of_fixture(load, "one-instant"),
        [rule_body("Ten minutes", {}, "Log", "Fix", 600)],
    ),
    "applicability": Log(
        lambda load: sla_fixture(load, "applicability"),
        [(SYNTHETIC / "sla-fixtures" / "applicability" / "rule.json").read_bytes()],
    ),
}


def events_of(env: Env, dataset: uuid.UUID) -> list[Event]:
    """The events of a dataset as the API sends them, in the reference's form."""
    return [
        Event(
            case_id=row["case_id"],
            activity=row["activity"],
            lifecycle=row["lifecycle"],
            time_us=microseconds(row["timestamp"]),
            record=row["source_sequence"],
            resource=row["resource"],
            attributes={k: text_form(v) for k, v in (row["attributes"] or {}).items()},
        )
        for row in pages(env, EVENTS, {"limit": 500}, dataset_id=dataset)
    ]


def numbered(refs: list[dict[str, Any]]) -> list[tuple[int, str]]:
    return [(ref["number"], ref["label"]) for ref in refs]


# --- the organisational analysis -------------------------------------------------------------


def expect_rows(
    env: Env, result: dict[str, Any], events: list[Event]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[Any]]:
    """Every total and every row of an analysis, against what the reference gives for the events.
    Returns the resources, pairs, cases and handovers as the API lists them."""
    expected = analyse(events)
    totals = expected.totals
    names = {row["number"]: row["name"] for row in expected.resources}

    def refs(numbers: list[int]) -> list[tuple[int, str]]:
        return [(number, names[number]) for number in numbers]

    for member in (
        "events",
        "steps",
        "attributed_steps",
        "cases",
        "cases_without_steps",
        "cases_with_other_events",
        "cases_without_resource",
        "cases_with_unattributed_step",
        "resources",
        "pairs",
        "handover_pairs",
    ):
        assert result[member] == totals[member], member
    assert {o["lifecycle"]: o["events"] for o in result["other_events"]} == totals["other_events"]
    for member, cases_member in (
        ("handovers", "cases_with_handover"),
        ("same_resource", "cases_with_same_resource"),
        ("resource_not_recorded", "cases_with_resource_not_recorded"),
        ("order_not_recorded", "cases_with_order_not_recorded"),
    ):
        figure = result["neighbouring"][member]
        assert (figure["pairs"], figure["cases"]) == (totals[member], totals[cases_member])
    assert result["returns"] == {
        "returning": totals["cases_returning"],
        "order_not_recorded": totals["cases_return_order_not_recorded"],
        "none": totals["cases_not_returning"],
        "no_resource": totals["cases_without_resource"],
    }

    of = result["id"]
    resources = pages(env, RESOURCES, result_id=of)
    assert [
        {"number": r["resource"]["number"], "name": r["resource"]["label"]}
        | {k: v for k, v in r.items() if k != "resource"}
        for r in resources
    ] == sorted(expected.resources, key=lambda r: (-r["steps"], r["number"]))

    pairs = pages(env, PAIRS, result_id=of)
    assert [
        (numbered([p["a"], p["b"]]), p["handovers_ab"], p["handovers_ba"], p["cases"])
        for p in pairs
    ] == [
        (refs([p["a"], p["b"]]), p["handovers_ab"], p["handovers_ba"], p["cases"])
        for p in sorted(
            expected.pairs, key=lambda p: (-p["handovers"], -p["cases"], p["a"], p["b"])
        )
    ]

    cases = pages(env, CASES, result_id=of)
    plain = (
        "case_id",
        "steps",
        "attributed_steps",
        "other_events",
        "handovers",
        "same_resource",
        "resource_not_recorded",
        "order_not_recorded",
        "returns",
    )
    assert [
        (
            {k: case[k] for k in plain},
            (case["resources"], numbered(case["first_resources"])),
            *[
                (case[k]["count"], numbered(case[k]["first_resources"]))
                for k in ("returned_to", "may_return_to")
            ],
        )
        for case in cases
    ] == [
        (
            {k: case[k] for k in plain},
            (len(case["resources"]), refs(case["resources"][:10])),
            *[(len(case[k]), refs(case[k][:10])) for k in ("returned_to", "may_return_to")],
        )
        for case in expected.cases
    ]

    handovers: list[dict[str, Any]] = []
    for case in cases:
        handovers += pages(env, HANDOVERS, {"case_id": case["case_id"]}, result_id=of)
    assert [
        (h["case_id"], h["place"], numbered([h["from"], h["to"]]), h["from_record"], h["to_record"])
        for h in handovers
    ] == [
        (
            h["case_id"],
            h["place"],
            refs([h["from_number"], h["to_number"]]),
            h["from_record"],
            h["to_record"],
        )
        for h in expected.handovers
    ]
    return resources, pairs, cases, handovers


def handovers_name_their_events(handovers: list[dict[str, Any]], events: list[Event]) -> None:
    """A handover names two steps of its case by their records, each with the resource that the
    API says, with no step of the case between them in time; its place is that of the first."""
    by_record = {event.record: event for event in events}
    for row in handovers:
        first, second = by_record[row["from_record"]], by_record[row["to_record"]]
        steps = [e for e in events if e.case_id == row["case_id"] and is_step(e)]
        assert (first.case_id, second.case_id) == (row["case_id"], row["case_id"])
        assert is_step(first)
        assert is_step(second)
        assert (first.resource, second.resource) == (row["from"]["label"], row["to"]["label"])
        assert first.time_us < second.time_us
        assert not [e for e in steps if first.time_us < e.time_us < second.time_us]
        assert row["place"] == sum(e.time_us <= first.time_us for e in steps)


def figures_open_their_lists(
    env: Env,
    result: dict[str, Any],
    resources: list[dict[str, Any]],
    pairs: list[dict[str, Any]],
    events: list[Event],
) -> None:
    """The data model's section 4, figure by figure: a count of cases, handovers or resources has
    a list of that length; a count of steps, events or pairs of a class is the sum over the rows
    of its list of cases."""
    of = result["id"]

    def cases(**narrowing: Any) -> list[dict[str, Any]]:
        return pages(env, CASES, narrowing, result_id=of)

    every = cases()
    assert len(every) == result["cases"]
    assert len(cases(returns="without_steps")) == result["cases_without_steps"]
    assert sum(row["steps"] for row in every) == result["steps"]
    assert sum(row["attributed_steps"] for row in every) == result["attributed_steps"]

    unattributed = cases(unattributed_step=True)
    assert len(unattributed) == result["cases_with_unattributed_step"]
    assert sum(row["steps"] - row["attributed_steps"] for row in unattributed) == (
        result["steps"] - result["attributed_steps"]
    )
    others = cases(other_events=True)
    assert len(others) == result["cases_with_other_events"]
    assert sum(row["other_events"] for row in others) == sum(
        row["events"] for row in result["other_events"]
    )

    neighbouring = result["neighbouring"]
    classes = ("handover", "same_resource", "resource_not_recorded", "order_not_recorded")
    for pair_class in classes:
        member = "handovers" if pair_class == "handover" else pair_class
        listed = cases(pair_class=pair_class)
        assert len(listed) == neighbouring[member]["cases"], pair_class
        assert sum(row[member] for row in listed) == neighbouring[member]["pairs"], pair_class
    handed = neighbouring["handovers"]["pairs"]
    assert neighbouring["pairs"] == sum(
        neighbouring[member]["pairs"] for member in ("handovers", *classes[1:])
    )
    assert neighbouring["at_least"] == handed
    assert neighbouring["at_most"] == handed + neighbouring["order_not_recorded"]["pairs"]
    for value, member in (
        ("returns", "returning"),
        ("order_not_recorded", "order_not_recorded"),
        ("none", "none"),
        ("no_resource", "no_resource"),
    ):
        assert len(cases(returns=value)) == result["returns"][member], value

    assert len(resources) == result["resources"]
    assert sum(row["steps"] for row in resources) == result["attributed_steps"]
    for row in resources:
        number, label = row["resource"]["number"], row["resource"]["label"]
        own = cases(resource=number)
        assert len(own) == row["cases"]
        # The one figure whose list does not add up to it: the steps of one resource are counted
        # in the events of its cases, by the label that the API sends.
        listed_cases = {case["case_id"] for case in own}
        assert row["steps"] == sum(
            e.case_id in listed_cases and is_step(e) and e.resource == label for e in events
        )
        given = pages(env, HANDOVERS, {"from": number}, result_id=of)
        received = pages(env, HANDOVERS, {"to": number}, result_id=of)
        assert (len(given), len(received)) == (row["handovers_out"], row["handovers_in"])
        assert len(cases(returned_to=number)) == row["cases_returned_to"]
        assert len(cases(may_return_to=number)) == row["cases_may_return_to"]
        assert pages(env, RESOURCES, {"number": number}, result_id=of) == [row]
        assert len(pages(env, PAIRS, {"resource": number}, result_id=of)) == row["partners"]

    assert len(pairs) == result["pairs"]
    assert sum(row["handovers_ab"] + row["handovers_ba"] for row in pairs) == handed
    assert result["handover_pairs"] == sum(
        (row["handovers_ab"] > 0) + (row["handovers_ba"] > 0) for row in pairs
    )
    for row in pairs:
        a, b = row["a"]["number"], row["b"]["number"]
        there = pages(env, HANDOVERS, {"from": a, "to": b}, result_id=of)
        back = pages(env, HANDOVERS, {"from": b, "to": a}, result_id=of)
        assert (len(there), len(back)) == (row["handovers_ab"], row["handovers_ba"])
        assert len(cases(resource=a, **{"with": b})) == row["cases"]


def reconcile_analysis(
    env: Env, dataset: uuid.UUID, result: dict[str, Any], events: list[Event]
) -> None:
    resources, pairs, _cases, handovers = expect_rows(env, result, events)
    handovers_name_their_events(handovers, events)
    figures_open_their_lists(env, result, resources, pairs, events)
    # What the page of the dataset shows of the analysis is what its result says.
    (summary,) = pages(env, ANALYSES, dataset_id=dataset)
    for member in ("resources", "handovers", "order_not_recorded", "cases", "cases_returning"):
        assert summary[member] == {
            "handovers": result["neighbouring"]["handovers"]["pairs"],
            "order_not_recorded": result["neighbouring"]["order_not_recorded"]["pairs"],
            "cases_returning": result["returns"]["returning"],
        }.get(member, result.get(member)), member
    assert summary["cases_with_steps"] == result["cases"] - result["cases_without_steps"]


# --- the SLA evaluation ------------------------------------------------------------------------


def reconcile_evaluation(
    env: Env, result: dict[str, Any], events: list[Event], body: bytes
) -> list[dict[str, Any]]:
    rule = rule_of(body)
    expected = evaluate(events, rule)
    totals = expected.totals
    of = result["id"]

    def cases(**narrowing: Any) -> list[dict[str, Any]]:
        return pages(env, SLA_CASES, narrowing, result_id=of)

    every = cases()
    assert [
        {
            **{k: v for k, v in row.items() if k not in ("started_at", "ended_at")},
            "start_us": None if row["started_at"] is None else microseconds(row["started_at"]),
            "end_us": None if row["ended_at"] is None else microseconds(row["ended_at"]),
        }
        for row in every
    ] == expected.cases

    for member in ("events", "steps", "cases", "no_start", "met", "open"):
        assert result[member] == totals[member], member
    assert result["not_applicable"] == {
        "other_value": totals["not_applicable_other_value"],
        "attribute_not_recorded": totals["not_applicable_not_recorded"],
    }
    assert result["breached_by"] == {
        "end_recorded": totals["breached_end_recorded"],
        "end_not_recorded": totals["breached_end_not_recorded"],
    }
    assert result["undetermined_order"] == totals["undetermined_order"]
    assert result["undetermined_attribute"] == totals["undetermined_attribute"]
    assert result["changed"] == {
        "applicable": totals["changed_applicable"],
        "not_applicable": totals["changed_not_applicable"],
    }

    # Every figure opens a list of its length.
    assert len(every) == result["cases"]
    assert len(cases(verdict="no_start")) == result["no_start"]
    for detail, count in result["not_applicable"].items():
        assert len(cases(verdict="not_applicable", detail=detail)) == count, detail
    for detail, count in result["breached_by"].items():
        assert len(cases(verdict="breached", detail=detail)) == count, detail
    breached = sum(result["breached_by"].values())
    assert result["breached"] == breached
    assert result["breached_end_not_recorded"] == result["breached_by"]["end_not_recorded"]
    assert len(cases(verdict="met")) == result["met"]
    assert len(cases(verdict="open")) == result["open"]
    assert len(cases(verdict="undetermined", detail="order")) == result["undetermined_order"]
    applicable = result["met"] + breached + result["open"] + result["undetermined_order"]
    assert result["applicable"] == applicable
    assert len(cases(applies="yes")) == applicable
    assert len(cases(applies="not_recorded")) == result["undetermined_attribute"]
    assert len(cases(applies="yes", attribute_changed=True)) == result["changed"]["applicable"]
    assert len(cases(applies="no", attribute_changed=True)) == result["changed"]["not_applicable"]

    # The four groups share no case and hold every one.
    groups = [
        [row["case_id"] for row in cases(**narrowing)]
        for narrowing in (
            {"verdict": "no_start"},
            {"applies": "no"},
            {"applies": "not_recorded"},
            {"applies": "yes"},
        )
    ]
    listed = [case_id for group in groups for case_id in group]
    assert sorted(listed) == sorted(row["case_id"] for row in every)
    assert len(listed) == len(set(listed))
    assert result["compliance"] == {
        "met": result["met"],
        "decided": result["met"] + breached,
        "applicable": applicable,
        "at_least": result["met"],
        "at_most": result["met"] + result["open"] + result["undetermined_order"],
        "may_belong": result["undetermined_attribute"],
    }

    # Every record that a case names is an event of that case, of the activity and time it says.
    by_record = {event.record: event for event in events}
    for row in every:
        own = [event for event in events if event.case_id == row["case_id"]]
        for member, activity, instant in (
            ("start_record", rule.start, "started_at"),
            ("end_record", rule.end, "ended_at"),
        ):
            if row[member] is not None:
                named = by_record[row[member]]
                assert (named.case_id, named.activity) == (row["case_id"], activity)
                assert is_step(named)
                assert named.time_us == microseconds(row[instant])
        if row["end_record"] is not None:
            assert row["elapsed_us"] == microseconds(row["ended_at"]) - microseconds(
                row["started_at"]
            )
        if row["last_record"] is not None:
            named = by_record[row["last_record"]]
            assert named.case_id == row["case_id"]
            assert named.time_us == max(event.time_us for event in own)
    return every


def summary_of(env: Env, dataset: uuid.UUID, result: dict[str, Any]) -> None:
    """What the page of the dataset shows of an evaluation is what its result says."""
    (summary,) = [
        item for item in pages(env, DATASET_SLA, dataset_id=dataset) if item["id"] == result["id"]
    ]
    for member in (
        "cases",
        "applicable",
        "met",
        "breached",
        "breached_end_not_recorded",
        "open",
        "undetermined_order",
        "undetermined_attribute",
    ):
        assert summary[member] == result[member], member


@pytest.mark.parametrize("name", LOGS)
def test_every_figure_opens_its_list_and_every_list_the_events_it_names(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    log = LOGS[name]
    dataset = log.load(import_dataset)
    events = events_of(env, dataset)

    analysis = analysed(env, dataset)
    reconcile_analysis(env, dataset, analysis, events)

    assert log.rules
    for body in log.rules:
        rule = imported_rule(env, body)
        result = evaluated(env, dataset, rule["id"])
        rows = reconcile_evaluation(env, result, events, body)
        summary_of(env, dataset, result)
        if name == "applicability":
            # AC-2: two starts that differ on the condition leave the case outside the rule's
            # cases, in neither end of the range.
            unrecorded = [row for row in rows if row["detail"] == "attribute"]
            assert [row["case_id"] for row in unrecorded] == ["A1", "A2"]
            of = result["id"]
            for side in ("yes", "no"):
                narrowed = pages(env, SLA_CASES, {"applies": side}, result_id=of)
                assert not {"A1", "A2"} & {row["case_id"] for row in narrowed}
            assert result["compliance"]["may_belong"] == 2
            assert result["compliance"]["applicable"] == 1


# --- the same log written in another order (AC-6) ----------------------------------------------


def two_orders(source: Path, folder: Path, hourly: bool) -> tuple[Path, Path]:
    """One log written twice: as it is, and with the events of each instant of a case in reverse
    order at the same positions. ``hourly`` cuts the times to the hour, so that events share one."""
    with source.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    if hourly:
        for row in rows:
            row["timestamp"] = row["timestamp"][:13] + ":00:00+00:00"
    instants: dict[tuple[str, str], list[int]] = {}
    for position, row in enumerate(rows):
        instants.setdefault((row["case_id"], row["timestamp"]), []).append(position)
    other = list(rows)
    for positions in instants.values():
        for position, taken in zip(positions, reversed(positions), strict=True):
            other[position] = rows[taken]
    assert other != rows, "the log has no two events at one instant to write in another order"

    written = []
    for name, content in (("as-written", rows), ("reordered", other)):
        path = folder / f"{name}.csv"
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(content)
        written.append(path)
    return written[0], written[1]


def without(row: dict[str, Any], members: tuple[str, ...]) -> dict[str, Any]:
    return {k: v for k, v in row.items() if k not in members}


@pytest.mark.parametrize(
    ("source", "hourly", "rule"),
    [
        (
            SYNTHETIC / "itsm-small" / "events.csv",
            True,
            rule_body("P1", {"priority": ["P1"]}, "Register incident", "Resolve", 14_400),
        ),
        (
            SYNTHETIC / "organization-fixtures" / "one-instant" / "events.csv",
            False,
            rule_body("Ten minutes", {}, "Log", "Fix", 600),
        ),
    ],
    ids=["itsm-small-by-the-hour", "one-instant"],
)
def test_another_order_of_the_events_of_one_instant_changes_records_only(
    source: Path,
    hourly: bool,
    rule: bytes,
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    rule_id = imported_rule(env, rule)["id"]
    found = []
    for path in two_orders(source, tmp_path, hourly):
        dataset = import_dataset(path, path.stem, MAPPING)
        analysis = analysed(env, dataset)
        evaluation = evaluated(env, dataset, rule_id)
        of = analysis["id"]
        cases = pages(env, CASES, result_id=of)
        handovers: list[dict[str, Any]] = []
        for case in cases:
            handovers += pages(env, HANDOVERS, {"case_id": case["case_id"]}, result_id=of)
        found.append(
            {
                "analysis": without(analysis, IDENTITY),
                "resources": pages(env, RESOURCES, result_id=of),
                "pairs": pages(env, PAIRS, result_id=of),
                "cases": cases,
                "handovers": [without(h, ("from_record", "to_record")) for h in handovers],
                "evaluation": without(evaluation, IDENTITY),
                "sla_cases": [
                    without(row, RECORD_MEMBERS)
                    for row in pages(env, SLA_CASES, result_id=evaluation["id"])
                ],
            }
        )

    first, second = found
    assert first["handovers"]  # something to compare
    assert first["sla_cases"]
    for part in first:
        assert first[part] == second[part], part


# --- three things that the tests of T4 leave open ----------------------------------------------


def shared_pair_log(path: Path, cases: int) -> Path:
    """``cases`` cases that each hold the same two resources: one pair of resources, and one pair
    per case when the pairs are summed over the cases."""
    lines = ["case_id,activity,timestamp,lifecycle,resource"]
    for number in range(cases):
        lines.append(f"C{number},Log,2026-01-01T10:00:00+00:00,complete,Team A")
        lines.append(f"C{number},Fix,2026-01-01T11:00:00+00:00,complete,Team B")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


@pytest.mark.parametrize(("cases", "outcome"), [(100, Outcome.COMPLETED), (101, Outcome.FAILED)])
def test_the_job_bounds_the_pairs_summed_over_the_cases(
    cases: int,
    outcome: Outcome,
    env: Env,
    import_dataset: Import,  # noqa: F811
    tmp_path: Path,
) -> None:
    """ADR-0050: the sum is bounded at 100 times the pairs limit. With a limit of one pair the
    log has exactly the one pair that a result may have, so only the sum can refuse it."""
    columns = {key: value for key, value in MAPPING.items() if key != "attributes"}
    log = shared_pair_log(tmp_path / "events.csv", cases)
    dataset = import_dataset(log, "shared-pair", columns)
    job_id = requested(env, dataset)
    one_pair = env.settings.model_copy(update={"organization_max_pairs": 1})

    assert run(env, job_id, one_pair) is outcome

    error = get(env, JOB, job_id=job_id)["error"]
    if outcome is Outcome.FAILED:
        assert error == {
            "code": "too_many_resource_pairs",
            "detail": FAILURE_TEXTS["too_many_resource_pairs"].format(limit=100),
        }
        assert error["detail"] == (
            "the log has more pairs of resources, or more of them summed over its cases, "
            "than the limit of 100"
        )
        assert stored_count(env.engine) == 0
    else:
        assert error is None


def test_a_read_of_the_sla_rules_that_takes_too_long_is_stopped(
    ingestion_settings: Settings, sync_engine: Engine
) -> None:
    impatient = ingestion_settings.model_copy(update={"provenance_timeout_ms": 200})
    with environment(impatient, sync_engine) as env:
        rule_id = imported_rule(env, tiny_rules()[0])["id"]
        for template, path in ((RULES, RULES), (RULE, RULE.format(rule_id=rule_id))):
            with sync_engine.connect() as other:
                other.execute(text("LOCK TABLE sla_rule IN ACCESS EXCLUSIVE MODE"))

                response = env.api.call("GET", template, path)

                other.rollback()
            assert response.status_code == 503, (template, response.text)
            assert response.json()["type"] == f"{PROBLEM}provenance-timeout"


def test_demo_mode_serves_every_read_of_the_module_as_the_local_mode_does(
    env: Env,
    import_dataset: Import,  # noqa: F811
    ingestion_settings: Settings,
) -> None:
    """AC-11: all the ``GET`` operations of both computations and of the rules, of which the
    contract says which they are, so that a new one needs a line here."""
    dataset = LOGS["itsm-tiny"].load(import_dataset)
    job_id = requested(env, dataset)
    assert run(env, job_id) is Outcome.COMPLETED
    analysis = {"result_id": get(env, JOB, job_id=job_id)["outcome_id"]}
    rule_id = imported_rule(env, tiny_rules()[0])["id"]
    evaluation = {"result_id": evaluated(env, dataset, rule_id)["id"]}
    reads: dict[str, tuple[dict[str, Any], dict[str, Any]]] = {
        ANALYSES: ({"dataset_id": dataset}, {}),
        JOB: ({"job_id": job_id}, {}),
        RESULT: (analysis, {}),
        RESOURCES: (analysis, {}),
        PAIRS: (analysis, {}),
        CASES: (analysis, {}),
        HANDOVERS: (analysis, {"case_id": "INC-1"}),
        RULES: ({}, {}),
        RULE: ({"rule_id": rule_id}, {}),
        DATASET_SLA: ({"dataset_id": dataset}, {}),
        SLA_RESULT: (evaluation, {}),
        SLA_CASES: (evaluation, {}),
    }
    of_the_module = {
        path
        for path, methods in env.api.document["paths"].items()
        if "get" in methods and ("organization" in path or "sla" in path)
    }
    assert set(reads) == of_the_module
    local = {
        template: get(env, template, params, **path) for template, (path, params) in reads.items()
    }

    public = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})
    with environment(public, env.engine) as demo:
        for template, (path, params) in reads.items():
            assert get(demo, template, params, **path) == local[template], template
