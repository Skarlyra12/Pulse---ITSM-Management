import string
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pulse.modules.event_logs.models import event_id_for
from pulse.modules.ingestion.normalize import CanonicalEvent, Normalizer, Reason, Rejection
from pulse.modules.ingestion.options import FieldMapping

MAPPING = FieldMapping(
    case_id="case",
    activity="activity",
    timestamp="time",
    resource="resource",
    lifecycle="lifecycle",
    attributes=["priority", "details"],
)


def _normalizer(**options: Any) -> Normalizer:
    settings: dict[str, Any] = {
        "timestamp_format": None,
        "assume_timezone": None,
        "max_field_length": 64,
    }
    settings.update(options)
    return Normalizer(MAPPING, **settings)


def _record(**fields: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "case": "C1",
        "activity": "Approve",
        "time": "2026-03-02T09:00:00+01:00",
    }
    base.update(fields)
    return base


def test_a_valid_record_becomes_a_canonical_event_in_utc() -> None:
    event = _normalizer().normalize(
        3, _record(resource=" Alice ", lifecycle="COMPLETE", priority="P1")
    )

    assert event == CanonicalEvent(
        source_sequence=3,
        case_id="C1",
        activity="Approve",
        timestamp=datetime(2026, 3, 2, 8, 0, tzinfo=UTC),
        resource="Alice",
        lifecycle="complete",
        attributes={"priority": "P1"},
    )


def test_every_problem_of_a_record_is_reported() -> None:
    result = _normalizer().normalize(
        9, _record(case="  ", activity=None, time="not a time", lifecycle="finished")
    )

    assert result == [
        Rejection(9, Reason.MISSING_REQUIRED_FIELD, "case"),
        Rejection(9, Reason.MISSING_REQUIRED_FIELD, "activity"),
        Rejection(9, Reason.INVALID_TIMESTAMP, "time"),
        Rejection(9, Reason.INVALID_LIFECYCLE, "lifecycle"),
    ]


def test_record_level_errors_from_the_reader_are_kept() -> None:
    assert _normalizer().normalize(4, {}, "wrong_field_count") == [
        Rejection(4, Reason.WRONG_FIELD_COUNT)
    ]


def test_timestamps_without_an_offset_are_never_guessed() -> None:
    assert _normalizer().normalize(1, _record(time="2026-03-02T09:00:00")) == [
        Rejection(1, Reason.TIMESTAMP_WITHOUT_TIMEZONE, "time")
    ]


def test_a_declared_zone_is_applied_and_counted() -> None:
    normalizer = _normalizer(assume_timezone="Europe/Lisbon")

    event = normalizer.normalize(1, _record(time="2026-07-01 12:00:00"))

    assert isinstance(event, CanonicalEvent)
    assert event.timestamp == datetime(2026, 7, 1, 11, 0, tzinfo=UTC)  # WEST is UTC+1
    assert normalizer.warnings.assumed_timezone == 1


def test_local_times_skipped_by_dst_are_rejected() -> None:
    # Europe/Lisbon jumps from 01:00 to 02:00 on 2026-03-29; 01:30 does not exist.
    result = _normalizer(assume_timezone="Europe/Lisbon").normalize(
        1, _record(time="2026-03-29 01:30:00")
    )

    assert result == [Rejection(1, Reason.NONEXISTENT_LOCAL_TIME, "time")]


def test_local_times_that_occur_twice_take_the_first_and_warn() -> None:
    # Europe/Lisbon repeats 01:00-02:00 on 2026-10-25.
    normalizer = _normalizer(assume_timezone="Europe/Lisbon")

    event = normalizer.normalize(7, _record(time="2026-10-25 01:30:00"))

    assert isinstance(event, CanonicalEvent)
    assert event.timestamp == datetime(2026, 10, 25, 0, 30, tzinfo=UTC)  # first: UTC+1
    assert normalizer.warnings.ambiguous_local_time == 1
    assert normalizer.warnings.samples["ambiguous_local_time"] == [7]


def test_a_custom_timestamp_format_is_supported() -> None:
    event = _normalizer(timestamp_format="%d/%m/%Y %H:%M %z").normalize(
        1, _record(time="02/03/2026 09:15 +0000")
    )

    assert isinstance(event, CanonicalEvent)
    assert event.timestamp == datetime(2026, 3, 2, 9, 15, tzinfo=UTC)


@pytest.mark.parametrize("value", [1767225600, 1.5, True])
def test_numeric_timestamps_are_ambiguous_and_rejected(value: object) -> None:
    assert _normalizer().normalize(1, _record(time=value)) == [
        Rejection(1, Reason.INVALID_TIMESTAMP, "time")
    ]


