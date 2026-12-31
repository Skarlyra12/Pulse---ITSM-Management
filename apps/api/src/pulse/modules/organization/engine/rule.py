"""Reading an SLA rule document (ADR-0049): refusals, canonical form and identity.

Bytes and limits in; a ``Rule`` out, or ``RuleRefused``. ``read_canonical`` reads a stored
canonical document again, without limits.

The eleven rules run in their order, each over the whole document before the next, and within a
rule the first failure in document order answers. No answer holds a submitted value.
"""

import contextlib
import hashlib
import json
import re
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from pulse.modules.organization.engine.canonical import canonical_json

FORMAT = "pulse-sla-rule"
FORMAT_VERSION = 1
MAX_NAME_LENGTH = 200
MAX_ATTRIBUTE_LENGTH = 255
MAX_CONDITIONS = 4
MAX_VALUES = 50
MAX_WITHIN_SECONDS = 315_360_000


@dataclass(frozen=True)
class RuleLimits:
    """The two limits of an import that follow a setting. The others belong to the format."""

    max_bytes: int
    max_field_length: int


class RuleRefused(Exception):  # noqa: N818 - the name of the plan's fixed interface
    """A document that rule ``rule`` refuses. A member that the rule does not have is ``None``,
    and ``position`` is a JSON Pointer that holds the format's own members and indexes only."""

    def __init__(
        self,
        rule: str,
        limit: int | None = None,
        count: int | None = None,
        position: str | None = None,
    ) -> None:
        super().__init__(rule)
        self.rule = rule
        self.limit = limit
        self.count = count
        self.position = position


@dataclass(frozen=True)
class Condition:
    """The attribute has to have one of the values, compared as text."""

    attribute: str = field(repr=False)
    values: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True)
class Rule:
    """An accepted document. The conditions, and the values of each, are in the order of the
    canonical document, so a rule and the same rule read again from the store are equal."""

    name: str = field(repr=False)
    canonical: bytes = field(repr=False)
    checksum: str
    conditions: tuple[Condition, ...]
    start: str = field(repr=False)
    end: str = field(repr=False)
    within_seconds: int


# --- Rules 1 and 2 ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class _Object:
    """A JSON object as written: its members in text order."""

    members: list[tuple[str, Any]]


@dataclass(frozen=True, slots=True)
class _Number:
    """A JSON number, kept as written: ``1``, ``1.0`` and ``1e0`` differ (rules 5 and 10)."""

    text: str


# One token of RFC 8259, with the white space before it. A string has its shape checked here, and
# its escapes when it is read.
_TOKEN = re.compile(
    r"[ \t\n\r]*+(?:"
    r'(?P<string>"(?:[^"\\\x00-\x1f]++|\\.)*+")'
    r"|(?P<number>-?(?:0|[1-9][0-9]*+)(?:\.[0-9]++)?(?:[eE][+-]?[0-9]++)?)"
    r"|(?P<word>true|false|null)"
    r"|(?P<mark>[\[\]{},:]))"
)
_WORDS: Mapping[str, bool | None] = {"true": True, "false": False, "null": None}
_CLOSING: Mapping[str, str] = {"[": "]", "{": "}"}
_END = "end"


class _NotJsonError(Exception):
    """The text is not one JSON value."""


def _tokens(text: str) -> Iterator[tuple[str, Any]]:
    """The kind and the value of every token. A mark is its own kind; a string is a ``string``,
    a number or a word a ``value``; and ``_END`` comes last."""
    at, end = 0, len(text.rstrip(" \t\n\r"))
    while at < end:
        found = _TOKEN.match(text, at)
        if found is None:
            raise _NotJsonError
        at = found.end()
        group = found.lastgroup or ""
        token = found.group(group)
        if group == "mark":
            yield token, None
        elif group == "string":
            yield "string", _string(token)
        elif group == "number":
            yield "value", _Number(token)
        else:
            yield "value", _WORDS[token]
    yield _END, None


def _string(token: str) -> str:
    read: list[str] = []
    with contextlib.suppress(ValueError):
        read.append(json.loads(token))
    if not read:
        raise _NotJsonError
    return read[0]


