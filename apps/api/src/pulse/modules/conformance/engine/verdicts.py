"""The verdict of one form over all of its admissible orders (ADR-0045).

A form with one admissible order takes one walk over its steps. For the others the walk goes
from pair to pair: a point of the form (the earlier instants, and a multiset of the current one)
and a state of the model. It never tries the orders one by one, and the number of pairs is a
property of the form and the model, whatever way they are visited.
"""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from pulse.modules.conformance.engine.forms import Form
from pulse.modules.conformance.engine.model import Machine

CONFORMING, DEVIATING, UNDETERMINED = "conforming", "deviating", "undetermined"
ORDER, LIMIT = "order", "limit"

# The most pairs, or nodes of a search, between two calls of ``progress`` (ADR-0046).
PROGRESS_EVERY = 100_000


@dataclass(frozen=True, slots=True)
class Check:
    """The answer for one form. ``pairs`` is set for a completed check of several orders."""

    verdict: str
    reason: str | None = None  # of an undetermined form
    may_be_incomplete: bool | None = None  # of a deviating form
    pairs: int | None = None


def no_progress() -> None:
    """For a caller with no lease to renew."""


def check(
    machine: Machine, form: Form, allowed: int, progress: Callable[[], None] = no_progress
) -> Check:
    """The verdict of ``form``, or undetermined for the reason ``limit`` when its check needs
    more than ``allowed`` pairs. At most ``allowed`` pairs and one are counted."""
    if all(len(instant) == 1 or len(set(instant)) == 1 for instant in form):
        return _one_order(machine, form)
    return _every_order(machine, form, allowed, progress)


def _one_order(machine: Machine, form: Form) -> Check:
    state = machine.start
    for instant in form:
        for activity in instant:
            following = machine.next(state, activity)
            if following is None:
                return Check(DEVIATING, may_be_incomplete=False)
            state = following
    if machine.may_end(state):
        return Check(CONFORMING)
    return Check(DEVIATING, may_be_incomplete=True)


def _every_order(machine: Machine, form: Form, allowed: int, progress: Callable[[], None]) -> Check:
    pairs = _Pairs(allowed, progress)
    if not pairs.count():  # the first point with the start state
        return Check(UNDETERMINED, LIMIT)
    known = frozenset(machine.activities)
    states = {machine.start}
    failed = False
    for instant in form:
        read = _read_instant(machine, known, instant, states, pairs)
        if read is None:
            return Check(UNDETERMINED, LIMIT)
        states, refused = read
        failed = failed or refused
        if not states:
            break
    ends = [machine.may_end(state) for state in states]
    if not any(ends):
        return Check(DEVIATING, may_be_incomplete=bool(states), pairs=pairs.counted)
    if all(ends) and not failed:
        return Check(CONFORMING, pairs=pairs.counted)
    return Check(UNDETERMINED, ORDER, pairs=pairs.counted)


class _Pairs:
    """The reachable pairs counted so far, against the number allowed."""

    __slots__ = ("_allowed", "_progress", "counted")

    def __init__(self, allowed: int, progress: Callable[[], None]) -> None:
        self.counted = 0
        self._allowed = allowed
        self._progress = progress

    def count(self) -> bool:
        """Count one more pair. False when it is one too many."""
        self.counted += 1
        if self.counted % PROGRESS_EVERY == 0:
            self._progress()
        return self.counted <= self._allowed


def _read_instant(
    machine: Machine,
    known: frozenset[str],
    instant: tuple[str, ...],
    before: set[int],
    pairs: _Pairs,
) -> tuple[set[int], bool] | None:
    """The states in which every step of ``instant`` can have been read, and whether some order
    failed on the way. ``None`` when the pairs ran out.

    The multiset already read is one number, with a digit for each activity: how many of its
    steps are read. An activity that the model does not name gets no digit. No state allows it,
    so an order fails on it and the end of the instant is never reached.
    """
    times = Counter(instant)
    named = {activity: count for activity, count in times.items() if activity in known}
    digits: dict[str, tuple[int, int]] = {}
    weight = 1
    for activity, count in named.items():
        digits[activity] = (weight, count)
        weight *= count + 1
    failed = len(named) < len(times)
    moves: dict[int, list[tuple[int, int, int]]] = {}
    # What is read, with the number of activities that still have an unread step and the states.
    layer: dict[int, tuple[int, set[int]]] = {0: (len(named), before)}
    for _ in range(sum(named.values())):
        following: dict[int, tuple[int, set[int]]] = {}
        for read, (unread, states) in layer.items():
            for state in states:
                if state not in moves:
                    moves[state] = _moves(machine, state, digits)
                open_moves = 0
                for place, count, target in moves[state]:
                    taken = read // place % (count + 1)
                    if taken == count:
                        continue
                    open_moves += 1
                    point = read + place
                    if point not in following:
                        following[point] = (unread - (taken + 1 == count), set())
                    reached = following[point][1]
                    if target not in reached:
                        reached.add(target)
                        if not pairs.count():
                            return None
                failed = failed or open_moves < unread
        layer = following
        if not layer:
            return set(), True
    if len(named) < len(times):
        return set(), True
    ((_, after),) = layer.values()  # every step is read: one point is left
    return after, failed


def _moves(
    machine: Machine, state: int, digits: dict[str, tuple[int, int]]
) -> list[tuple[int, int, int]]:
    """The steps of an instant that ``state`` allows: digit, number of steps, state after."""
    allowed = machine.allowed(state)
    if len(allowed) < len(digits):
        return [(*digits[a], target) for a, target in allowed.items() if a in digits]
    return [(*digit, allowed[a]) for a, digit in digits.items() if a in allowed]
