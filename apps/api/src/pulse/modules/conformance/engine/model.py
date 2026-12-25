"""Reading a reference-model document (ADR-0044): refusals, canonical form, identity and states.

Bytes and limits in; a ``Model`` out, or ``ModelRefused``. ``read_canonical`` reads a stored
canonical document again, without limits. Standard library only: no I/O, no settings.

The eleven rules run in their order, each over the whole document before the next, and within a
rule the first failure in document order answers. No answer holds a submitted value.

The model's states are found in two steps. The record's construction (expressions, simplified as
they are formed, and read one activity at a time) gives the built states that rule 11 counts.
Merging the built states that have the same completions gives the states. Rule 11 bounds the
built states, the transitions and the size of one expression (the activity occurrences when it
is written out): an expression above that size is refused when it is formed, and never kept.
"""

import contextlib
import hashlib
import json
import re
import sys
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from functools import reduce
from operator import or_
from types import MappingProxyType
from typing import Any

FORMAT = "pulse-process-model"
FORMAT_VERSION = 1
MAX_NAME_LENGTH = 200
TRANSITIONS_PER_STATE = 20
# With one repetition around a document of the block limit that has no repetition of its own,
# the model's own expression stays within the limit; later readings can still pass it (ADR-0044).
SIZE_PER_BLOCK = 2

_LIST_KINDS = frozenset({"sequence", "choice", "parallel"})


@dataclass(frozen=True)
class ModelLimits:
    """The limits of one import. ``max_states`` limits built states; transitions get 20 times.
    One expression may be of at most twice ``max_blocks`` in size."""

    max_bytes: int
    max_blocks: int
    max_depth: int
    max_states: int
    max_field_length: int


class ModelRefused(Exception):  # noqa: N818 - the name of the plan's fixed interface
    """A document that rule ``rule`` refuses. ``position`` is a JSON Pointer or ``None``."""

    def __init__(
        self,
        rule: str,
        limit: int | None = None,
        exceeded: str | None = None,
        count: int | None = None,
        position: str | None = None,
    ) -> None:
        super().__init__(rule)
        self.rule = rule
        self.limit = limit
        self.exceeded = exceeded
        self.count = count
        self.position = position


@dataclass(frozen=True)
class Machine:
    """The model's states: a deterministic automaton without a dead state (ADR-0044).

    States are numbered from 0, the start, in the order in which a breadth-first walk that takes
    activities in UTF-8 byte order first reaches them. ``activities`` are in that byte order.
    """

    activities: tuple[str, ...] = field(repr=False)
    _moves: tuple[Mapping[str, int], ...] = field(repr=False)
    _ends: tuple[bool, ...] = field(repr=False)
    start: int = 0

    def next(self, state: int, activity: str) -> int | None:
        """The state after ``activity``, or ``None`` when the model does not allow it here."""
        return self._moves[state].get(activity)

    def may_end(self, state: int) -> bool:
        """Whether a run can end in ``state``."""
        return self._ends[state]

    def allowed(self, state: int) -> Mapping[str, int]:
        """The activities that ``state`` allows, in byte order, each with the state it leads to."""
        return self._moves[state]


@dataclass(frozen=True)
class Model:
    """An accepted document: its identity and its counts."""

    name: str = field(repr=False)
    canonical: bytes = field(repr=False)
    checksum: str
    blocks: int
    activities: int
    states: int
    shortest_run: int
    built_states: int
    transitions: int
    _machine: Machine = field(repr=False)

    def machine(self) -> Machine:
        return self._machine


# --- Rules 1 and 2, and the count of nesting before parsing ----------------------------------

# A string from a quote to the next quote that no backslash escapes (or to the end), or a bracket.
_STRINGS_AND_BRACKETS = re.compile(rb'"(?:[^"\\]++|\\.)*+"?|[\[\]{}]', re.DOTALL)


@dataclass(frozen=True, slots=True)
class _Object:
    """A JSON object as written: members in text order, and whether a name occurred twice."""

    members: list[tuple[str, Any]]
    repeated: bool


