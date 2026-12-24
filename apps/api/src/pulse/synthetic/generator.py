"""Deterministic synthetic event logs in CSV, JSON and XES, with a manifest.

* **Deterministic.** The same scenario, case count and seed give byte-identical files.
* **Cross-format identical.** The three formats hold the same events in the same source
  order, with attribute values as text, so they import to identical canonical events.
* **Controlled edge cases.** Repeated activities and identical timestamps come from the
  scenarios. Missing optional attributes come from the scenarios. Source records that are
  out of time order are introduced here: in about 5% of cases two consecutive events are
  written in swapped order.
* **Expected properties** are computed here in plain Python, independently of the import
  code they are later compared against.
* **Temporal ground truth** (``temporal-truth.json``) is what the simulation did, recorded
  as it ran: when each case began and ended, whether it finished, each execution it ran
  with a start and a complete, and how often it ran each activity. It is never derived
  from the written events, and never by the analytics engine it is checked against.
* **Noisy logs** carry labelled changes of order (:mod:`pulse.synthetic.noise`), written to
  ``change-labels.json``. A noisy log has no temporal ground truth.
"""

import csv
import hashlib
import io
import json
import random
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr

from pulse.synthetic.noise import NOISY_GENERATOR_VERSION, Changer, Label
from pulse.synthetic.scenarios import SCENARIOS, CaseBuilder, ExecutionTruth, GeneratedEvent

GENERATOR_VERSION = "pulse-synth/1"
DEFAULT_START = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
SWAP_PROBABILITY = 0.05
CORE_COLUMNS = ("case_id", "activity", "timestamp", "resource", "lifecycle")
LABELS_FILE = "change-labels.json"
VERDICTS_FILE = "conformance-truth.json"  # written by hand, never by the generator


@dataclass(frozen=True)
class CaseTruth:
    """What the simulation did in one case, in its own terms."""

    case_id: str
    started: datetime  # the first event it emitted
    ended: datetime  # the last event it emitted, or the last one observed
    finished: bool  # False when the observation horizon cut the case short
    executions: tuple[ExecutionTruth, ...]
    executed: dict[str, int]  # finished executions per activity


@dataclass(frozen=True)
class GeneratedLog:
    scenario: str
    seed: int
    cases: list[list[GeneratedEvent]]  # in source order
    truths: list[CaseTruth]  # what the simulation did, before any change
    change_rate: float | None = None  # None for a log without changes
    labels: tuple[Label, ...] = ()

    @property
    def events(self) -> list[GeneratedEvent]:
        return [event for case in self.cases for event in case]

    @property
    def attribute_names(self) -> tuple[str, ...]:
        return SCENARIOS[self.scenario].attribute_names


def generate(
    scenario: str,
    cases: int,
    seed: int,
    start: datetime = DEFAULT_START,
    changer: Changer | None = None,
) -> GeneratedLog:
    """The log of one scenario; with a ``changer``, the same log with labelled changes."""
    definition = SCENARIOS[scenario]
    rng = random.Random(seed)  # noqa: S311  # simulation, not cryptography
    clock = start
    generated: list[list[GeneratedEvent]] = []
    truths: list[CaseTruth] = []
    for index in range(1, cases + 1):
        clock += timedelta(seconds=round(rng.expovariate(1 / 1800)))  # ~2 arrivals per hour
        builder = CaseBuilder(f"{definition.case_prefix}-{index:06d}", clock, rng)
        definition.simulate(builder)
        events = builder.events
        # The truth, taken from the simulation before any record is written out of order.
        truths.append(
            CaseTruth(
                case_id=builder.case_id,
                started=events[0].timestamp,
                ended=events[-1].timestamp,
                finished=True,
                executions=tuple(builder.executions),
                executed=dict(Counter(e.activity for e in events if e.lifecycle == "complete")),
            )
        )
        # Drawn from the unchanged case, so that changes leave this random stream as it is.
        position = None
        if len(events) > 2 and rng.random() < SWAP_PROBABILITY:
            position = rng.randrange(1, len(events) - 1)
        if changer is not None:
            events = changer.apply(events)
        if position is not None and position + 1 < len(events):
            events[position], events[position + 1] = events[position + 1], events[position]
        generated.append(events)
    if changer is None:
        return GeneratedLog(scenario, seed, generated, truths)
    if changer.unplaced:
        raise ValueError(f"{len(changer.unplaced)} planted change(s) fit no case of this log")
    return GeneratedLog(scenario, seed, generated, truths, changer.rate, tuple(changer.labels))


