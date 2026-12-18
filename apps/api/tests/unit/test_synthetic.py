import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from pulse.modules.event_logs.models import SourceFormat
from pulse.modules.ingestion.normalize import CanonicalEvent, Normalizer
from pulse.modules.ingestion.options import CsvOptions, FieldMapping
from pulse.modules.ingestion.sources import Limits, iter_records
from pulse.synthetic.generator import (
    WRITERS,
    expected_properties,
    generate,
    observe_until,
    temporal_truth,
)

DATASETS = Path(__file__).parents[4] / "datasets" / "synthetic"
COMMITTED = sorted(path for path in DATASETS.glob("*-small") if path.is_dir())


def _canonical(
    directory: Path, fmt: SourceFormat, mapping: dict[str, Any]
) -> list[tuple[Any, ...]]:
    normalizer = Normalizer(
        FieldMapping.model_validate(mapping),
        timestamp_format=None,
        assume_timezone=None,
        max_field_length=4096,
    )
    events = []
    for record in iter_records(
        directory / f"events.{fmt.value}", fmt, CsvOptions(), Limits(100_000, 16)
    ):
        event = normalizer.normalize(record.sequence, record.fields, record.error)
        assert isinstance(event, CanonicalEvent), event
        events.append(event)
    return [
        (
            e.source_sequence,
            e.case_id,
            e.activity,
            e.timestamp,
            e.resource,
            e.lifecycle,
            e.attributes,
        )
        for e in events
    ]


@pytest.mark.parametrize("scenario", ["itsm", "o2c", "onboarding"])
def test_generation_is_deterministic(scenario: str) -> None:
    first = {name: writer(generate(scenario, 30, seed=7)) for name, writer in WRITERS.items()}
    second = {name: writer(generate(scenario, 30, seed=7)) for name, writer in WRITERS.items()}
    different = WRITERS["csv"](generate(scenario, 30, seed=8))

    assert first == second
    assert first["csv"] != different


@pytest.mark.parametrize("directory", COMMITTED, ids=lambda path: path.name)
def test_committed_datasets_match_their_generator_and_seed(directory: Path) -> None:
    manifest = json.loads((directory / "manifest.json").read_text())
    log = generate(manifest["scenario"], manifest["cases"], manifest["seed"])

    for name, entry in manifest["files"].items():
        regenerated = WRITERS[name](log)
        assert hashlib.sha256(regenerated).hexdigest() == entry["sha256"], name
        assert (directory / entry["file"]).read_bytes() == regenerated
    assert manifest["expected"] == expected_properties(log)


@pytest.mark.parametrize("directory", COMMITTED, ids=lambda path: path.name)
def test_the_three_formats_hold_identical_canonical_events(directory: Path) -> None:
    mapping = json.loads((directory / "manifest.json").read_text())["mapping"]

    csv_events = _canonical(directory, SourceFormat.CSV, mapping["csv_json"])
    json_events = _canonical(directory, SourceFormat.JSON, mapping["csv_json"])
    xes_events = _canonical(directory, SourceFormat.XES, mapping["xes"])

    assert csv_events == json_events == xes_events


def test_scenarios_contain_the_planned_edge_cases() -> None:
    for scenario in ("itsm", "o2c", "onboarding"):
        expected = expected_properties(generate(scenario, 100, seed=20261214))
        assert expected["cases_with_repeated_activities"] > 0, scenario
        assert expected["cases_out_of_source_order"] > 0, scenario
        assert sum(expected["events_missing_attribute"].values()) > 0, scenario
    assert (
        expected_properties(generate("itsm", 100, seed=20261214))["ambiguous_ordering_groups"] > 0
    )


@pytest.mark.parametrize("directory", COMMITTED, ids=lambda path: path.name)
def test_committed_ground_truth_matches_its_generator(directory: Path) -> None:
    manifest = json.loads((directory / "manifest.json").read_text())
    log = generate(manifest["scenario"], manifest["cases"], manifest["seed"])
    written = (directory / manifest["temporal_truth"]["file"]).read_bytes()
    assert hashlib.sha256(written).hexdigest() == manifest["temporal_truth"]["sha256"]
    assert json.loads(written) == temporal_truth(log)


def test_the_ground_truth_comes_from_the_simulation_not_the_written_events() -> None:
    log = generate("o2c", 60, seed=11)
    for events, truth in zip(log.cases, log.truths, strict=True):
        picks = [x for x in truth.executions if x.activity == "Pick goods"]
        assert len(picks) == sum(
            1 for e in events if e.activity == "Pick goods" and e.lifecycle == "start"
        )
        assert all(x.completed >= x.started for x in picks)
        assert truth.finished


def test_an_observation_horizon_leaves_unfinished_cases_and_drops_unstarted_ones() -> None:
    log = generate("itsm", 50, seed=3)
    horizon = log.truths[25].started
    cut = observe_until(log, horizon)
    assert len(cut.cases) == sum(1 for t in log.truths if t.started <= horizon)
    assert all(e.timestamp <= horizon for case in cut.cases for e in case)
    full = {t.case_id: len(events) for events, t in zip(log.cases, log.truths, strict=True)}
    for events, truth in zip(cut.cases, cut.truths, strict=True):
        assert truth.finished == (len(events) == full[truth.case_id])
    assert any(not truth.finished for truth in cut.truths)