@dataclass(frozen=True, slots=True)
class _Number:
    """A JSON number, kept as written: ``1``, ``1.0`` and ``1e0`` differ (rule 5)."""

    text: str


def _object(pairs: list[tuple[str, Any]]) -> _Object:
    return _Object(pairs, len({name for name, _ in pairs}) != len(pairs))


def _no_constant(_: str) -> Any:
    raise ValueError("NaN and Infinity are not JSON values")


def _nests_deeper_than(body: bytes, most: int) -> bool:
    depth = 0
    for match in _STRINGS_AND_BRACKETS.finditer(body):
        token = match.group()
        if token in (b"[", b"{"):
            depth += 1
            if depth > most:
                return True
        elif token in (b"]", b"}") and depth:
            depth -= 1
    return False


def _parse(body: bytes, limits: ModelLimits) -> Any:
    # A refusal is raised outside the ``except`` blocks: a decoding error holds the whole body,
    # and must not travel with the refusal as its context.
    text: str | None = None
    with contextlib.suppress(UnicodeDecodeError):
        text = body.decode("utf-8")
    if text is None:
        raise ModelRefused("not_json")
    if _nests_deeper_than(body, 2 * limits.max_depth + 1):
        raise ModelRefused("too_deep", limit=limits.max_depth)
    parsed: list[Any] = []
    with contextlib.suppress(ValueError):
        parsed.append(_json_value(text))
    if not parsed:
        raise ModelRefused("not_json")
    return parsed[0]


def _json_value(text: str) -> Any:
    return json.loads(
        text,
        object_pairs_hook=_object,
        # Kept as text: a parser's limit on the digits of an integer decides nothing.
        parse_int=_Number,
        parse_float=_Number,
        parse_constant=_no_constant,
    )


# --- Rule 3 ----------------------------------------------------------------------------------

# Where a value stands, which decides which member names are the format's own.
_TOP, _BLOCK, _LIST, _OTHER = range(4)
_OWN_MEMBERS: Mapping[int, Mapping[str, int]] = {
    _TOP: {"format": _OTHER, "version": _OTHER, "name": _OTHER, "model": _BLOCK},
    _BLOCK: {
        "activity": _OTHER,
        "sequence": _LIST,
        "choice": _LIST,
        "parallel": _LIST,
        "repeat": _BLOCK,
        "optional": _BLOCK,
    },
    _LIST: {},
    _OTHER: {},
}


def _holds_repetition(value: Any) -> bool:
    if isinstance(value, _Object):
        return value.repeated or any(_holds_repetition(item) for _, item in value.members)
    return isinstance(value, list) and any(_holds_repetition(item) for item in value)


def _first_repetition(value: Any, place: int, pointer: str) -> str | None:
    """The position, cut back to the format's own members, of the first repeated member."""
    if isinstance(value, list):
        inner = _BLOCK if place == _LIST else _OTHER
        for index, item in enumerate(value):
            found = _first_repetition(item, inner, f"{pointer}/{index}")
            if found is not None:
                return found
    elif isinstance(value, _Object):
        own = _OWN_MEMBERS[place]
        # What is wrong inside a member that the format does not have is reported here.
        if value.repeated or any(
            name not in own and _holds_repetition(item) for name, item in value.members
        ):
            return pointer
        for name, item in value.members:
            if name in own:
                found = _first_repetition(item, own[name], f"{pointer}/{name}")
                if found is not None:
                    return found
    return None


# --- Rule 4 ----------------------------------------------------------------------------------


@dataclass(slots=True)
class _Block:
    kind: str
    pointer: str
    depth: int
    activity: str = ""
    parts: list[int] = field(default_factory=list)  # places in the list of blocks


def _wrong_shape(pointer: str) -> ModelRefused:
    return ModelRefused("wrong_shape", position=pointer)


