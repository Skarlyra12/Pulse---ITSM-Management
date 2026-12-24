import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from pulse.modules.event_logs.models import SourceFormat
from pulse.modules.ingestion.normalize import CanonicalEvent, Normalizer
from pulse.modules.ingestion.options import CsvOptions, FieldMapping
from pulse.modules.ingestion.sources import Limits, iter_records
from pulse.synthetic.__main__ import main
from pulse.synthetic.generator import (
    WRITERS,
    expected_properties,
    generate,
    observe_until,
    temporal_truth,
)
from pulse.synthetic.noise import PLANTS, Changer, Label, Plant, Target
from pulse.synthetic.scenarios import GeneratedEvent

DATASETS = Path(__file__).parents[4] / "datasets" / "synthetic"
COMMITTED = sorted(path for path in DATASETS.glob("*-small") if path.is_dir())
NOISY = sorted(path for path in DATASETS.glob("*-noisy") if path.is_dir())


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


@pytest.mark.parametrize("directory", COMMITTED + NOISY, ids=lambda path: path.name)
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


# --- noisy logs: labelled changes (Phase 06) -------------------------------------------------


def test_there_is_a_noisy_log_for_each_scenario() -> None:
    assert [path.name for path in NOISY] == ["itsm-noisy", "o2c-noisy", "onboarding-noisy"]


@pytest.mark.parametrize("directory", NOISY, ids=lambda path: path.name)
def test_committed_noisy_datasets_regenerate_byte_for_byte(
    directory: Path, tmp_path: Path
) -> None:
    manifest = json.loads((directory / "manifest.json").read_text())
    again = tmp_path / directory.name
    arguments = ["--scenario", manifest["scenario"], "--cases", str(manifest["cases"])]
    arguments += ["--seed", str(manifest["seed"]), "--noisy", "--out", str(again)]
    assert main(arguments) == 0

    written = ["change-labels.json", "events.csv", "events.json", "events.xes", "manifest.json"]
    assert sorted(path.name for path in again.iterdir()) == written
    for name in written:
        assert (directory / name).read_bytes() == (again / name).read_bytes(), name
    for entry in [*manifest["files"].values(), manifest["change_labels"]]:
        digest = hashlib.sha256((directory / entry["file"]).read_bytes()).hexdigest()
        assert digest == entry["sha256"], entry["file"]
    assert manifest["generator"] == "pulse-synth/1+changes/1"
    assert manifest["verdicts"] == {"file": "conformance-truth.json"}
    assert (directory / manifest["model"]).is_file()


def _records_by_case(directory: Path) -> dict[str, list[dict[str, Any]]]:
    cases: dict[str, list[dict[str, Any]]] = {}
    for record in json.loads((directory / "events.json").read_text()):
        cases.setdefault(record["case_id"], []).append(record)
    return cases


@pytest.mark.parametrize("directory", NOISY, ids=lambda path: path.name)
def test_the_changed_cases_are_exactly_the_labelled_ones(directory: Path) -> None:
    clean = _records_by_case(directory.with_name(directory.name.replace("-noisy", "-small")))
    noisy = _records_by_case(directory)
    labels = json.loads((directory / "change-labels.json").read_text())
    labelled = [change["case_id"] for change in labels["changes"]]

    assert list(noisy) == list(clean)  # the same 100 cases, none lost
    assert len(noisy) == 100
    assert {case for case in clean if noisy[case] != clean[case]} == set(labelled)
    assert labelled == sorted(labelled)  # in case order
    assert labels["rate"] == 0.2
    assert labels["seed"] == 20261214
    members = {"case_id", "operator", "position", "activities", "new_time", "planted"}
    assert all(set(change) == members for change in labels["changes"])


@pytest.mark.parametrize("scenario", ["itsm", "o2c", "onboarding"])
def test_a_zero_rate_without_planted_changes_gives_the_clean_log(scenario: str) -> None:
    clean = generate(scenario, 100, seed=20261214)
    unchanged = generate(
        scenario, 100, seed=20261214, changer=Changer(scenario, 20261214, rate=0, plants=())
    )

    assert unchanged.labels == ()
    for name, writer in WRITERS.items():
        assert writer(unchanged) == writer(clean), name


@pytest.mark.parametrize("scenario", ["itsm", "o2c", "onboarding"])
def test_every_planted_change_is_made_once(scenario: str) -> None:
    log = generate(scenario, 100, seed=20261214, changer=Changer(scenario, 20261214))
    planted = [label for label in log.labels if label.planted]

    assert len(planted) == sum(len(plant.targets) for plant in PLANTS[scenario])
    # Planted changes go on top: none of their cases also drew a random change.
    assert not {x.case_id for x in planted} & {x.case_id for x in log.labels if not x.planted}


def test_a_log_too_small_for_the_planted_changes_is_refused() -> None:
    with pytest.raises(ValueError, match="planted"):
        generate("itsm", 2, seed=20261214, changer=Changer("itsm", 20261214))


T0 = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)


