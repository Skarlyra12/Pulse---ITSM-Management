"""The canonical alignment of a form: the first of least cost, over every order (ADR-0045).

A node is a point of the form and a state of the model. A synchronous move leads on in both and
costs nothing; an extra move in the form only, a missing move in the model only, and each costs
1. The search has two halves:

1. Every node up to the least cost gets its distance from the start, cost by cost.
2. A walk from the start tries the moves of each node in the canonical order, along exact
   distances only. The first end that it finds closes the canonical alignment, because two
   alignments compare at the first move in which they differ. A node that leads to no end is
   never entered twice.

No search visits more nodes than the size of its form (ADR-0046): points times states.
"""

from array import array
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from pulse.modules.conformance.engine.forms import Form
from pulse.modules.conformance.engine.model import Machine
from pulse.modules.conformance.engine.verdicts import PROGRESS_EVERY, no_progress

# The kinds of a move, in their canonical order and as they are stored.
SYNCHRONOUS, EXTRA, MISSING = 0, 1, 2

type Move = tuple[int, str]  # its kind and its activity

_UNREACHED, _ENTERED = -1, -2


@dataclass(frozen=True, slots=True)
class Alignment:
    cost: int
    moves: tuple[Move, ...]


def points(form: Form, most: int | None = None) -> int:
    """The points of a form: the first one, and for each instant its multisets but the empty one.

    With ``most``, the count can stop once it is larger: the answer is then larger than ``most``
    and not larger than the number of points.
    """
    total = 1
    for instant in form:
        if len(instant) == 1:
            total += 1
            continue
        multisets = 1
        for count in Counter(instant).values():
            multisets *= count + 1
            if most is not None and multisets > most:
                return multisets
        total += multisets - 1
        if most is not None and total > most:
            return total
    return total


def align(machine: Machine, form: Form, progress: Callable[[], None] = no_progress) -> Alignment:
    """The canonical alignment of one form."""
    return Aligner(machine, progress).align(form)


def steps_read(form: Form, moves: tuple[Move, ...]) -> list[int | None]:
    """For each move the step that it reads, as a place in the form's steps from 0, or ``None``.

    Instant by instant, the steps of one activity are taken in their order.
    """
    read: list[int | None] = []
    instants = iter(form)
    left = 0
    start = 0  # the place of the next instant
    following: dict[str, int] = {}
    for kind, activity in moves:
        if kind == MISSING:
            read.append(None)
            continue
        if left == 0:
            instant = next(instants)
            following = {}
            for offset, name in enumerate(instant):
                following.setdefault(name, start + offset)
            left = len(instant)
            start += left
        read.append(following[activity])
        following[activity] += 1
        left -= 1
    return read


class _Points:
    """The points of one form, numbered so that reading a step adds a fixed amount.

    ``unread`` holds, for each point, the activities with an unread step in the current instant,
    in byte order, each with what reading one adds. An entry inside an instant of several steps
    is filled when a search first comes there.
    """

    def __init__(self, form: Form) -> None:
        self.unread: list[tuple[tuple[str, int], ...] | None] = []
        self._starts: list[int] = []
        self._instants: list[list[tuple[str, int, int]]] = []
        for instant in form:
            if len(instant) == 1:
                self.unread.append(((instant[0], 1),))
                continue
            digits = []
            weight = 1
            for activity, count in sorted(Counter(instant).items()):
                digits.append((activity, weight, count))
                weight *= count + 1
            self._starts.append(len(self.unread))
            self._instants.append(digits)
            # The point with every step read is the first point of the next instant.
            self.unread.extend([None] * (weight - 1))
        self.last = len(self.unread)
        self.unread.append(())

    def fill(self, point: int) -> tuple[tuple[str, int], ...]:
        at = bisect_right(self._starts, point) - 1
        read = point - self._starts[at]
        found = tuple(
            (activity, weight)
            for activity, weight, count in self._instants[at]
            if read // weight % (count + 1) < count
        )
        self.unread[point] = found
        return found