def _read_block(value: Any, pointer: str, depth: int, blocks: list[_Block]) -> None:
    """Append this block and those inside it, in document order."""
    if not isinstance(value, _Object) or len(value.members) != 1:
        raise _wrong_shape(pointer)
    kind, content = value.members[0]
    if kind not in _OWN_MEMBERS[_BLOCK]:
        raise _wrong_shape(pointer)
    block = _Block(kind, pointer, depth)
    blocks.append(block)
    inner = f"{pointer}/{kind}"
    if kind == "activity":
        if not isinstance(content, str):
            raise _wrong_shape(inner)
        block.activity = content
    elif kind in _LIST_KINDS:
        if not isinstance(content, list):
            raise _wrong_shape(inner)
        for index, item in enumerate(content):
            block.parts.append(len(blocks))
            _read_block(item, f"{inner}/{index}", depth + 1, blocks)
    else:
        if not isinstance(content, _Object):
            raise _wrong_shape(inner)
        block.parts.append(len(blocks))
        _read_block(content, inner, depth + 1, blocks)


def _read_shape(document: Any) -> tuple[list[tuple[str, Any]], list[_Block]]:
    """The top-level members in text order, and every block, the model's first."""
    if not isinstance(document, _Object) or {name for name, _ in document.members} != set(
        _OWN_MEMBERS[_TOP]
    ):
        raise _wrong_shape("")
    blocks: list[_Block] = []
    for name, value in document.members:
        if name == "model":
            _read_block(value, "/model", 1, blocks)
        elif not isinstance(value, _Number if name == "version" else str):
            raise _wrong_shape(f"/{name}")
    return document.members, blocks


# --- Rules 5 to 10 ---------------------------------------------------------------------------

_UNSTORABLE = re.compile("[\x00\ud800-\udfff]")  # ADR-0014: a NUL or an unpaired surrogate


def _check_format(members: list[tuple[str, Any]]) -> None:
    for name, value in members:
        if (name == "format" and value != FORMAT) or (name == "version" and value.text != "1"):
            raise ModelRefused("unsupported_format", position=f"/{name}")


def _check_name(value: str, longest: int, pointer: str) -> None:
    if not 1 <= len(value) <= longest or _UNSTORABLE.search(value):
        raise ModelRefused("invalid_name", limit=longest, position=pointer)


def _check_names(members: list[tuple[str, Any]], blocks: list[_Block], limits: ModelLimits) -> None:
    for name, value in members:
        if name == "name":
            _check_name(value, MAX_NAME_LENGTH, "/name")
        elif name == "model":
            for block in blocks:
                if block.kind == "activity":
                    _check_name(
                        block.activity, limits.max_field_length, f"{block.pointer}/activity"
                    )


def _check_blocks(blocks: list[_Block], limits: ModelLimits) -> None:
    if len(blocks) > limits.max_blocks:
        raise ModelRefused("too_many_blocks", limit=limits.max_blocks, count=len(blocks))
    for block in blocks:
        if block.depth > limits.max_depth:
            raise ModelRefused("too_deep", limit=limits.max_depth, position=block.pointer)
    for block in blocks:
        if block.kind in _LIST_KINDS and not block.parts:
            raise ModelRefused("empty_block", position=block.pointer)
    # Parts come after the block that holds them, so the reverse order is bottom-up.
    has_empty_run = [False] * len(blocks)
    for place in reversed(range(len(blocks))):
        block = blocks[place]
        inner = [has_empty_run[part] for part in block.parts]
        if block.kind == "choice":
            has_empty_run[place] = any(inner)
        elif block.kind == "optional":
            has_empty_run[place] = True
        elif block.kind != "activity":
            has_empty_run[place] = all(inner)
    for block in blocks:
        if block.kind == "repeat" and has_empty_run[block.parts[0]]:
            raise ModelRefused("empty_repetition", position=block.pointer)


# --- Canonical form --------------------------------------------------------------------------


def _canonical(blocks: list[_Block]) -> bytes:
    """The document without its name, keys sorted, blocks as written. ``json`` writes exactly
    the escapes that ADR-0044 lists (the string form of RFC 8785)."""
    written: list[Any] = [None] * len(blocks)
    for place in reversed(range(len(blocks))):
        block = blocks[place]
        if block.kind == "activity":
            content: Any = block.activity
        elif block.kind in _LIST_KINDS:
            content = [written[part] for part in block.parts]
        else:
            content = written[block.parts[0]]
        written[place] = {block.kind: content}
    document = {"format": FORMAT, "model": written[0], "version": FORMAT_VERSION}
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