@dataclass(slots=True)
class _Open:
    """An array or an object whose end has not been read."""

    closing: str
    content: list[Any]
    name: str = ""  # of the member whose value comes next, in an object

    def add(self, value: Any) -> None:
        self.content.append((self.name, value) if self.closing == "}" else value)


def _json_value(text: str) -> Any:
    """One JSON value, read in one pass with a list of what is still open.

    The parser of the standard library calls itself for an array inside an array, so for a deep
    document its own limit would decide which rule answers. This one has no such limit.
    """
    tokens = _tokens(text)
    outermost = _Open("", [])
    open_ones = [outermost]
    kind, value = next(tokens)
    while True:
        # A value begins with this token.
        opens = kind in _CLOSING
        content: list[Any] = []
        if opens:
            value = _Object(content) if kind == "{" else content
        elif kind not in ("string", "value"):
            raise _NotJsonError
        open_ones[-1].add(value)
        if opens:
            open_ones.append(_Open(_CLOSING[kind], content))
        kind, value = next(tokens)
        if not opens or kind == open_ones[-1].closing:
            # The value is complete, and so is everything that is closed after it.
            while kind == open_ones[-1].closing:
                open_ones.pop()
                kind, value = next(tokens)
            if len(open_ones) == 1:
                if kind != _END:
                    raise _NotJsonError
                return outermost.content[0]
            if kind != ",":
                raise _NotJsonError
            kind, value = next(tokens)
        if open_ones[-1].closing == "}":
            if kind != "string" or next(tokens)[0] != ":":
                raise _NotJsonError
            open_ones[-1].name = value
            kind, value = next(tokens)


def _parse(body: bytes) -> list[Any]:
    """The document's one value, or nothing when the body is not JSON.

    The refusal is raised by the caller, outside the ``with``: a decoding error holds the whole
    body, and must not travel with the refusal as its context.
    """
    with contextlib.suppress(UnicodeDecodeError, _NotJsonError):
        return [_json_value(body.decode("utf-8"))]
    return []


# --- Rule 3 ----------------------------------------------------------------------------------

# Where a value stands, which decides which member names are the format's own.
_TOP, _CONDITIONS, _CONDITION, _STEP, _OTHER = range(5)
_OWN_MEMBERS: Mapping[int, Mapping[str, int]] = {
    _TOP: {
        "format": _OTHER,
        "version": _OTHER,
        "name": _OTHER,
        "applies_to": _CONDITIONS,
        "start": _STEP,
        "end": _STEP,
        "within_seconds": _OTHER,
    },
    _CONDITIONS: {},
    _CONDITION: {"attribute": _OTHER, "values": _OTHER},
    _STEP: {"activity": _OTHER},
    _OTHER: {},
}


def _repeats(value: _Object) -> bool:
    return len({name for name, _ in value.members}) != len(value.members)


def _holds_repetition(value: Any) -> bool:
    waiting = [value]
    while waiting:
        inner = waiting.pop()
        if isinstance(inner, _Object):
            if _repeats(inner):
                return True
            waiting.extend(item for _, item in inner.members)
        elif isinstance(inner, list):
            waiting.extend(inner)
    return False


@dataclass(slots=True)
class _Waiting:
    """A value that rule 3 has still to look at. Its position is not held as a text, which grows
    with the depth: it follows from the entries above it, and is written only for the answer."""

    value: Any
    place: int
    parent: "_Waiting | None" = None
    step: int | str = ""  # the index or the member name of the value within its parent

    def pointer(self) -> str:
        steps: list[str] = []
        entry = self
        while entry.parent is not None:
            steps.append(f"/{entry.step}")
            entry = entry.parent
        return "".join(reversed(steps))


def _first_repetition(document: Any) -> str | None:
    """The position, cut back to the format's own members, of the first repeated member."""
    waiting = [_Waiting(document, _TOP)]
    while waiting:
        entry = waiting.pop()
        value, place = entry.value, entry.place
        inner: list[_Waiting] = []
        if isinstance(value, list):
            inside = _CONDITION if place == _CONDITIONS else _OTHER
            inner = [_Waiting(item, inside, entry, index) for index, item in enumerate(value)]
        elif isinstance(value, _Object):
            own = _OWN_MEMBERS[place]
            # What is wrong inside a member that the format does not have is reported here.
            if _repeats(value) or any(
                name not in own and _holds_repetition(item) for name, item in value.members
            ):
                return entry.pointer()
            inner = [
                _Waiting(item, own[name], entry, name)
                for name, item in value.members
                if name in own
            ]
        waiting.extend(reversed(inner))
    return None


