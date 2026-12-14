"""From source records to canonical events (semantics in ADR-0014).

Each record becomes exactly one ``CanonicalEvent`` or a list of ``Rejection``s, one per
problem found. Nothing is dropped silently and nothing is guessed:

* identifiers (case, activity, resource) are trimmed; empty after trimming means missing;
* a timestamp without a UTC offset needs a declared ``assume_timezone``; it is never
  guessed. A local time that a DST transition skips is rejected. A time that occurs twice
  is resolved to its first occurrence and counted as a warning;
* attribute values keep their source types (CSV values stay strings); empty values are
  omitted rather than stored as empty strings.
"""

import json
import math
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from zoneinfo import ZoneInfo

from pulse.modules.event_logs.service import Lifecycle
from pulse.modules.ingestion.options import FieldMapping

_LIFECYCLES = frozenset(member.value for member in Lifecycle)
# NUL and unpaired surrogates cannot be stored by PostgreSQL (text or JSONB).
_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")


def _storable(value: Any) -> bool:
    """True if every string inside ``value`` (keys included) can be stored."""
    if isinstance(value, str):
        return _UNSTORABLE.search(value) is None
    if isinstance(value, dict):
        return all(_storable(key) and _storable(item) for key, item in value.items())
    if isinstance(value, list):
        return all(_storable(item) for item in value)
    return True


class Reason(StrEnum):
    """Stable rejection codes; the API and the quality report use them verbatim."""

    EMPTY_RECORD = "empty_record"
    WRONG_FIELD_COUNT = "wrong_field_count"
    RECORD_NOT_OBJECT = "record_not_object"
    NESTING_TOO_DEEP = "nesting_too_deep"
    MISSING_REQUIRED_FIELD = "missing_required_field"
    INVALID_VALUE_TYPE = "invalid_value_type"
    FIELD_TOO_LONG = "field_too_long"
    INVALID_TIMESTAMP = "invalid_timestamp"
    TIMESTAMP_WITHOUT_TIMEZONE = "timestamp_without_timezone"
    NONEXISTENT_LOCAL_TIME = "nonexistent_local_time"
    INVALID_LIFECYCLE = "invalid_lifecycle"
    INVALID_CHARACTER = "invalid_character"
    EVENT_OUTSIDE_TRACE = "event_outside_trace"


@dataclass(frozen=True)
class Rejection:
    source_sequence: int
    reason: Reason
    field: str = ""  # empty for record-level reasons


@dataclass(frozen=True)
class CanonicalEvent:
    source_sequence: int
    case_id: str
    activity: str
    timestamp: datetime  # timezone-aware, UTC
    resource: str | None
    lifecycle: str | None
    attributes: dict[str, Any] | None

    def attributes_json(self) -> str | None:
        """Canonical JSON (sorted keys) so equal attributes always serialise equally."""
        if self.attributes is None:
            return None
        return json.dumps(
            self.attributes, sort_keys=True, ensure_ascii=False, separators=(",", ":")
        )


@dataclass
class Warnings:
    assumed_timezone: int = 0
    ambiguous_local_time: int = 0
    samples: dict[str, list[int]] = field(default_factory=dict)

    def note(self, code: str, sequence: int) -> None:
        bucket = self.samples.setdefault(code, [])
        if len(bucket) < 20:
            bucket.append(sequence)