# --- Rule 11: the record's construction ------------------------------------------------------

_NOTHING, _EMPTY_RUN = 0, 1  # the places of ∅ and ε in every table of expressions


class _Expressions:
    """Interned expressions, simplified as ADR-0044 says when they are formed.

    An expression is a number; equal expressions have one number. ``first`` is the set of the
    activities it can begin with, as bits: bit ``i`` is the activity at place ``i`` in byte
    order. A sequence is nested to the right and can be as long as the model has blocks, so
    nothing here recurses along one.

    ``size`` is the number of activity occurrences of an expression written out, known from the
    sizes of its parts. One above ``max_size`` is refused (rule 11) before it is kept, so every
    expression here is within it. What a reading forms on the way is part of what it gives, so
    the first formation above the limit shows that the result is above it too.
    """

    def __init__(self, max_size: int) -> None:
        self.max_size = max_size
        self.kind = ["0", "e"]
        self.content: list[Any] = [None, None]
        self.nullable = [False, True]
        self.first = [0, 0]
        self.size = [0, 0]
        self._numbers: dict[tuple[str, Any], int] = {}
        self._readings: dict[tuple[int, int], int] = {}

    def _within(self, size: int) -> int:
        if size > self.max_size:
            raise ModelRefused("too_many_states", self.max_size, "state_size")
        return size

    def _number(self, kind: str, content: Any, nullable: bool, first: int, size: int) -> int:
        self._within(size)
        number = self._numbers[kind, content] = len(self.kind)
        self.kind.append(kind)
        self.content.append(content)
        self.nullable.append(nullable)
        self.first.append(first)
        self.size.append(size)
        return number

    def activity(self, place: int) -> int:
        known = self._numbers.get(("a", place))
        return known if known is not None else self._number("a", place, False, 1 << place, 1)

    def _pair(self, head: int, rest: int) -> int:
        known = self._numbers.get(("s", (head, rest)))
        if known is not None:
            return known
        nullable = self.nullable[head] and self.nullable[rest]
        first = self.first[head] | (self.first[rest] if self.nullable[head] else 0)
        return self._number("s", (head, rest), nullable, first, self.size[head] + self.size[rest])

    def sequence(self, before: int, after: int) -> int:
        if _NOTHING in (before, after):
            return _NOTHING
        if before == _EMPTY_RUN:
            return after
        if after == _EMPTY_RUN:
            return before
        heads = []
        while self.kind[before] == "s":  # (r·s)·t is written r·(s·t)
            head, before = self.content[before]
            heads.append(head)
        after = self._pair(before, after)
        for head in reversed(heads):
            after = self._pair(head, after)
        return after

    def alternatives(self, items: Iterable[int]) -> int:
        members: set[int] = set()
        size = 0
        # Counted while uniting: ``items`` is read no further once the size is passed.
        for item in items:
            if self.kind[item] == "|":
                new = self.content[item] - members
            elif item != _NOTHING and item not in members:
                new = (item,)
            else:
                continue
            members.update(new)
            size = self._within(size + sum(map(self.size.__getitem__, new)))
        if not members:
            return _NOTHING
        if len(members) == 1:
            return members.pop()
        content = frozenset(members)
        known = self._numbers.get(("|", content))
        if known is not None:
            return known
        return self._number(
            "|",
            content,
            any(map(self.nullable.__getitem__, content)),
            reduce(or_, map(self.first.__getitem__, content), 0),
            size,
        )

    def parallel(self, items: Iterable[int]) -> int:
        parts: list[int] = []
        for item in items:
            if item == _NOTHING:
                return _NOTHING
            if self.kind[item] == "&":
                parts.extend(self.content[item])
            elif item != _EMPTY_RUN:
                parts.append(item)
        return self._parallel(tuple(sorted(parts)))

    def _parallel(self, parts: tuple[int, ...]) -> int:
        """Parts in parallel that are already flat and sorted: none is ∅, ε or parallel."""
        if not parts:
            return _EMPTY_RUN
        if len(parts) == 1:
            return parts[0]
        known = self._numbers.get(("&", parts))
        if known is not None:
            return known
        return self._number(
            "&",
            parts,
            all(map(self.nullable.__getitem__, parts)),
            reduce(or_, map(self.first.__getitem__, parts), 0),
            sum(map(self.size.__getitem__, parts)),
        )

    def _exchange(self, parts: tuple[int, ...], place: int, read: int) -> int:
        """``parts`` in parallel, with the part at ``place`` replaced by what reading gave."""
        rest = parts[:place] + parts[place + 1 :]
        if read == _EMPTY_RUN:
            return self._parallel(rest)
        if self.kind[read] == "&":
            return self._parallel(tuple(sorted(rest + self.content[read])))
        at = bisect_left(rest, read)
        return self._parallel((*rest[:at], read, *rest[at:]))

    def repetition(self, inner: int) -> int:
        if inner in (_NOTHING, _EMPTY_RUN):
            return _EMPTY_RUN
        known = self._numbers.get(("*", inner))
        if known is not None:
            return known
        return self._number("*", inner, True, self.first[inner], self.size[inner])

    def read(self, expression: int, activity: int) -> int:
        """One reading: ``expression`` after ``activity``.

        The expressions that it needs are read first, with a stack and not by recursion, and
        each only when it can begin with the activity.
        """
        readings = self._readings
        pending = [expression]
        while pending:
            current = pending[-1]
            if (current, activity) in readings:
                pending.pop()
                continue
            missing = [
                part for part in self._needed(current, activity) if (part, activity) not in readings
            ]
            if missing:
                pending.extend(missing)
                continue
            readings[current, activity] = self._derive(current, activity)
            pending.pop()
        return readings[expression, activity]

    def _needed(self, expression: int, activity: int) -> list[int]:
        """The parts of ``expression`` whose reading its own reading is made of."""
        bit = 1 << activity
        first = self.first
        kind, content = self.kind[expression], self.content[expression]
        if not first[expression] & bit or kind == "a":
            return []
        if kind == "s":
            head, rest = content
            needed = [head] if first[head] & bit else []
            if self.nullable[head] and first[rest] & bit:
                needed.append(rest)
            return needed
        if kind == "*":
            return [content]
        return [part for part in content if first[part] & bit]

    def _derive(self, expression: int, activity: int) -> int:
        bit = 1 << activity
        first = self.first
        if not first[expression] & bit:
            return _NOTHING
        kind, content = self.kind[expression], self.content[expression]
        readings = self._readings
        if kind == "a":
            return _EMPTY_RUN
        if kind == "s":
            head, rest = content
            found = []
            if first[head] & bit:
                found.append(self.sequence(readings[head, activity], rest))
            if self.nullable[head] and first[rest] & bit:
                found.append(readings[rest, activity])
            return self.alternatives(found)
        if kind == "|":
            return self.alternatives(readings[m, activity] for m in content if first[m] & bit)
        if kind == "*":
            return self.sequence(readings[content, activity], expression)
        return self.alternatives(
            self._exchange(content, place, readings[part, activity])
            for place, part in enumerate(content)
            if first[part] & bit and (not place or content[place - 1] != part)  # equal parts once
        )


