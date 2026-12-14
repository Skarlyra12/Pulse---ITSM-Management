import gzip
import io
import json
from pathlib import Path
from typing import Any

import pytest

from pulse.modules.event_logs.models import SourceFormat
from pulse.modules.ingestion.options import CsvOptions
from pulse.modules.ingestion.sources import (
    Limits,
    SourceError,
    SourceRecord,
    detect_format,
    iter_json_array,
    iter_records,
    source_fields,
)

NEGATIVE = Path(__file__).parents[1] / "fixtures" / "negative"
LIMITS = Limits(max_records=1000, max_nesting_depth=8)


def _records(path: Path, fmt: SourceFormat, **csv: str) -> list[SourceRecord]:
    return list(iter_records(path, fmt, CsvOptions.model_validate(csv), LIMITS))


# --- format detection -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("head", "expected"),
    [
        (b"case,activity\n", SourceFormat.CSV),
        (b"\xef\xbb\xbfcase;activity\n", SourceFormat.CSV),
        (b'  \n[{"a": 1}]', SourceFormat.JSON),
        (b'<?xml version="1.0"?><log/>', SourceFormat.XES),
    ],
)
def test_format_is_detected_from_content(head: bytes, expected: SourceFormat) -> None:
    assert detect_format(head) is expected


@pytest.mark.parametrize(
    ("head", "code"),
    [
        (gzip.compress(b"case,activity\n"), "compressed_not_supported"),
        (b"PK\x03\x04rest-of-zip", "compressed_not_supported"),
        (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "unsupported_content"),
        (b"   \n\t", "empty_source"),
    ],
)
def test_unusable_content_is_refused_whatever_its_name(head: bytes, code: str) -> None:
    with pytest.raises(SourceError) as raised:
        detect_format(head)
    assert raised.value.code == code


def test_utf16_text_is_not_mistaken_for_binary() -> None:
    head = "case,activity\n".encode("utf-16")
    assert detect_format(head) is SourceFormat.CSV


# --- CSV ------------------------------------------------------------------------------


def test_csv_honours_explicit_delimiter_and_encoding(tmp_path: Path) -> None:
    path = tmp_path / "semi.csv"
    path.write_bytes("case;activity;när\nC1;Prüfen;x\n".encode("latin-1"))

    records = _records(path, SourceFormat.CSV, delimiter=";", encoding="latin-1")

    assert records[0].fields == {"case": "C1", "activity": "Prüfen", "när": "x"}
    assert source_fields(path, SourceFormat.CSV, CsvOptions(delimiter=";", encoding="latin-1")) == [
        "case",
        "activity",
        "när",
    ]


def test_csv_wrong_field_counts_are_record_level_problems() -> None:
    records = _records(NEGATIVE / "malformed.csv", SourceFormat.CSV)

    assert len(records) == 7
    assert [r.sequence for r in records if r.error == "wrong_field_count"] == [6]


def test_csv_duplicate_columns_are_refused(tmp_path: Path) -> None:
    path = tmp_path / "dup.csv"
    path.write_text("case,case\nA,B\n")

    with pytest.raises(SourceError, match="duplicate_column"):
        _records(path, SourceFormat.CSV)


def test_csv_in_the_wrong_encoding_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "latin.csv"
    path.write_bytes("case,activity\nC1,Prüfen\n".encode("latin-1"))

    with pytest.raises(SourceError, match="decoding_error"):
        _records(path, SourceFormat.CSV)


def test_record_limit_is_enforced(tmp_path: Path) -> None:
    path = tmp_path / "many.csv"
    path.write_text("case,activity\n" + "C,A\n" * 11)

    with pytest.raises(SourceError, match="too_many_records"):
        list(iter_records(path, SourceFormat.CSV, CsvOptions(), Limits(10, 8)))


# --- JSON -----------------------------------------------------------------------------


@pytest.mark.parametrize("chunk_size", [1, 3, 7, 64, 1 << 16])
def test_json_array_streaming_is_independent_of_chunk_boundaries(chunk_size: int) -> None:
    values = [{"n": 12345, "s": "x,]}"}, [], 0.5, "tail", {"nested": {"a": [1, 2]}}]
    stream = io.StringIO(" [" + ", ".join(json.dumps(v) for v in values) + "] \n")

    assert list(iter_json_array(stream, chunk_size)) == values


@pytest.mark.parametrize(
    "document", ["", "{}", "[1, 2", "[1 2]", "[1,]", "[1] trailing", '[{"a": }]']
)
def test_invalid_json_arrays_are_refused(document: str) -> None:
    with pytest.raises(SourceError):
        list(iter_json_array(io.StringIO(document), 4))