def observe_until(log: GeneratedLog, horizon: datetime) -> GeneratedLog:
    """The log as extracted at ``horizon``: later events are not in it yet.

    Cases still running then are cut short (right-censored) and known to be unfinished;
    cases that had not begun are absent. An execution counts only if it was over.
    """
    cases: list[list[GeneratedEvent]] = []
    truths: list[CaseTruth] = []
    for events, truth in zip(log.cases, log.truths, strict=True):
        seen = [e for e in events if e.timestamp <= horizon]
        if not seen:
            continue
        cases.append(seen)
        truths.append(
            CaseTruth(
                case_id=truth.case_id,
                started=truth.started,
                ended=max(e.timestamp for e in seen),
                finished=len(seen) == len(events),
                executions=tuple(x for x in truth.executions if x.completed <= horizon),
                executed=dict(Counter(e.activity for e in seen if e.lifecycle == "complete")),
            )
        )
    return GeneratedLog(log.scenario, log.seed, cases, truths)


def _microseconds(delta: timedelta) -> int:
    return (delta.days * 86_400 + delta.seconds) * 1_000_000 + delta.microseconds


def temporal_truth(log: GeneratedLog) -> dict[str, Any]:
    """The ground truth of a log, in JSON form (``temporal-truth.json``)."""
    return {
        "generator": GENERATOR_VERSION,
        "scenario": log.scenario,
        "seed": log.seed,
        "end_activities": list(SCENARIOS[log.scenario].end_activities),
        "cases": {
            t.case_id: {
                "started": _timestamp(t.started),
                "ended": _timestamp(t.ended),
                "span_us": _microseconds(t.ended - t.started),
                "finished": t.finished,
                "executed": dict(sorted(t.executed.items())),
                "executions": [
                    {
                        "activity": x.activity,
                        "started": _timestamp(x.started),
                        "completed": _timestamp(x.completed),
                        "duration_us": _microseconds(x.completed - x.started),
                    }
                    for x in t.executions
                ],
            }
            for t in log.truths
        },
    }


def _timestamp(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


# --- writers ------------------------------------------------------------------------------


def to_csv(log: GeneratedLog) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([*CORE_COLUMNS, *log.attribute_names])
    for event in log.events:
        writer.writerow(
            [
                event.case_id,
                event.activity,
                _timestamp(event.timestamp),
                event.resource or "",
                event.lifecycle,
                *(event.attributes.get(name, "") for name in log.attribute_names),
            ]
        )
    return buffer.getvalue().encode()


def to_json(log: GeneratedLog) -> bytes:
    records: list[dict[str, Any]] = []
    for event in log.events:
        record: dict[str, Any] = {
            "case_id": event.case_id,
            "activity": event.activity,
            "timestamp": _timestamp(event.timestamp),
            "resource": event.resource,
            "lifecycle": event.lifecycle,
        }
        record.update(
            {
                name: event.attributes[name]
                for name in log.attribute_names
                if name in event.attributes
            }
        )
        records.append(record)
    return (json.dumps(records, ensure_ascii=False, indent=1) + "\n").encode()


def to_xes(log: GeneratedLog) -> bytes:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<log xes.version="1849-2016" xmlns="http://www.xes-standard.org/">',
        f'  <string key="concept:name" value={quoteattr(log.scenario)}/>',
    ]
    for case in log.cases:
        lines.append("  <trace>")
        lines.append(f'    <string key="concept:name" value={quoteattr(case[0].case_id)}/>')
        for event in case:
            lines.append("    <event>")
            lines.append(f'      <string key="concept:name" value={quoteattr(event.activity)}/>')
            lines.append(
                f'      <date key="time:timestamp" value={quoteattr(_timestamp(event.timestamp))}/>'
            )
            if event.resource is not None:
                lines.append(
                    f'      <string key="org:resource" value={quoteattr(event.resource)}/>'
                )
            lines.append(
                f'      <string key="lifecycle:transition" value={quoteattr(event.lifecycle)}/>'
            )
            for name in log.attribute_names:
                if name in event.attributes:
                    key, value = quoteattr(name), quoteattr(event.attributes[name])
                    lines.append(f"      <string key={key} value={value}/>")
            lines.append("    </event>")
        lines.append("  </trace>")
    lines.append("</log>")
    return ("\n".join(lines) + "\n").encode()