def _model_expression(
    expressions: _Expressions, blocks: list[_Block], places: Mapping[str, int]
) -> int:
    built = [_NOTHING] * len(blocks)
    for at in reversed(range(len(blocks))):
        block = blocks[at]
        parts = [built[part] for part in block.parts]
        if block.kind == "activity":
            built[at] = expressions.activity(places[block.activity])
        elif block.kind == "sequence":
            whole = _EMPTY_RUN
            for part in reversed(parts):
                whole = expressions.sequence(part, whole)
            built[at] = whole
        elif block.kind == "choice":
            built[at] = expressions.alternatives(parts)
        elif block.kind == "parallel":
            built[at] = expressions.parallel(parts)
        elif block.kind == "repeat":
            built[at] = expressions.sequence(parts[0], expressions.repetition(parts[0]))
        else:
            built[at] = expressions.alternatives((_EMPTY_RUN, parts[0]))
    return built[0]


def _bits(mask: int) -> Iterator[int]:
    while mask:
        low = mask & -mask
        yield low.bit_length() - 1
        mask ^= low


_Edges = list[list[tuple[int, int]]]  # per built state: (activity place, built state), in order


def _construct(
    expressions: _Expressions, start: int, max_states: int
) -> tuple[_Edges, list[bool], int]:
    """The built states and their transitions, or the refusal of rule 11.

    The walk is the record's: built states in the order first reached, at each the activities it
    can begin with in byte order; after each reading the states are compared with their limit,
    then the transitions with theirs. The size of what the reading gives comes before both: it is
    compared while ``read`` forms it.
    """
    max_transitions = TRANSITIONS_PER_STATE * max_states
    reached = [start]
    numbers = {start: 0}
    edges: _Edges = []
    transitions = 0
    for expression in reached:  # grows while it is walked
        leaving: list[tuple[int, int]] = []
        for activity in _bits(expressions.first[expression]):
            target = expressions.read(expression, activity)
            number = numbers.get(target)
            if number is None:
                number = numbers[target] = len(reached)
                reached.append(target)
                if len(reached) > max_states:
                    raise ModelRefused("too_many_states", max_states, "built_states")
            transitions += 1
            if transitions > max_transitions:
                raise ModelRefused("too_many_states", max_transitions, "transitions")
            leaving.append((activity, number))
        edges.append(leaving)
    return edges, [expressions.nullable[expression] for expression in reached], transitions


