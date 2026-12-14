"""Reading source files into records, safely and with bounded memory.

* The format is detected from the content, never from the file name. A declared format
  must agree with the content.
* Every reader streams: memory does not grow with file size, except for the records the
  caller keeps.
* XES is parsed with DTDs, entities and external references forbidden, so XML external
  entity attacks and entity expansion ("billion laughs") fail before they start.
* File-level problems raise ``SourceError`` with a stable code. Record-level problems are
  attached to the record, so the caller can report them per record.
"""

import codecs
import csv
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Final
from xml.etree.ElementTree import Element, ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import iterparse

from pulse.modules.event_logs.service import SourceFormat
from pulse.modules.ingestion.options import CsvOptions

PARSER_VERSION: Final = "pulse-ingest/1"
SNIFF_BYTES: Final = 8192
# A single JSON record larger than this cannot be valid event data; refusing it keeps
# the streaming reader's memory and CPU bounded even on malformed input.
MAX_JSON_RECORD_CHARS: Final = 1 << 20

_COMPRESSED_MAGIC: Final = (
    b"\x1f\x8b",  # gzip
    b"PK\x03\x04",  # zip
    b"BZh",  # bzip2
    b"\xfd7zXZ\x00",  # xz
    b"\x28\xb5\x2f\xfd",  # zstd
)
_UTF16_BOMS: Final = (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)
_NUMBER_CHARS: Final = frozenset("0123456789.eE+-")