def test_identifiers_must_be_scalars_within_the_length_limit() -> None:
    result = _normalizer().normalize(
        2, _record(case={"nested": True}, activity="x" * 65, resource=["a"])
    )

    assert result == [
        Rejection(2, Reason.INVALID_VALUE_TYPE, "case"),
        Rejection(2, Reason.FIELD_TOO_LONG, "activity"),
        Rejection(2, Reason.INVALID_VALUE_TYPE, "resource"),
    ]


def test_numeric_identifiers_are_kept_as_text() -> None:
    event = _normalizer().normalize(1, _record(case=1042))

    assert isinstance(event, CanonicalEvent)
    assert event.case_id == "1042"


def test_empty_attributes_are_omitted_and_types_are_kept() -> None:
    event = _normalizer().normalize(1, _record(priority="", details={"cost": 3, "ok": True}))

    assert isinstance(event, CanonicalEvent)
    assert event.attributes == {"details": {"cost": 3, "ok": True}}
    assert event.attributes_json() == '{"details":{"cost":3,"ok":true}}'


def test_non_finite_numbers_cannot_be_stored_and_are_rejected() -> None:
    assert _normalizer().normalize(1, _record(details=float("nan"))) == [
        Rejection(1, Reason.INVALID_VALUE_TYPE, "details")
    ]


# --- properties -------------------------------------------------------------------------

identifier = st.text(
    alphabet=string.ascii_letters + string.digits + " -_.:/äçé", min_size=1, max_size=40
).filter(lambda value: value.strip() != "")
instant = st.datetimes(
    min_value=datetime(1970, 1, 1), max_value=datetime(2200, 1, 1), timezones=st.just(UTC)
)


@given(case=identifier, activity=identifier, moment=instant, sequence=st.integers(1, 10**9))
def test_normalisation_round_trips_iso_timestamps_and_trims_identifiers(
    case: str, activity: str, moment: datetime, sequence: int
) -> None:
    event = _normalizer(max_field_length=64).normalize(
        sequence, {"case": case, "activity": activity, "time": moment.isoformat()}
    )

    assert isinstance(event, CanonicalEvent)
    assert event.case_id == case.strip()
    assert event.activity == activity.strip()
    assert event.timestamp == moment
    assert event.timestamp.tzinfo is UTC


@given(
    offset_minutes=st.integers(-14 * 60, 14 * 60),
    moment=st.datetimes(min_value=datetime(1971, 1, 1), max_value=datetime(2199, 1, 1)),
)
def test_any_offset_is_converted_to_the_same_instant(offset_minutes: int, moment: datetime) -> None:
    sign = "+" if offset_minutes >= 0 else "-"
    hours, minutes = divmod(abs(offset_minutes), 60)
    text = f"{moment.isoformat()}{sign}{hours:02d}:{minutes:02d}"

    event = _normalizer().normalize(1, _record(time=text))

    assert isinstance(event, CanonicalEvent)
    assert event.timestamp == datetime.fromisoformat(text).astimezone(UTC)


@given(sequences=st.lists(st.integers(1, 10**9), min_size=2, max_size=50, unique=True))
def test_event_identity_is_deterministic_and_unique_per_source_position(
    sequences: list[int],
) -> None:
    dataset = uuid.UUID("0b1e2c3d-4f50-4617-8899-aabbccddeeff")

    first = [event_id_for(dataset, sequence) for sequence in sequences]
    second = [event_id_for(dataset, sequence) for sequence in sequences]

    assert first == second
    assert len(set(first)) == len(sequences)


# --- review regressions ---------------------------------------------------------------


@pytest.mark.parametrize("value", ["0001-01-01T00:00:00+05:00", "9999-12-31T23:59:59-05:00"])
def test_instants_outside_the_representable_range_are_rejected(value: str) -> None:
    assert _normalizer().normalize(1, _record(time=value)) == [
        Rejection(1, Reason.INVALID_TIMESTAMP, "time")
    ]


def test_assumed_zones_near_the_range_limits_are_rejected() -> None:
    # Tokyo's historical offset is +09:18:59, so local midnight of year 1 is in year 0 UTC.
    result = _normalizer(assume_timezone="Asia/Tokyo").normalize(
        1, _record(time="0001-01-01T00:00:00")
    )

    assert result == [Rejection(1, Reason.INVALID_TIMESTAMP, "time")]


@pytest.mark.parametrize("bad", ["C\x00", "C\ud800"])
def test_characters_postgresql_cannot_store_are_rejected(bad: str) -> None:
    result = _normalizer().normalize(1, _record(case=bad, details={"k": bad}))

    assert result == [
        Rejection(1, Reason.INVALID_CHARACTER, "case"),
        Rejection(1, Reason.INVALID_CHARACTER, "details"),
    ]


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_non_finite_numbers_are_not_identifiers(value: float) -> None:
    assert _normalizer().normalize(1, _record(activity=value)) == [
        Rejection(1, Reason.INVALID_VALUE_TYPE, "activity")
    ]