WRITERS = {"csv": to_csv, "json": to_json, "xes": to_xes}


# --- expected properties --------------------------------------------------------------------


def expected_properties(log: GeneratedLog) -> dict[str, Any]:
    """Properties the import must reproduce, computed without Pulse's import code."""
    events = log.events
    per_case_activity = Counter((e.case_id, e.activity) for e in events)
    same_time = Counter((e.case_id, e.timestamp) for e in events)
    out_of_order = sum(
        1
        for case in log.cases
        if any(later.timestamp < earlier.timestamp for earlier, later in pairwise(case))
    )
    return {
        "events": len(events),
        "cases": len(log.cases),
        "activities": len({e.activity for e in events}),
        "cases_with_repeated_activities": len(
            {case for (case, _), n in per_case_activity.items() if n > 1}
        ),
        "ambiguous_ordering_groups": sum(1 for n in same_time.values() if n > 1),
        "cases_out_of_source_order": out_of_order,
        "events_without_resource": sum(1 for e in events if e.resource is None),
        "events_missing_attribute": {
            name: sum(1 for e in events if name not in e.attributes) for name in log.attribute_names
        },
        "earliest_timestamp": _timestamp(min(e.timestamp for e in events)),
        "latest_timestamp": _timestamp(max(e.timestamp for e in events)),
    }


def _write_record(path: Path, record: dict[str, Any]) -> dict[str, str]:
    payload = (json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode()
    path.write_bytes(payload)
    return {"file": path.name, "sha256": hashlib.sha256(payload).hexdigest()}


def change_labels(log: GeneratedLog) -> dict[str, Any]:
    """What was done to a noisy log, in JSON form (``change-labels.json``)."""
    return {
        "generator": NOISY_GENERATOR_VERSION,
        "seed": log.seed,
        "rate": log.change_rate,
        "changes": [label.as_json() for label in log.labels],
    }


def write_dataset(
    log: GeneratedLog, directory: Path, formats: tuple[str, ...] = ("csv", "json", "xes")
) -> dict[str, Any]:
    """Write a dataset. A noisy log gets its labels in place of the temporal ground truth."""
    noisy = log.change_rate is not None
    directory.mkdir(parents=True, exist_ok=True)
    files: dict[str, dict[str, str]] = {}
    for name in formats:
        payload = WRITERS[name](log)
        path = directory / f"events.{name}"
        path.write_bytes(payload)
        files[name] = {"file": path.name, "sha256": hashlib.sha256(payload).hexdigest()}
    manifest = {
        "dataset": directory.name,
        "scenario": log.scenario,
        "description": SCENARIOS[log.scenario].description,
        "generator": NOISY_GENERATOR_VERSION if noisy else GENERATOR_VERSION,
        "seed": log.seed,
        "cases": len(log.cases),
        "files": files,
        "mapping": {
            "csv_json": {
                "case_id": "case_id",
                "activity": "activity",
                "timestamp": "timestamp",
                "resource": "resource",
                "lifecycle": "lifecycle",
                "attributes": list(log.attribute_names),
            },
            "xes": {
                "case_id": "case:concept:name",
                "activity": "concept:name",
                "timestamp": "time:timestamp",
                "resource": "org:resource",
                "lifecycle": "lifecycle:transition",
                "attributes": list(log.attribute_names),
            },
        },
        "expected": expected_properties(log),
        "license": "CC0-1.0",
    }
    if noisy:
        manifest["model"] = f"../reference-models/{log.scenario}.json"
        manifest["change_labels"] = _write_record(directory / LABELS_FILE, change_labels(log))
        manifest["verdicts"] = {"file": VERDICTS_FILE}
    else:
        manifest["temporal_truth"] = _write_record(
            directory / "temporal-truth.json", temporal_truth(log)
        )
    (directory / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    return manifest