# --- Rule 4 ----------------------------------------------------------------------------------

# The members of the document in text order, of which every shape has been checked.
type _Members = list[tuple[str, Any]]


def _wrong_shape(pointer: str) -> RuleRefused:
    return RuleRefused("wrong_shape", position=pointer)


def _members_of(value: Any, place: int, pointer: str) -> _Members:
    """The members of an object that has exactly those of its place in the format."""
    own = set(_OWN_MEMBERS[place])
    if not isinstance(value, _Object) or {name for name, _ in value.members} != own:
        raise _wrong_shape(pointer)
    return value.members


def _check_condition(condition: Any, pointer: str) -> None:
    for name, value in _members_of(condition, _CONDITION, pointer):
        at = f"{pointer}/{name}"
        if name == "attribute":
            if not isinstance(value, str):
                raise _wrong_shape(at)
        elif not isinstance(value, list) or not value:
            raise _wrong_shape(at)
        else:
            for index, text in enumerate(value):
                if not isinstance(text, str):
                    raise _wrong_shape(f"{at}/{index}")


def _read_shape(document: Any) -> _Members:
    members = _members_of(document, _TOP, "")
    for name, value in members:
        pointer = f"/{name}"
        if name == "applies_to":
            if not isinstance(value, list):
                raise _wrong_shape(pointer)
            for index, condition in enumerate(value):
                _check_condition(condition, f"{pointer}/{index}")
        elif name in ("start", "end"):
            if not isinstance(_members_of(value, _STEP, pointer)[0][1], str):
                raise _wrong_shape(f"{pointer}/activity")
        elif not isinstance(value, str if name in ("format", "name") else _Number):
            raise _wrong_shape(pointer)
    return members


# --- Rules 5 to 11 ---------------------------------------------------------------------------

_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")  # ADR-0014: a NUL or an unpaired surrogate
_WHOLE_NUMBER = re.compile("[1-9][0-9]{0,8}")  # as many digits as the largest limit has


def _texts(members: _Members) -> Iterator[tuple[str, str, str]]:
    """Every name and value of the rule in document order: its kind, itself and its position."""
    for name, value in members:
        if name == "name":
            yield "name", value, "/name"
        elif name in ("start", "end"):
            yield "activity", value.members[0][1], f"/{name}/activity"
        elif name == "applies_to":
            for index, condition in enumerate(value):
                for member, content in condition.members:
                    pointer = f"/applies_to/{index}/{member}"
                    if member == "attribute":
                        yield "attribute", content, pointer
                    else:
                        for place, text in enumerate(content):
                            yield "value", text, f"{pointer}/{place}"


def _check_format(members: _Members) -> None:
    for name, value in members:
        if (name == "format" and value != FORMAT) or (name == "version" and value.text != "1"):
            raise RuleRefused("unsupported_format", position=f"/{name}")


def _is_name(kind: str, text: str, longest: int) -> bool:
    if not 1 <= len(text) <= longest or _UNSTORABLE.search(text):
        return False
    # White space is what the import of a log trims from an activity, and what it drops a value
    # for: neither text could ever match an event.
    if kind == "activity":
        return text == text.strip()
    return kind != "value" or bool(text.strip())


def _check_names(members: _Members, max_field_length: int) -> None:
    longest = {"name": MAX_NAME_LENGTH, "attribute": MAX_ATTRIBUTE_LENGTH}
    for kind, text, pointer in _texts(members):
        limit = longest.get(kind, max_field_length)
        if not _is_name(kind, text, limit):
            raise RuleRefused("invalid_name", limit=limit, position=pointer)


