"""Case filters in their one normalised form (ADR-0041).

Two filters that mean the same are equal and have the same canonical form, however they were
written: times are whole microseconds since the Unix epoch, and names are sorted by their UTF-8
bytes, without duplicates. What cannot be normalised without changing its meaning is refused.

A filter's outcome for a case is not decided here: it is one SQL expression, and the comparison
receives the outcomes. Whether a name is an activity of the grouping is not known here either.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

# Any change of meaning is a new version, and every version that a stored comparison uses stays.
FILTER_VERSION = 1

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MICROSECOND = timedelta(microseconds=1)
_FIRST_US = (datetime.min.replace(tzinfo=UTC) - _EPOCH) // _MICROSECOND
_LAST_US = (datetime.max.replace(tzinfo=UTC) - _EPOCH) // _MICROSECOND
_PARTS = frozenset({"period", "starts_with", "ends_with"})
_ENDS = frozenset({"from", "to"})
# RFC 3339, with the offset optional so that a missing one can be named. ASCII digits only.
_TIMESTAMP = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt]([0-9]{2}):([0-9]{2}):([0-9]{2})"
    r"(?:\.([0-9]+))?"
    r"([Zz]|([+-])([0-9]{2}):([0-9]{2}))?"
)


class InvalidCaseFilterError(ValueError):
    """A filter that has no normalised form. The message never holds a submitted value."""


@dataclass(frozen=True)
class CaseFilter:
    """A case is selected when it satisfies every part that is not null.

    The period is ``[from_us, to_us)`` over case starts. The names are normalised here, so that
    no filter exists in another form.
    """

    from_us: int | None = None
    to_us: int | None = None
    starts_with: tuple[str, ...] | None = None
    ends_with: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        _check_time(self.from_us)
        _check_time(self.to_us)
        if self.from_us is not None and self.to_us is not None and self.from_us >= self.to_us:
            raise InvalidCaseFilterError("the start of a period has to be before its end")
        object.__setattr__(self, "starts_with", _names(self.starts_with))
        object.__setattr__(self, "ends_with", _names(self.ends_with))

    @classmethod
    def parse(cls, given: object) -> "CaseFilter":
        """A filter as it is requested: a ``period`` with RFC 3339 times, and lists of names."""
        if not isinstance(given, Mapping):
            raise InvalidCaseFilterError("a filter has to be an object with named parts")
        if not _PARTS.issuperset(given):
            raise InvalidCaseFilterError("a filter has a part that is not known")
        period = given.get("period")
        if period is None:
            period = {}
        if not isinstance(period, Mapping) or not _ENDS.issuperset(period):
            raise InvalidCaseFilterError("a period has the members from and to, and no other")
        start, end = period.get("from"), period.get("to")
        return cls(
            from_us=None if start is None else microseconds(start),
            to_us=None if end is None else microseconds(end),
            starts_with=given.get("starts_with"),
            ends_with=given.get("ends_with"),
        )

    @classmethod
    def from_canonical(cls, stored: object) -> "CaseFilter":
        """The filter with exactly this canonical form, as a job or a comparison stores it."""
        if not isinstance(stored, Mapping) or stored.get("version") != FILTER_VERSION:
            raise InvalidCaseFilterError("a filter of a version that is not known")
        period = stored.get("period")
        if period is None:
            period = {}
        if not isinstance(period, Mapping):
            raise InvalidCaseFilterError("a stored filter that is not in its canonical form")
        restored = cls(
            from_us=period.get("from_us"),
            to_us=period.get("to_us"),
            starts_with=stored.get("starts_with"),
            ends_with=stored.get("ends_with"),
        )
        if restored.canonical() != stored:
            raise InvalidCaseFilterError("a stored filter that is not in its canonical form")
        return restored

    def canonical(self) -> dict[str, Any]:
        """What enters a comparison's identity and is stored with it."""
        has_period = self.from_us is not None or self.to_us is not None
        return {
            "ends_with": None if self.ends_with is None else list(self.ends_with),
            "period": {"from_us": self.from_us, "to_us": self.to_us} if has_period else None,
            "starts_with": None if self.starts_with is None else list(self.starts_with),
            "version": FILTER_VERSION,
        }


def microseconds(timestamp: object) -> int:
    """An RFC 3339 timestamp with an offset, as whole microseconds since the Unix epoch."""
    found = _TIMESTAMP.fullmatch(timestamp) if isinstance(timestamp, str) else None
    if found is None:
        raise InvalidCaseFilterError("a time is not an RFC 3339 timestamp")
    *fields, fraction, offset, sign, hours, minutes = found.groups()
    if offset is None:
        raise InvalidCaseFilterError("a time has no offset from UTC")
    fraction = fraction or ""
    if len(fraction) > 6:
        raise InvalidCaseFilterError("a time has more than six fractional digits")
    ahead = timedelta(hours=int(hours or 0), minutes=int(minutes or 0))
    if int(minutes or 0) > 59:
        raise InvalidCaseFilterError("a time does not exist")
    try:
        year, month, day, hour, minute, second = map(int, fields)
        zone = timezone(-ahead if sign == "-" else ahead)
        micros = int(fraction.ljust(6, "0"))
        local = datetime(year, month, day, hour, minute, second, micros, tzinfo=zone)
        # Also refuses an instant that has no year from 1 to 9999 in UTC: it could not be shown.
        moment = local.astimezone(UTC)
    except (ValueError, OverflowError):
        raise InvalidCaseFilterError("a time does not exist") from None
    return (moment - _EPOCH) // _MICROSECOND


def reads_as_change(a: CaseFilter, b: CaseFilter) -> bool:
    """Whether "only in B" may be called new, and "only in A" disappeared.

    Both filters need a period, A's ending no later than B's begins, and the same conditions on
    steps. Otherwise a variant that was only filtered out would read as new.
    """
    return (
        a.to_us is not None
        and b.from_us is not None
        and a.to_us <= b.from_us
        and (a.starts_with, a.ends_with) == (b.starts_with, b.ends_with)
    )


def _check_time(time: object) -> None:
    """An end of a period is open, or whole microseconds in a year from 1 to 9999 in UTC."""
    if time is None:
        return
    if type(time) is not int:  # a bool is an int to isinstance
        raise InvalidCaseFilterError("a time is not a whole number of microseconds")
    if not _FIRST_US <= time <= _LAST_US:
        raise InvalidCaseFilterError("a time does not exist")


def _names(given: Iterable[object] | None) -> tuple[str, ...] | None:
    if given is None:
        return None
    if isinstance(given, str | bytes) or not isinstance(given, Iterable):
        raise InvalidCaseFilterError("activity names have to be a list")
    encoded: set[bytes] = set()
    for name in given:
        if not isinstance(name, str):
            raise InvalidCaseFilterError("an activity name is not text")
        try:
            encoded.add(name.encode())
        except UnicodeEncodeError:
            raise InvalidCaseFilterError("an activity name is not valid Unicode text") from None
    if not encoded:
        raise InvalidCaseFilterError("an empty list of activities would select nothing")
    return tuple(name.decode() for name in sorted(encoded))