class Normalizer:
    def __init__(
        self,
        mapping: FieldMapping,
        *,
        timestamp_format: str | None,
        assume_timezone: str | None,
        max_field_length: int,
    ) -> None:
        self.mapping = mapping
        self.timestamp_format = timestamp_format
        self.zone = ZoneInfo(assume_timezone) if assume_timezone else None
        self.max_field_length = max_field_length
        self.warnings = Warnings()

    def normalize(
        self, sequence: int, fields: dict[str, Any], record_error: str | None = None
    ) -> CanonicalEvent | list[Rejection]:
        if record_error is not None:
            return [Rejection(sequence, Reason(record_error))]
        rejections: list[Rejection] = []
        mapping = self.mapping

        case_id = self._identifier(sequence, fields, mapping.case_id, rejections, required=True)
        activity = self._identifier(sequence, fields, mapping.activity, rejections, required=True)
        timestamp = self._timestamp(sequence, fields, mapping.timestamp, rejections)
        resource = (
            self._identifier(sequence, fields, mapping.resource, rejections, required=False)
            if mapping.resource
            else None
        )
        lifecycle = self._lifecycle(sequence, fields, mapping.lifecycle, rejections)
        attributes = self._attributes(sequence, fields, rejections)

        if rejections:
            return rejections
        assert case_id is not None  # noqa: S101  # guaranteed: required fields rejected above
        assert activity is not None  # noqa: S101
        assert timestamp is not None  # noqa: S101
        return CanonicalEvent(
            sequence, case_id, activity, timestamp, resource, lifecycle, attributes
        )

    # --- fields ---------------------------------------------------------------------------

    def _identifier(
        self,
        sequence: int,
        fields: dict[str, Any],
        name: str,
        rejections: list[Rejection],
        *,
        required: bool,
    ) -> str | None:
        value = fields.get(name)
        if isinstance(value, bool | dict | list) or (
            isinstance(value, float) and not math.isfinite(value)
        ):
            rejections.append(Rejection(sequence, Reason.INVALID_VALUE_TYPE, name))
            return None
        text = "" if value is None else str(value).strip()
        if not _storable(text):
            rejections.append(Rejection(sequence, Reason.INVALID_CHARACTER, name))
            return None
        if not text:
            if required:
                rejections.append(Rejection(sequence, Reason.MISSING_REQUIRED_FIELD, name))
            return None
        if len(text) > self.max_field_length:
            rejections.append(Rejection(sequence, Reason.FIELD_TOO_LONG, name))
            return None
        return text

    def _timestamp(
        self, sequence: int, fields: dict[str, Any], name: str, rejections: list[Rejection]
    ) -> datetime | None:
        value = fields.get(name)
        if value is None or (isinstance(value, str) and not value.strip()):
            rejections.append(Rejection(sequence, Reason.MISSING_REQUIRED_FIELD, name))
            return None
        if not isinstance(value, str):  # numbers are ambiguous (seconds? milliseconds?)
            rejections.append(Rejection(sequence, Reason.INVALID_TIMESTAMP, name))
            return None
        text = value.strip()
        if len(text) > 64:
            rejections.append(Rejection(sequence, Reason.FIELD_TOO_LONG, name))
            return None
        try:
            parsed = (
                datetime.strptime(text, self.timestamp_format)  # zone handled below
                if self.timestamp_format
                else datetime.fromisoformat(text)
            )
            if parsed.tzinfo is not None:
                return parsed.astimezone(UTC)
        except (ValueError, OverflowError):  # unparseable, or outside year 1..9999 in UTC
            rejections.append(Rejection(sequence, Reason.INVALID_TIMESTAMP, name))
            return None
        if self.zone is None:
            rejections.append(Rejection(sequence, Reason.TIMESTAMP_WITHOUT_TIMEZONE, name))
            return None
        return self._localize(sequence, parsed, self.zone, name, rejections)

    def _localize(
        self,
        sequence: int,
        parsed: datetime,
        zone: ZoneInfo,
        name: str,
        rejections: list[Rejection],
    ) -> datetime | None:
        """Read a naive time in the declared zone; refuse times a DST change skips."""
        local = parsed.replace(tzinfo=zone)
        try:
            round_trip = local.astimezone(UTC).astimezone(zone).replace(tzinfo=None)
        except OverflowError:
            rejections.append(Rejection(sequence, Reason.INVALID_TIMESTAMP, name))
            return None
        if round_trip != parsed:
            rejections.append(Rejection(sequence, Reason.NONEXISTENT_LOCAL_TIME, name))
            return None
        if local.utcoffset() != local.replace(fold=1).utcoffset():
            self.warnings.ambiguous_local_time += 1
            self.warnings.note("ambiguous_local_time", sequence)
        self.warnings.assumed_timezone += 1
        return local.astimezone(UTC)

    def _lifecycle(
        self, sequence: int, fields: dict[str, Any], name: str | None, rejections: list[Rejection]
    ) -> str | None:
        if name is None:
            return None
        value = fields.get(name)
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        text = str(value).strip().lower() if isinstance(value, str | int) else ""
        if text not in _LIFECYCLES:
            rejections.append(Rejection(sequence, Reason.INVALID_LIFECYCLE, name))
            return None
        return text

    def _attributes(
        self, sequence: int, fields: dict[str, Any], rejections: list[Rejection]
    ) -> dict[str, Any] | None:
        attributes: dict[str, Any] = {}
        for name in self.mapping.attributes:
            value = fields.get(name)
            if value is None or (isinstance(value, str) and not value.strip()):
                continue
            if isinstance(value, str) and len(value) > self.max_field_length:
                rejections.append(Rejection(sequence, Reason.FIELD_TOO_LONG, name))
                continue
            if not _storable(value):
                rejections.append(Rejection(sequence, Reason.INVALID_CHARACTER, name))
                continue
            try:
                # JSON has no NaN/Infinity; PostgreSQL would refuse them at publication.
                encoded = json.dumps(value, allow_nan=False)
            except ValueError:
                rejections.append(Rejection(sequence, Reason.INVALID_VALUE_TYPE, name))
                continue
            if isinstance(value, dict | list) and len(encoded) > self.max_field_length:
                rejections.append(Rejection(sequence, Reason.FIELD_TOO_LONG, name))
                continue
            attributes[name] = value
        return attributes or None