def _check_conditions(members: _Members) -> None:
    conditions = dict(members)["applies_to"]
    if len(conditions) > MAX_CONDITIONS:
        raise RuleRefused("too_many_conditions", limit=MAX_CONDITIONS, count=len(conditions))
    for index, condition in enumerate(conditions):
        count = len(dict(condition.members)["values"])
        if count > MAX_VALUES:
            raise RuleRefused(
                "too_many_values", limit=MAX_VALUES, count=count, position=f"/applies_to/{index}"
            )
    seen: set[tuple[str, str]] = set()
    for kind, text, pointer in _texts(members):
        if kind in ("attribute", "value"):
            # Attributes are compared with each other, and a value with those of its own list.
            among = kind if kind == "attribute" else pointer.rpartition("/")[0]
            if (among, text) in seen:
                raise RuleRefused("duplicate_condition", position=pointer)
            seen.add((among, text))


def _check_limit_and_activities(members: _Members) -> None:
    written = dict(members)
    within = written["within_seconds"].text
    if not _WHOLE_NUMBER.fullmatch(within) or int(within) > MAX_WITHIN_SECONDS:
        raise RuleRefused("invalid_limit", limit=MAX_WITHIN_SECONDS, position="/within_seconds")
    if written["start"].members == written["end"].members:
        raise RuleRefused("same_activity")


# --- The document ----------------------------------------------------------------------------


def _checked(document: Any, max_field_length: int) -> _Members:
    """The members of a document that passes the rules 3 to 11."""
    repeated = _first_repetition(document)
    if repeated is not None:
        raise RuleRefused("duplicate_member", position=repeated)
    members = _read_shape(document)
    _check_format(members)
    _check_names(members, max_field_length)
    _check_conditions(members)
    _check_limit_and_activities(members)
    return members


def _rule(members: _Members, name: str) -> Rule:
    """The rule of checked members. Conditions and values are put in UTF-8 byte order."""
    written = dict(members)
    read = [dict(condition.members) for condition in written["applies_to"]]
    conditions = tuple(
        Condition(entry["attribute"], tuple(sorted(entry["values"], key=str.encode)))
        for entry in sorted(read, key=lambda entry: entry["attribute"].encode())
    )
    start, end = (written[member].members[0][1] for member in ("start", "end"))
    within_seconds = int(written["within_seconds"].text)
    document = {
        "format": FORMAT,
        "version": FORMAT_VERSION,
        "applies_to": [
            {"attribute": condition.attribute, "values": list(condition.values)}
            for condition in conditions
        ],
        "start": {"activity": start},
        "end": {"activity": end},
        "within_seconds": within_seconds,
    }
    canonical = canonical_json(document)
    return Rule(
        name=name,
        canonical=canonical,
        checksum=hashlib.sha256(canonical).hexdigest(),
        conditions=conditions,
        start=start,
        end=end,
        within_seconds=within_seconds,
    )


def read_rule(body: bytes, limits: RuleLimits) -> Rule:
    """Read a submitted rule document, or raise ``RuleRefused`` (ADR-0049, rules 1 to 11)."""
    if len(body) > limits.max_bytes:
        raise RuleRefused("too_large", limit=limits.max_bytes)
    parsed = _parse(body)
    if not parsed:
        raise RuleRefused("not_json")
    members = _checked(parsed[0], limits.max_field_length)
    return _rule(members, dict(members)["name"])


def _stored(document: bytes, name: str) -> Rule | None:
    """The rule of a canonical document, or ``None`` when these bytes are not one."""
    parsed = _parse(document)
    if not parsed or not isinstance(parsed[0], _Object):
        return None
    # A stored document has no name. With one in its place it is checked like a submitted one.
    named = _Object([*parsed[0].members, ("name", "stored")])
    with contextlib.suppress(RuleRefused):
        rule = _rule(_checked(named, sys.maxsize), name)
        # Writing what was read must give the bytes back: the members, their order, the
        # spacing and every escape are compared at once.
        return rule if rule.canonical == document else None
    return None


def read_canonical(document: bytes, name: str) -> Rule:
    """A stored rule, read again from the canonical document that ``read_rule`` gave it.

    For bytes that the store holds. No limit that follows a setting is applied: the document was
    accepted when it was imported, and a setting that was lowered since leaves it usable. Bytes
    that are not a canonical document raise ``ValueError``: an internal error, not the refusal
    of an import.
    """
    rule = _stored(document, name)
    if rule is None:
        raise ValueError("not a canonical rule document")
    return rule