# --- States: built states with the same completions, merged -----------------------------------


def _merge(edges: _Edges, may_end: list[bool]) -> list[int]:
    """For each built state, a number that it shares exactly with those of the same completions.

    Hopcroft's refinement. Every built state can reach an end, so a missing transition is itself
    a difference, and no dead state is needed: every first class is a splitter.
    """
    entering: _Edges = [[] for _ in may_end]
    for source, leaving in enumerate(edges):
        for activity, target in leaving:
            entering[target].append((activity, source))
    classes = [
        members
        for members in (
            {state for state, ends in enumerate(may_end) if ends},
            {state for state, ends in enumerate(may_end) if not ends},
        )
        if members
    ]
    class_of = [0] * len(may_end)
    for number, members in enumerate(classes):
        for state in members:
            class_of[state] = number
    pending = list(range(len(classes)))
    waiting = [True] * len(classes)
    while pending:
        splitter = pending.pop()
        waiting[splitter] = False
        arriving: dict[int, list[int]] = {}
        for state in classes[splitter]:
            for activity, source in entering[state]:
                arriving.setdefault(activity, []).append(source)
        for sources in arriving.values():
            touched: dict[int, list[int]] = {}
            for source in sources:
                touched.setdefault(class_of[source], []).append(source)
            for number, moved in touched.items():
                if len(moved) == len(classes[number]):
                    continue
                new = len(classes)
                classes.append(set(moved))
                classes[number].difference_update(moved)
                for state in moved:
                    class_of[state] = new
                split = new if waiting[number] or len(moved) <= len(classes[number]) else number
                waiting.append(split == new)
                waiting[split] = True
                pending.append(split)
    return class_of