def _case(*steps: tuple[str, int] | tuple[str, int, str]) -> list[GeneratedEvent]:
    return [
        GeneratedEvent(
            "C-1",
            step[0],
            T0 + timedelta(seconds=step[1]),
            "team",
            step[2] if len(step) == 3 else "complete",
            {},
        )
        for step in steps
    ]


def _planted(
    events: list[GeneratedEvent], target: Target, scenario: str = "o2c"
) -> tuple[list[tuple[str, int, str]], Label]:
    changer = Changer(scenario, 1, rate=0, plants=(Plant((target,)),))
    changed = changer.apply(events)
    (label,) = changer.labels
    seconds = [(e.activity, int((e.timestamp - T0).total_seconds()), e.lifecycle) for e in changed]
    return seconds, label


def test_a_skip_removes_the_start_with_its_step() -> None:
    events = _case(("A", 0), ("Pick goods", 10, "start"), ("Pick goods", 20), ("C", 30))

    changed, label = _planted(events, Target("skip", "Pick goods"))

    assert changed == [("A", 0, "complete"), ("C", 30, "complete")]
    assert label == Label("C-1", "skip", 2, ("Pick goods",), None, True)


def test_a_swap_exchanges_the_times_of_two_neighbours() -> None:
    changed, label = _planted(_case(("A", 0), ("B", 10), ("C", 30)), Target("swap", "B", "C"))

    assert changed == [("A", 0, "complete"), ("C", 10, "complete"), ("B", 30, "complete")]
    assert label == Label("C-1", "swap", 2, ("B", "C"), None, True)


def test_a_swap_keeps_a_start_before_its_complete() -> None:
    events = _case(("A", 10), ("Pick goods", 20, "start"), ("Pick goods", 30))

    changed, _ = _planted(events, Target("swap", "A", "Pick goods"))

    assert changed == [
        ("Pick goods", 10, "start"),
        ("Pick goods", 20, "complete"),
        ("A", 30, "complete"),
    ]


def test_a_swap_inside_one_instant_changes_the_order_of_the_records() -> None:
    changed, _ = _planted(_case(("A", 0), ("B", 0)), Target("swap", "A", "B"))

    assert changed == [("B", 0, "complete"), ("A", 0, "complete")]


@pytest.mark.parametrize(("next_at", "added_at", "new_time"), [(2, 1, True), (1, 0, False)])
def test_an_added_step_gets_a_whole_second_of_its_own_where_one_lies_between(
    next_at: int, added_at: int, new_time: bool
) -> None:
    changed, label = _planted(_case(("A", 0), ("B", next_at)), Target("repeat", "A"))

    expected = [("A", 0), ("A", added_at), ("B", next_at)]
    assert changed == [(name, at, "complete") for name, at in expected]
    assert label == Label("C-1", "repeat", 1, ("A",), new_time, True)


def test_a_step_added_after_the_last_one_is_later_than_it() -> None:
    changed, label = _planted(_case(("A", 0), ("B", 10)), Target("repeat", "B"))

    assert [name for name, _, _ in changed] == ["A", "B", "B"]
    assert 10 < changed[2][1] <= 10 + 3600
    assert label.new_time is True


def test_an_inserted_execution_has_the_events_the_scenario_records_for_it() -> None:
    events = _case(("A", 0), ("B", 100))

    changed, label = _planted(events, Target("insert", "A", "Pick goods"))

    assert [(name, lifecycle) for name, _, lifecycle in changed] == [
        ("A", "complete"),
        ("Pick goods", "start"),
        ("Pick goods", "complete"),
        ("B", "complete"),
    ]
    assert 0 < changed[1][1] <= changed[2][1] < 100
    assert label == Label("C-1", "insert", 1, ("Pick goods",), True, True)


def test_two_changes_of_one_case_count_positions_in_the_unchanged_case() -> None:
    plant = Plant((Target("repeat", "A"), Target("skip", "C")))
    changer = Changer("o2c", 1, rate=0, plants=(plant,))

    changed = changer.apply(_case(("A", 0), ("B", 10), ("C", 20)))

    assert [e.activity for e in changed] == ["A", "A", "B"]
    assert [(x.operator, x.position) for x in changer.labels] == [("repeat", 1), ("skip", 3)]


def test_with_a_rate_of_one_every_case_draws_one_change() -> None:
    changer = Changer("itsm", 7, rate=1, plants=())
    log = generate("itsm", 200, seed=7, changer=changer)

    assert [x.case_id for x in log.labels] == [case[0].case_id for case in log.cases]
    assert {x.operator for x in log.labels} == {"skip", "swap", "repeat", "insert"}
    assert not any(x.planted for x in log.labels)


def test_a_change_rate_needs_a_noisy_log(tmp_path: Path) -> None:
    arguments = ["--scenario", "itsm", "--cases", "5", "--seed", "1", "--out", str(tmp_path)]
    with pytest.raises(SystemExit):
        main([*arguments, "--change-rate", "0.5"])
