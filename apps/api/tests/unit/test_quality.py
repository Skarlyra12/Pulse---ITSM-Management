from datetime import UTC, datetime, timedelta

from pulse.modules.ingestion.normalize import CanonicalEvent, Reason, Rejection, Warnings
from pulse.modules.ingestion.quality import EventFrameBuilder, ReportSource, build_report

T0 = datetime(2026, 3, 2, 9, 0, tzinfo=UTC)


def _event(
    sequence: int, case: str, activity: str, minutes: int, **extra: object
) -> CanonicalEvent:
    return CanonicalEvent(
        source_sequence=sequence,
        case_id=case,
        activity=activity,
        timestamp=T0 + timedelta(minutes=minutes),
        resource=extra.get("resource"),  # type: ignore[arg-type]
        lifecycle="complete",
        attributes=extra.get("attributes"),  # type: ignore[arg-type]
    )


def _report(events: list[CanonicalEvent], rejections: list[Rejection], total: int | None = None):  # type: ignore[no-untyped-def]
    builder = EventFrameBuilder(chunk_size=2)  # small chunks: exercise concatenation
    for event in events:
        builder.append(event)
    return build_report(
        events=builder.finish(),
        rejections=rejections,
        records_total=total
        if total is not None
        else len(events) + len({r.source_sequence for r in rejections}),
        warnings=Warnings(),
        parser_version="test",
        source=ReportSource(filename="f.csv", format="csv", sha256="0" * 64, bytes=1),
        policy="permissive",
        settings={},
    )


def test_repeated_activities_are_legitimate_and_not_duplicates() -> None:
    report = _report(
        [_event(1, "C1", "Reassign", 0), _event(2, "C1", "Reassign", 30)], rejections=[]
    )

    assert report.cases_with_repeated_activities == 1
    assert report.duplicate_candidates.groups == 0
    assert report.events_accepted == 2


def test_identical_events_are_reported_as_candidates_but_kept() -> None:
    report = _report(
        [
            _event(5, "C1", "Approve", 0, resource="Ann", attributes={"p": "1"}),
            _event(2, "C1", "Approve", 0, resource="Ann", attributes={"p": "1"}),
            _event(3, "C1", "Approve", 0, resource="Bob"),
        ],
        rejections=[],
    )

    assert report.duplicate_candidates.model_dump() == {
        "groups": 1,
        "events": 2,
        "samples": [[2, 5]],
    }
    assert report.events_accepted == 3


def test_same_case_same_time_is_flagged_as_ambiguous_ordering() -> None:
    report = _report(
        [_event(1, "C1", "A", 0), _event(2, "C1", "B", 0), _event(3, "C2", "A", 0)], rejections=[]
    )

    assert report.ambiguous_ordering.model_dump() == {"groups": 1, "events": 2, "samples": [[1, 2]]}
    assert [w.code for w in report.warnings] == ["ambiguous_ordering"]


def test_source_order_against_time_order_is_measured_per_case() -> None:
    report = _report(
        [_event(1, "C1", "A", 10), _event(2, "C1", "B", 5), _event(3, "C2", "A", 0)], rejections=[]
    )

    assert report.cases_out_of_source_order == 1


def test_rejections_are_counted_per_reason_and_per_record() -> None:
    rejections = [
        Rejection(4, Reason.MISSING_REQUIRED_FIELD, "case"),
        Rejection(4, Reason.INVALID_TIMESTAMP, "time"),
        Rejection(7, Reason.TIMESTAMP_WITHOUT_TIMEZONE, "time"),
        Rejection(9, Reason.WRONG_FIELD_COUNT),
    ]

    report = _report([_event(1, "C1", "A", 0)], rejections)

    assert report.records_total == 4
    assert report.records_rejected == 3
    assert report.rejections_by_reason == {
        "invalid_timestamp": 1,
        "missing_required_field": 1,
        "timestamp_without_timezone": 1,
        "wrong_field_count": 1,
    }
    assert report.missing_required_fields == {"case": 1}
    assert report.invalid_timestamps == 2
    assert [(s.source_sequence, s.reason) for s in report.rejection_samples][:2] == [
        (4, "invalid_timestamp"),
        (4, "missing_required_field"),
    ]


def test_reports_are_deterministic_for_the_same_input() -> None:
    events = [_event(n, f"C{n % 3}", "AB"[n % 2], n % 4) for n in range(1, 40)]

    first = _report(events, []).model_dump_json()
    second = _report(list(reversed(events)), []).model_dump_json()

    assert first == second


def test_an_empty_frame_gives_a_well_formed_report() -> None:
    report = _report([], [Rejection(1, Reason.EMPTY_RECORD)])

    assert report.events_accepted == 0
    assert report.distinct_cases == 0
    assert report.earliest_timestamp is None