def _machine(
    activities: tuple[str, ...], edges: _Edges, may_end: list[bool], class_of: list[int]
) -> tuple[Machine, int]:
    """The merged automaton, numbered breadth first, and the length of its shortest run."""
    one_of: dict[int, int] = {}
    for state, number in enumerate(class_of):
        one_of.setdefault(number, state)
    order = [class_of[0]]
    numbers = {class_of[0]: 0}
    steps = [0]
    moves: list[Mapping[str, int]] = []
    ends: list[bool] = []
    for at, merged in enumerate(order):  # grows while it is walked
        state = one_of[merged]
        leaving: dict[str, int] = {}
        for activity, target in edges[state]:
            after = class_of[target]
            if after not in numbers:
                numbers[after] = len(order)
                order.append(after)
                steps.append(steps[at] + 1)
            leaving[activities[activity]] = numbers[after]
        moves.append(MappingProxyType(leaving))
        ends.append(may_end[state])
    shortest = min(length for length, end in zip(steps, ends, strict=True) if end)
    return Machine(activities, tuple(moves), tuple(ends)), shortest


# --- The document ----------------------------------------------------------------------------


def read_document(body: bytes, limits: ModelLimits) -> Model:
    """Read a submitted model document, or raise ``ModelRefused`` (ADR-0044, rules 1 to 11)."""
    if len(body) > limits.max_bytes:
        raise ModelRefused("too_large", limit=limits.max_bytes)
    document = _parse(body, limits)
    repeated = _first_repetition(document, _TOP, "")
    if repeated is not None:
        raise ModelRefused("duplicate_member", position=repeated)
    members, blocks = _read_shape(document)
    _check_format(members)
    _check_names(members, blocks, limits)
    _check_blocks(blocks, limits)
    return _model(dict(members)["name"], blocks, limits)


_NO_LIMIT = sys.maxsize
_UNLIMITED = ModelLimits(_NO_LIMIT, _NO_LIMIT, _NO_LIMIT, _NO_LIMIT, _NO_LIMIT)


def _stored_blocks(document: bytes) -> list[_Block] | None:
    """The blocks of a canonical document, or ``None`` when these bytes are not one."""
    blocks: list[_Block] = []
    try:
        parsed = _json_value(document.decode("utf-8"))
        if not isinstance(parsed, _Object):
            return None
        _read_block(dict(parsed.members).get("model"), "/model", 1, blocks)
        # Writing what was read must give the bytes back: the members, their order, the
        # format, the version, the spacing and every escape are compared at once.
        if _canonical(blocks) != document:
            return None
        # What this module never writes, because no import accepts it.
        _check_names(parsed.members, blocks, _UNLIMITED)
        _check_blocks(blocks, _UNLIMITED)
    except (ValueError, RecursionError, ModelRefused):
        return None
    return blocks


def read_canonical(document: bytes, name: str) -> Model:
    """A stored model, read again from the canonical document that ``read_document`` gave it.

    For bytes that the store holds. No limit is applied: the document was accepted when it was
    imported, and a limit that was lowered since refuses new imports and leaves stored models
    usable. Bytes that are not a canonical document raise ``ValueError``: an internal error,
    not the refusal of an import.
    """
    blocks = _stored_blocks(document)
    if blocks is None:
        # Raised outside the ``except`` above, so that no parser error travels with it.
        raise ValueError("not a canonical model document")
    return _model(name, blocks, _UNLIMITED)


def _model(name: str, blocks: list[_Block], limits: ModelLimits) -> Model:
    """The model of blocks that have passed the rules before rule 11, which is applied here."""
    names = {block.activity for block in blocks if block.kind == "activity"}
    activities = tuple(sorted(names, key=str.encode))  # UTF-8 byte order
    expressions = _Expressions(SIZE_PER_BLOCK * limits.max_blocks)
    # The size of the model's own expression is compared here, before anything is read: no
    # expression of a block is larger than the model's.
    start = _model_expression(
        expressions, blocks, {name: place for place, name in enumerate(activities)}
    )
    edges, may_end, transitions = _construct(expressions, start, limits.max_states)
    machine, shortest_run = _machine(activities, edges, may_end, _merge(edges, may_end))
    canonical = _canonical(blocks)
    return Model(
        name=name,
        canonical=canonical,
        checksum=hashlib.sha256(canonical).hexdigest(),
        blocks=len(blocks),
        activities=len(activities),
        states=len(machine._ends),
        shortest_run=shortest_run,
        built_states=len(may_end),
        transitions=transitions,
        _machine=machine,
    )