class SourceError(Exception):
    """The source as a whole cannot be read. ``detail`` never contains source content."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class SourceRecord:
    sequence: int  # 1-based position in the source
    fields: dict[str, Any] = field(default_factory=dict)
    error: str | None = None  # record-level problem found while reading


@dataclass(frozen=True)
class Limits:
    max_records: int
    max_nesting_depth: int


def detect_format(head: bytes, csv_encoding: str = "utf-8") -> SourceFormat:
    """Classify a source by its first bytes."""
    if any(head.startswith(magic) for magic in _COMPRESSED_MAGIC):
        raise SourceError("compressed_not_supported", "compressed files are not accepted")
    utf16 = head.startswith(_UTF16_BOMS) or csv_encoding == "utf-16"
    if b"\x00" in head and not utf16:
        raise SourceError("unsupported_content", "the file looks binary, not text")
    encoding = "utf-16" if utf16 else "utf-8"
    text = head.decode(encoding, errors="ignore").lstrip("﻿ \t\r\n")
    if not text:
        raise SourceError("empty_source", "the file is empty")
    if text.startswith("<"):
        return SourceFormat.XES
    if text.startswith(("[", "{")):  # a top-level object is refused by the JSON reader
        return SourceFormat.JSON
    return SourceFormat.CSV


def iter_records(
    path: Path, source_format: SourceFormat, csv_options: CsvOptions, limits: Limits
) -> Iterator[SourceRecord]:
    readers = {
        SourceFormat.CSV: lambda: _iter_csv(path, csv_options, limits),
        SourceFormat.JSON: lambda: _iter_json(path, limits),
        SourceFormat.XES: lambda: _iter_xes(path, limits),
    }
    for count, record in enumerate(readers[source_format](), start=1):
        if count > limits.max_records:
            raise SourceError(
                "too_many_records", f"the source has more than {limits.max_records} records"
            )
        yield record


def source_fields(path: Path, source_format: SourceFormat, csv_options: CsvOptions) -> list[str]:
    """Column names of a CSV source (empty for schema-less formats)."""
    if source_format is not SourceFormat.CSV:
        return []
    try:
        with path.open(encoding=csv_options.encoding, newline="") as handle:
            return _read_header(csv.reader(handle, **_csv_dialect(csv_options)))
    except UnicodeDecodeError:
        msg = f"the file is not valid {csv_options.encoding} text"
        raise SourceError("decoding_error", msg) from None
    except csv.Error:
        raise SourceError("malformed_csv", "the header row cannot be read") from None


# --- CSV ------------------------------------------------------------------------------------


def _csv_dialect(options: CsvOptions) -> dict[str, Any]:
    return {"delimiter": options.delimiter, "quotechar": options.quote_char, "strict": True}


def _read_header(reader: Any) -> list[str]:
    try:
        header: list[str] = next(reader)
    except StopIteration:
        raise SourceError("empty_source", "the file has no header row") from None
    header = [name.lstrip("﻿") for name in header]
    if any(not name.strip() for name in header):
        raise SourceError("malformed_csv", "the header row has an empty column name")
    duplicates = sorted({name for name in header if header.count(name) > 1})
    if duplicates:
        raise SourceError("duplicate_column", f"{len(duplicates)} column name(s) repeat")
    return header


def _iter_csv(path: Path, options: CsvOptions, limits: Limits) -> Iterator[SourceRecord]:
    del limits  # CSV values are flat; the record limit is applied by the caller.
    try:
        with path.open(encoding=options.encoding, newline="") as handle:
            reader = csv.reader(handle, **_csv_dialect(options))
            header = _read_header(reader)
            for sequence, row in enumerate(reader, start=1):
                if not row:  # blank line
                    yield SourceRecord(sequence, error="empty_record")
                elif len(row) != len(header):
                    yield SourceRecord(sequence, error="wrong_field_count")
                else:
                    yield SourceRecord(sequence, dict(zip(header, row, strict=True)))
    except UnicodeDecodeError:
        raise SourceError(
            "decoding_error", f"the file is not valid {options.encoding} text"
        ) from None
    except csv.Error as exc:
        raise SourceError("malformed_csv", f"unreadable CSV near line {reader.line_num}") from exc


# --- JSON -----------------------------------------------------------------------------------


def _depth(value: Any, limit: int, level: int = 1) -> bool:
    """True if ``value`` nests no deeper than ``limit`` levels."""
    if level > limit:
        return False
    if isinstance(value, dict):
        return all(_depth(item, limit, level + 1) for item in value.values())
    if isinstance(value, list):
        return all(_depth(item, limit, level + 1) for item in value)
    return True


def iter_json_array(stream: io.TextIOBase, chunk_size: int = 1 << 16) -> Iterator[Any]:
    """Stream the elements of a top-level JSON array without loading the whole document."""
    decoder = json.JSONDecoder()
    buffer = ""
    position = 0
    eof = False

    def fill() -> bool:
        nonlocal buffer, position, eof
        chunk = stream.read(chunk_size)
        if not chunk:
            eof = True
            return False
        buffer = buffer[position:] + chunk
        position = 0
        return True

    def skip_whitespace() -> str:
        nonlocal position
        while True:
            while position < len(buffer) and buffer[position] in " \t\r\n﻿":
                position += 1
            if position < len(buffer) or not fill():
                return buffer[position] if position < len(buffer) else ""

    if skip_whitespace() != "[":
        raise SourceError("malformed_json", "a JSON source must be an array of records")
    position += 1
    expect_value = True
    count = 0
    while True:
        char = skip_whitespace()
        if char == "":
            raise SourceError("malformed_json", "the JSON array is not closed")
        if char == "]":
            if expect_value and count > 0:
                raise SourceError("malformed_json", "a trailing ',' before ']'")
            position += 1
            break
        if not expect_value:
            if char != ",":
                raise SourceError("malformed_json", "expected ',' between records")
            position += 1
            expect_value = True
            continue
        while True:
            try:
                value, end = decoder.raw_decode(buffer, position)
            except json.JSONDecodeError:
                if len(buffer) - position > MAX_JSON_RECORD_CHARS:
                    msg = (
                        f"a record exceeds {MAX_JSON_RECORD_CHARS} characters or is not valid JSON"
                    )
                    raise SourceError("record_too_large", msg) from None
                if eof or not fill():
                    raise SourceError("malformed_json", "a record is not valid JSON") from None
                continue
            except RecursionError:
                raise SourceError("nesting_too_deep", "a record nests too deeply") from None
            # A number is complete only once a delimiter follows it ("0" may become "0.5").
            if (
                isinstance(value, int | float)
                and not isinstance(value, bool)
                and (end == len(buffer) or buffer[end] in _NUMBER_CHARS)
                and not eof
                and fill()
            ):
                continue
            break
        position = end
        expect_value = False
        count += 1
        yield value
    if skip_whitespace() != "":
        raise SourceError("malformed_json", "unexpected content after the JSON array")


def _iter_json(path: Path, limits: Limits) -> Iterator[SourceRecord]:
    try:
        with path.open(encoding="utf-8-sig") as handle:
            for sequence, value in enumerate(iter_json_array(handle), start=1):
                if not isinstance(value, dict):
                    yield SourceRecord(sequence, error="record_not_object")
                elif not _depth(value, limits.max_nesting_depth):
                    yield SourceRecord(sequence, error="nesting_too_deep")
                else:
                    yield SourceRecord(sequence, value)
    except UnicodeDecodeError:
        raise SourceError("decoding_error", "JSON sources must be UTF-8") from None


# --- XES ------------------------------------------------------------------------------------

_ATTRIBUTE_TAGS: Final = frozenset(
    {"string", "date", "int", "float", "boolean", "id", "list", "container"}
)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _xes_value(element: Element) -> Any:
    kind = _local(element.tag)
    raw = element.get("value")
    if kind == "int":
        return int(raw) if raw is not None else None
    if kind == "float":
        return float(raw) if raw is not None else None
    if kind == "boolean":
        return raw == "true" if raw is not None else None
    if kind == "list":
        values = next((child for child in element if _local(child.tag) == "values"), element)
        return [_xes_value(child) for child in values if _local(child.tag) in _ATTRIBUTE_TAGS]
    if kind == "container":
        return {
            child.get("key", ""): _xes_value(child)
            for child in element
            if _local(child.tag) in _ATTRIBUTE_TAGS
        }
    return raw  # string, id, date (normalised later)


def _event_fields(element: Element) -> tuple[dict[str, Any], str | None]:
    try:
        fields = {
            child.get("key", ""): _xes_value(child)
            for child in element
            if _local(child.tag) in _ATTRIBUTE_TAGS
        }
    except (ValueError, TypeError):
        return {}, "invalid_value_type"
    return fields, None


def _trace_records(
    events: list[tuple[int, dict[str, Any], str | None]],
    trace_fields: dict[str, Any],
    trace_error: str | None,
) -> Iterator[SourceRecord]:
    for sequence, fields, error in events:
        problem = error or trace_error
        if problem:
            yield SourceRecord(sequence, error=problem)
        else:
            yield SourceRecord(sequence, {**trace_fields, **fields})


def _iter_xes(path: Path, limits: Limits) -> Iterator[SourceRecord]:
    stack: list[str] = []
    root: Element | None = None
    trace_fields: dict[str, Any] = {}
    # Events wait until their trace closes, so trace attributes written after the events
    # still apply. Memory is bounded by the largest trace, not by the file.
    trace_events: list[tuple[int, dict[str, Any], str | None]] = []
    trace_error: str | None = None
    sequence = 0
    try:
        with path.open("rb") as handle:
            for event, element in iterparse(handle, events=("start", "end"), forbid_dtd=True):
                tag = _local(element.tag)
                if event == "start":
                    if root is None:
                        root = element
                        if tag != "log":
                            raise SourceError("malformed_xes", "the XML root element is not <log>")
                    stack.append(tag)
                    if len(stack) > limits.max_nesting_depth + 3:
                        raise SourceError("nesting_too_deep", "XES attributes nest too deeply")
                    if tag == "trace":
                        trace_fields, trace_events, trace_error = {}, [], None
                    continue
                stack.pop()
                parent = stack[-1] if stack else None
                if tag in _ATTRIBUTE_TAGS and parent == "trace":
                    try:
                        trace_fields[f"case:{element.get('key', '')}"] = _xes_value(element)
                    except (ValueError, TypeError):
                        trace_error = "invalid_value_type"
                elif tag == "event" and parent == "log":  # belongs to no case: reported
                    sequence += 1
                    element.clear()
                    yield SourceRecord(sequence, error="event_outside_trace")
                elif tag == "event" and parent == "trace":
                    sequence += 1
                    fields, error = _event_fields(element)
                    element.clear()
                    trace_events.append((sequence, fields, error))
                elif tag == "trace":
                    yield from _trace_records(trace_events, trace_fields, trace_error)
                    trace_events = []
                    if root is not None:
                        root.clear()  # processed traces are no longer needed
    except DefusedXmlException:
        raise SourceError(
            "xml_forbidden_construct", "DTDs, entities and external references are not allowed"
        ) from None
    except ParseError as exc:
        line = exc.position[0] if exc.position else "?"
        raise SourceError("malformed_xes", f"invalid XML near line {line}") from None


def open_head(path: Path) -> bytes:
    with path.open("rb") as handle:
        return handle.read(SNIFF_BYTES)