class Aligner:
    """Alignments with one model. What it prepares from the model serves every form."""

    def __init__(self, machine: Machine, progress: Callable[[], None] = no_progress) -> None:
        self._start = machine.start
        self._progress = progress
        self._visited = 0
        # States are numbered from 0 in the order in which a walk reaches them.
        self._allowed: list[dict[str, int]] = []
        reached = 1
        while len(self._allowed) < reached:
            allowed = dict(machine.allowed(len(self._allowed)))
            self._allowed.append(allowed)
            reached = max(reached, 1 + max(allowed.values(), default=0))
        self._targets = [tuple(dict.fromkeys(allowed.values())) for allowed in self._allowed]
        self._ends = [machine.may_end(state) for state in range(reached)]

    def align(self, form: Form) -> Alignment:
        in_form = _Points(form)
        # Four bytes a node, so the size bounds the memory as well as the work.
        distance = array("i", [_UNREACHED]) * (len(in_form.unread) * len(self._allowed))
        cost = self._least_cost(in_form, distance)
        return Alignment(cost, self._first(in_form, distance))

    def _visit(self) -> None:
        self._visited += 1
        if self._visited % PROGRESS_EVERY == 0:
            self._progress()

    def _least_cost(self, in_form: _Points, distance: "array[int]") -> int:
        """The least cost, with the distance of every node up to it written down.

        The nodes of one cost are complete before the search looks for an end among them, and
        before any node of the next cost is reached. So every distance is exact.
        """
        states = len(self._allowed)
        unread, last = in_form.unread, in_form.last
        cost = 0
        level = [self._start]
        distance[self._start] = 0
        while True:
            ended = False
            for node in level:  # grows while it is walked: a synchronous move costs nothing
                self._visit()
                point, state = divmod(node, states)
                if point == last:
                    ended = ended or self._ends[state]
                    continue
                allowed = self._allowed[state]
                for activity, weight in unread[point] or in_form.fill(point):
                    target = allowed.get(activity)
                    if target is not None:
                        after = (point + weight) * states + target
                        if distance[after] == _UNREACHED:
                            distance[after] = cost
                            level.append(after)
            if ended:
                return cost
            cost += 1
            following = []
            for node in level:
                point, state = divmod(node, states)
                reached = [node - state + target for target in self._targets[state]]
                reached.extend(node + weight * states for _, weight in unread[point] or ())
                for after in reached:
                    if distance[after] == _UNREACHED:
                        distance[after] = cost
                        following.append(after)
            level = following

    def _first(self, in_form: _Points, distance: "array[int]") -> tuple[Move, ...]:
        """The first way to an end in the canonical order of moves, along exact distances."""
        states = len(self._allowed)
        moves: list[Move] = []
        node, cost = self._start, 0
        trail: list[Iterator[tuple[Move, int, int]]] = []
        while node // states != in_form.last or not self._ends[node % states]:
            self._visit()
            distance[node] = _ENTERED
            trail.append(self._onward(in_form, distance, node, cost))
            onward = next(trail[-1], None)
            while onward is None:  # no end this way
                trail.pop()
                moves.pop()
                onward = next(trail[-1], None)
            move, node, cost = onward
            moves.append(move)
        return tuple(moves)

    def _onward(
        self, in_form: _Points, distance: "array[int]", node: int, cost: int
    ) -> Iterator[tuple[Move, int, int]]:
        """The moves of a node to nodes at exactly that distance, in the canonical order."""
        states = len(self._allowed)
        point, state = divmod(node, states)
        allowed = self._allowed[state]
        unread = in_form.unread[point] or ()  # filled by the first half
        for activity, weight in unread:
            if activity in allowed:
                after = (point + weight) * states + allowed[activity]
                if distance[after] == cost:
                    yield (SYNCHRONOUS, activity), after, cost
        for activity, weight in unread:
            after = node + weight * states
            if distance[after] == cost + 1:
                yield (EXTRA, activity), after, cost + 1
        for activity, target in allowed.items():
            after = node - state + target
            if distance[after] == cost + 1:
                yield (MISSING, activity), after, cost + 1