def test_empty_json_array_has_no_records() -> None:
    assert list(iter_json_array(io.StringIO("[ ]"))) == []


def test_json_records_must_be_objects_within_the_nesting_limit(tmp_path: Path) -> None:
    deep: dict[str, Any] = {}
    node = deep
    for _ in range(20):
        node["x"] = {}
        node = node["x"]
    path = tmp_path / "records.json"
    path.write_text(json.dumps([{"case": "C1"}, 42, deep]))

    records = _records(path, SourceFormat.JSON)

    assert [(r.sequence, r.error) for r in records] == [
        (1, None),
        (2, "record_not_object"),
        (3, "nesting_too_deep"),
    ]


def test_truncated_json_is_refused() -> None:
    with pytest.raises(SourceError, match="malformed_json"):
        _records(NEGATIVE / "truncated.json", SourceFormat.JSON)


# --- XES ------------------------------------------------------------------------------


def test_xes_flattens_trace_and_event_attributes_with_types(tmp_path: Path) -> None:
    path = tmp_path / "log.xes"
    path.write_text(
        """<?xml version="1.0"?>
<log xmlns="http://www.xes-standard.org/">
  <trace>
    <event>
      <string key="concept:name" value="A"/>
      <int key="cost" value="7"/>
      <boolean key="urgent" value="true"/>
      <list key="tags"><values>
        <string key="t" value="x"/><float key="f" value="1.5"/>
      </values></list>
    </event>
    <string key="concept:name" value="case-1"/>
  </trace>
</log>"""
    )

    (record,) = _records(path, SourceFormat.XES)

    # The trace attribute appears after the event and still applies to it.
    assert record.fields == {
        "case:concept:name": "case-1",
        "concept:name": "A",
        "cost": 7,
        "urgent": True,
        "tags": ["x", 1.5],
    }


@pytest.mark.parametrize("fixture", ["xxe.xes", "billion-laughs.xes"])
def test_xml_entity_attacks_are_refused_before_parsing_content(fixture: str) -> None:
    with pytest.raises(SourceError) as raised:
        _records(NEGATIVE / fixture, SourceFormat.XES)

    assert raised.value.code == "xml_forbidden_construct"
    assert "passwd" not in raised.value.detail


def test_xes_nesting_is_bounded(tmp_path: Path) -> None:
    inner = '<string key="leaf" value="x"/>'
    for level in range(15):
        inner = f'<container key="c{level}">{inner}</container>'
    path = tmp_path / "deep.xes"
    path.write_text(f"<log><trace><event>{inner}</event></trace></log>")

    with pytest.raises(SourceError, match="nesting_too_deep"):
        _records(path, SourceFormat.XES)


def test_xes_root_must_be_log(tmp_path: Path) -> None:
    path = tmp_path / "html.xes"
    path.write_text("<html><body/></html>")

    with pytest.raises(SourceError, match="malformed_xes"):
        _records(path, SourceFormat.XES)


# --- review regressions ---------------------------------------------------------------


def test_a_header_in_the_wrong_encoding_is_a_source_error_not_a_crash(tmp_path: Path) -> None:
    path = tmp_path / "latin-header.csv"
    path.write_bytes("caso,atividade,descrição\nC1,A,x\n".encode("latin-1"))

    with pytest.raises(SourceError, match="decoding_error"):
        source_fields(path, SourceFormat.CSV, CsvOptions())


def test_an_oversized_or_unterminated_json_record_is_refused_early() -> None:
    from pulse.modules.ingestion.sources import MAX_JSON_RECORD_CHARS  # noqa: PLC0415

    document = '[{"case": "' + "x" * (MAX_JSON_RECORD_CHARS + 10)  # never closes
    with pytest.raises(SourceError, match="record_too_large"):
        list(iter_json_array(io.StringIO(document), 1 << 16))


def test_a_top_level_json_object_is_detected_as_json_and_explained() -> None:
    assert detect_format(b'{"events": []}') is SourceFormat.JSON
    with pytest.raises(SourceError, match="array of records"):
        list(iter_json_array(io.StringIO('{"events": []}')))


def test_xes_events_outside_traces_and_bad_typed_values_are_reported(tmp_path: Path) -> None:
    path = tmp_path / "odd.xes"
    path.write_text(
        """<log>
  <event><string key="concept:name" value="orphan"/></event>
  <trace>
    <string key="concept:name" value="c1"/>
    <event><int key="cost" value="not-a-number"/></event>
    <event><string key="concept:name" value="ok"/></event>
  </trace>
</log>"""
    )

    records = _records(path, SourceFormat.XES)

    assert [(r.sequence, r.error) for r in records] == [
        (1, "event_outside_trace"),
        (2, "invalid_value_type"),
        (3, None),
    ]
