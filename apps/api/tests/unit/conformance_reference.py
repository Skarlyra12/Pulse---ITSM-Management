"""A slow, literal reading of ADR-0044 and ADR-0045 (Phase 06, T5).

This is the independent reference for conformance checking. It is meant to be *obviously
correct*, not fast, and follows the definitions word by word:

- it **lists the runs** of a model up to a length that the question needs (ADR-0044);
- it **lists every admissible order** of a form, and the verdict is "all of them", "none of them"
  or "some of them" (ADR-0045). The mark asks whether some order is the beginning of a run;
- the cost is the least number of insertions and deletions between an admissible order and a
  run, and the canonical alignment is the first, in the order of moves of ADR-0045, among every
  alignment of that cost, all of which are listed.

The states of a model are counted by a method that owes nothing to the construction of
ADR-0044: a textbook graph with silent moves, made deterministic by subsets and then minimised by
partition refinement. The shortest run is read off the blocks.

Standard library only. It imports nothing from ``pulse``. It reads **valid** documents only (the
refusal rules are not its matter), and it has none of the budgets of ADR-0046. Inputs that are
too large for it are refused (:class:`TooLargeError`) instead of being run for minutes. Errors
never carry a name, a case ID or any other value of a log or a model.

- A **form** is a tuple of instants in time order, each a tuple of activity names (ADR-0039).
- An **alignment** is a tuple of moves ``(kind, activity)``, ``kind`` being ``synchronous``,
  ``extra`` or ``missing``.
- A **record number** is the source position of an event: its place among the data rows of its
  file, from 1 (ADR-0014).
"""

import csv
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from fractions import Fraction
from itertools import product
from math import comb, factorial
from pathlib import Path
from typing import Any

Block = dict[str, Any]
Run = tuple[str, ...]
Form = tuple[tuple[str, ...], ...]
Move = tuple[str, str]
Alignment = tuple[Move, ...]

#: Most admissible orders of one form.
MAX_ORDERS = 5_000
#: Most sequences built while the runs of one model are listed up to one length.
MAX_SEQUENCES = 2_000_000
#: Most table cells filled to compare the orders of one form with the runs.
MAX_CELLS = 30_000_000
#: Most alignments of least cost listed for one form.
MAX_ALIGNMENTS = 200_000
#: Most nodes of the graphs from which the states are counted.
MAX_NODES = 100_000

SYNCHRONOUS, EXTRA, MISSING = "synchronous", "extra", "missing"
#: The order of the kinds of move (ADR-0045, "Alignments").
KINDS = (SYNCHRONOUS, EXTRA, MISSING)


class RefusedInputError(ValueError):
    """The reference refuses this input. Messages hold numbers, never values of an input."""


class TooLargeError(RefusedInputError):
    """The input is too large for a reference that lists everything."""


def _bytes(name: str) -> bytes:
    return name.encode("utf-8")


# --- ADR-0044: blocks and their runs -----------------------------------------------------------


def _only_member(block: Block) -> tuple[str, Any]:
    """A block is an object with exactly one member."""
    ((kind, value),) = block.items()
    return kind, value


def _leaves(block: Block) -> list[str]:
    """The activity of every activity block, repetitions of a name included."""
    kind, value = _only_member(block)
    if kind == "activity":
        return [value]
    parts = value if isinstance(value, list) else [value]
    return [name for part in parts for name in _leaves(part)]


def _shortest(block: Block) -> int:
    """The least number of steps of any run of the block, from the table of ADR-0044."""
    kind, value = _only_member(block)
    if kind == "activity":
        return 1
    if kind == "optional":
        return 0
    if kind == "repeat":
        return _shortest(value)
    lengths = [_shortest(part) for part in value]
    return min(lengths) if kind == "choice" else sum(lengths)


class _Work:
    """Counts the sequences that one listing of runs builds."""

    def __init__(self) -> None:
        self.built = 0

    def charge(self, sequences: int) -> None:
        self.built += sequences
        if self.built > MAX_SEQUENCES:
            raise TooLargeError(f"listing the runs builds more than {MAX_SEQUENCES} sequences")


def _interleavings(first: Run, second: Run) -> Iterator[Run]:
    """Every way to interleave two sequences that keeps the order inside each."""
    if not first:
        yield second
    elif not second:
        yield first
    else:
        for rest in _interleavings(first[1:], second):
            yield (first[0], *rest)
        for rest in _interleavings(first, second[1:]):
            yield (second[0], *rest)


def _then(firsts: set[Run], seconds: set[Run], longest: int, work: _Work) -> set[Run]:
    """One of ``firsts`` followed by one of ``seconds``, no longer than ``longest``."""
    work.charge(len(firsts) * len(seconds))
    return {a + b for a in firsts for b in seconds if len(a) + len(b) <= longest}


def _side_by_side(firsts: set[Run], seconds: set[Run], longest: int, work: _Work) -> set[Run]:
    """One of ``firsts`` and one of ``seconds``, interleaved, no longer than ``longest``."""
    work.charge(len(firsts) * len(seconds))
    found: set[Run] = set()
    for a in firsts:
        for b in seconds:
            if len(a) + len(b) <= longest:
                work.charge(comb(len(a) + len(b), len(a)))
                found.update(_interleavings(a, b))
    return found


def _list_runs(block: Block, longest: int, work: _Work) -> set[Run]:
    """Every run of the block with at most ``longest`` steps, by the table of ADR-0044."""
    kind, value = _only_member(block)
    if kind == "activity":
        return {(value,)} if longest >= 1 else set()
    if kind == "optional":
        return _list_runs(value, longest, work) | {()}
    if kind == "repeat":
        once = _list_runs(value, longest, work)
        found, last = set(once), set(once)
        while last:  # one run more each time, until nothing new fits in the length
            last = _then(last, once, longest, work) - found
            found |= last
        return found
    if kind == "choice":
        return {run for part in value for run in _list_runs(part, longest, work)}
    join = _then if kind == "sequence" else _side_by_side
    found = {()}
    for part in value:
        found = join(found, _list_runs(part, longest, work), longest, work)
    return found


# --- the states, by a textbook automaton -------------------------------------------------------


class _Graph:
    """Nodes with moves that read an activity, or nothing (``None``).

    Every move that a block adds lies on a way from its entry to its exit (by induction over
    the kinds, none of which has an empty language), so no node reached is a dead one.
    """

    def __init__(self) -> None:
        self.moves: list[list[tuple[str | None, int]]] = []

    def node(self) -> int:
        if len(self.moves) >= MAX_NODES:
            raise TooLargeError(f"the states need more than {MAX_NODES} nodes")
        self.moves.append([])
        return len(self.moves) - 1

    def move(self, source: int, activity: str | None, target: int) -> None:
        self.moves[source].append((activity, target))

    def add(self, block: Block) -> tuple[int, int]:
        """The entry and the exit of a new part that reads exactly the runs of the block."""
        kind, value = _only_member(block)
        if kind == "parallel":
            part = self.add(value[0])
            for other in value[1:]:
                part = self.side_by_side(part, self.add(other))
            return part
        if kind == "sequence":
            entry, leaving = self.add(value[0])
            for following in value[1:]:
                start, end = self.add(following)
                self.move(leaving, None, start)
                leaving = end
            return entry, leaving
        entry, leaving = self.node(), self.node()
        if kind == "activity":
            self.move(entry, value, leaving)
            return entry, leaving
        for inner in value if kind == "choice" else [value]:
            start, end = self.add(inner)
            self.move(entry, None, start)
            self.move(end, None, leaving)
            if kind == "repeat":
                self.move(end, None, start)
        if kind == "optional":
            self.move(entry, None, leaving)
        return entry, leaving

    def side_by_side(self, first: tuple[int, int], second: tuple[int, int]) -> tuple[int, int]:
        """The product of two parts: either of them moves while the other stands still."""
        start = (first[0], second[0])
        made = {start: self.node()}
        open_pairs = [start]
        while open_pairs:
            left, right = open_pairs.pop()
            steps = [(a, (target, right)) for a, target in self.moves[left]]
            steps += [(a, (left, target)) for a, target in self.moves[right]]
            for activity, pair in steps:
                if pair not in made:
                    made[pair] = self.node()
                    open_pairs.append(pair)
                self.move(made[(left, right)], activity, made[pair])
        return made[start], made[(first[1], second[1])]

    def silent_closure(self, nodes: set[int]) -> frozenset[int]:
        found, stack = set(nodes), list(nodes)
        while stack:
            for activity, target in self.moves[stack.pop()]:
                if activity is None and target not in found:
                    found.add(target)
                    stack.append(target)
        return frozenset(found)


@dataclass(frozen=True)
class _Automaton:
    """The minimal deterministic automaton of the runs, without its dead state."""

    start: int
    next_states: dict[tuple[int, str], int]
    ending: frozenset[int]
    states: int


def _automaton(block: Block) -> _Automaton:
    graph = _Graph()
    entry, leaving = graph.add(block)

    # Subsets: one deterministic node for each set of graph nodes that can be reached.
    subsets = [graph.silent_closure({entry})]
    number = {subsets[0]: 0}
    moves: list[dict[str, int]] = []
    for subset in subsets:  # grows while it is walked
        targets: dict[str, set[int]] = {}
        for node in subset:
            for activity, target in graph.moves[node]:
                if activity is not None:
                    targets.setdefault(activity, set()).add(target)
        moves.append({})
        for activity, reached in targets.items():
            following = graph.silent_closure(reached)
            if following not in number:
                number[following] = len(subsets)
                subsets.append(following)
            moves[-1][activity] = number[following]

    # Partition refinement: split by "may end", then by the classes each activity leads to,
    # until nothing splits.
    classes = [int(leaving in subset) for subset in subsets]
    while True:
        signatures: dict[tuple[Any, ...], int] = {}
        refined = []
        for node, known in enumerate(classes):
            signature = (known, tuple(sorted((a, classes[t]) for a, t in moves[node].items())))
            refined.append(signatures.setdefault(signature, len(signatures)))
        if len(signatures) == len(set(classes)):
            break
        classes = refined

    return _Automaton(
        start=classes[0],
        next_states={
            (classes[node], activity): classes[target]
            for node, targets_of in enumerate(moves)
            for activity, target in targets_of.items()
        },
        ending=frozenset(classes[n] for n, subset in enumerate(subsets) if leaving in subset),
        states=len(set(classes)),
    )


class Model:
    """A reference model, read from a valid document."""

    def __init__(self, document: bytes | str) -> None:
        self.block: Block = json.loads(document)["model"]
        self.activities = frozenset(_leaves(self.block))
        #: The number of activity blocks. See :meth:`is_beginning`.
        self.leaves = len(_leaves(self.block))
        self.shortest_run = _shortest(self.block)
        self._runs: dict[int, frozenset[Run]] = {}
        self._built: _Automaton | None = None

    def runs(self, longest: int) -> frozenset[Run]:
        """Every run with at most ``longest`` steps."""
        if longest not in self._runs:
            self._runs[longest] = frozenset(_list_runs(self.block, longest, _Work()))
        return self._runs[longest]

    def is_beginning(self, sequence: Sequence[str]) -> bool:
        """Some sequence completes it to a run.

        Runs up to ``len(sequence) + leaves`` are enough: a shortest completion only finishes
        what is open and takes a least run of what has not started, so it uses no activity
        block twice.
        """
        wanted = tuple(sequence)
        return any(run[: len(wanted)] == wanted for run in self.runs(len(wanted) + self.leaves))

    def _automaton(self) -> _Automaton:
        if self._built is None:
            self._built = _automaton(self.block)
        return self._built

    @property
    def states(self) -> int:
        return self._automaton().states

    def state_after(self, sequence: Sequence[str]) -> int | None:
        """The state of a beginning, or ``None`` when the sequence begins no run."""
        built = self._automaton()
        state = built.start
        for activity in sequence:
            following = built.next_states.get((state, activity))
            if following is None:
                return None
            state = following
        return state

    def may_end(self, state: int) -> bool:
        return state in self._automaton().ending


# --- ADR-0045: orders, verdicts, marks ---------------------------------------------------------


def _arrangements(instant: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Every different order of the steps of one instant, which is a multiset."""
    if not instant:
        return [()]
    found = []
    for first in sorted(set(instant), key=_bytes):
        rest = list(instant)
        rest.remove(first)
        found += [(first, *tail) for tail in _arrangements(tuple(rest))]
    return found


def admissible_orders(form: Form) -> list[Run]:
    """Every sequence of all the steps that keeps the time order of the instants."""
    orders = 1
    for instant in form:
        ways = factorial(len(instant))
        for name in set(instant):
            ways //= factorial(instant.count(name))
        orders *= ways
        if orders > MAX_ORDERS:
            raise TooLargeError(f"a form has more than {MAX_ORDERS} admissible orders")
    return [
        tuple(name for part in choice for name in part)
        for choice in product(*(_arrangements(instant) for instant in form))
    ]


def verdict(model: Model, form: Form) -> tuple[str, str | None]:
    """The verdict and its reason. Without budgets, the only reason is ``order``."""
    orders = admissible_orders(form)
    runs = model.runs(sum(len(instant) for instant in form))
    fitting = sum(order in runs for order in orders)
    if fitting == len(orders):
        return "conforming", None
    if fitting == 0:
        return "deviating", None
    return "undetermined", "order"


def may_be_incomplete(model: Model, form: Form) -> bool:
    """The mark of a deviating case: some admissible order is the beginning of a run."""
    return any(model.is_beginning(order) for order in admissible_orders(form))


# --- ADR-0045: cost and canonical alignment ----------------------------------------------------


def _table(order: Run, run: Run) -> list[list[int]]:
    """``D[i][j]``: the least number of insertions and deletions between ``order[i:]`` and
    ``run[j:]``."""
    table = [[0] * (len(run) + 1) for _ in range(len(order) + 1)]
    for i in range(len(order), -1, -1):
        for j in range(len(run), -1, -1):
            if i == len(order) or j == len(run):
                table[i][j] = (len(order) - i) + (len(run) - j)
                continue
            best = 1 + min(table[i + 1][j], table[i][j + 1])
            if order[i] == run[j]:
                best = min(best, table[i + 1][j + 1])
            table[i][j] = best
    return table


def distance(order: Sequence[str], run: Sequence[str]) -> int:
    return _table(tuple(order), tuple(run))[0][0]


def _alignments(order: Run, run: Run) -> Iterator[Alignment]:
    """Every alignment of the two sequences with the least number of extra and missing moves."""
    table = _table(order, run)

    def walk(i: int, j: int) -> Iterator[Alignment]:
        if i == len(order) and j == len(run):
            yield ()
            return
        here = table[i][j]
        if i < len(order) and j < len(run) and order[i] == run[j] and table[i + 1][j + 1] == here:
            for rest in walk(i + 1, j + 1):
                yield ((SYNCHRONOUS, order[i]), *rest)
        if i < len(order) and table[i + 1][j] + 1 == here:
            for rest in walk(i + 1, j):
                yield ((EXTRA, order[i]), *rest)
        if j < len(run) and table[i][j + 1] + 1 == here:
            for rest in walk(i, j + 1):
                yield ((MISSING, run[j]), *rest)

    return walk(0, 0)


def move_key(alignment: Alignment) -> list[tuple[int, bytes]]:
    """Alignments compare move by move: by kind, then by activity name in UTF-8 byte order."""
    return [(KINDS.index(kind), _bytes(name)) for kind, name in alignment]


def _closest(orders: list[Run], runs: frozenset[Run]) -> tuple[int, list[tuple[Run, Run]]]:
    """The least distance between an order and a run, and every pair that has it."""
    steps = len(orders[0])
    best: int | None = None
    pairs: list[tuple[Run, Run]] = []
    cells = 0
    for order in orders:
        for run in runs:
            if best is not None and abs(len(run) - steps) > best:
                continue  # the difference of the lengths alone is more than the best
            cells += (steps + 1) * (len(run) + 1)
            if cells > MAX_CELLS:
                raise TooLargeError(f"comparing needs more than {MAX_CELLS} table cells")
            apart = distance(order, run)
            if best is None or apart < best:
                best, pairs = apart, []
            if apart == best:
                pairs.append((order, run))
    assert best is not None  # every valid model has a run
    return best, pairs


def align(model: Model, form: Form) -> tuple[int, Alignment]:
    """The cost of a form and its canonical alignment."""
    orders = admissible_orders(form)
    steps = len(orders[0])
    # A run at distance d has at most steps + d steps. A shortest run is at most
    # steps + shortest_run away, so these runs give a first upper bound for the cost.
    cost, pairs = _closest(orders, model.runs(steps + model.shortest_run))
    if cost > model.shortest_run:  # a longer run could be as close: list those as well
        cost, pairs = _closest(orders, model.runs(steps + cost))
    first: Alignment | None = None
    listed = 0
    for order, run in pairs:
        for alignment in _alignments(order, run):
            listed += 1
            if listed > MAX_ALIGNMENTS:
                raise TooLargeError(f"a form has more than {MAX_ALIGNMENTS} least alignments")
            if first is None or move_key(alignment) < move_key(first):
                first = alignment
    assert first is not None
    return cost, first


@dataclass(frozen=True)
class FormResult:
    """What a form gets. ``may_be_incomplete``, ``cost`` and ``alignment`` belong to deviating
    forms only."""

    verdict: str
    reason: str | None
    may_be_incomplete: bool | None
    cost: int | None
    alignment: Alignment | None


def check_form(model: Model, form: Form) -> FormResult:
    found, reason = verdict(model, form)
    if found != "deviating":
        return FormResult(found, reason, None, None, None)
    cost, alignment = align(model, form)
    return FormResult(found, reason, may_be_incomplete(model, form), cost, alignment)


# --- ADR-0039 and ADR-0045: the log, its deviations and its figures ----------------------------


@dataclass(frozen=True)
class Case:
    """The steps of a case by instant, each ``(activity, record)`` in source order."""

    case_id: str
    instants: tuple[tuple[tuple[str, int], ...], ...]
    other_events: int

    @property
    def form(self) -> Form:
        """Each instant as a multiset, written sorted."""
        return tuple(
            tuple(sorted((name for name, _ in instant), key=_bytes)) for instant in self.instants
        )


def read_log(path: Path) -> list[Case]:
    """The cases of a CSV file with ``case_id,activity,timestamp,lifecycle``.

    A step is an event whose lifecycle is ``complete`` or that has none. Instants are compared
    as points in time, whatever offset they are written with.
    """
    steps: dict[str, list[tuple[datetime, int, str]]] = {}
    others: dict[str, int] = {}
    with path.open(encoding="utf-8", newline="") as file:
        for record, row in enumerate(csv.DictReader(file), 1):
            case_id = row["case_id"]
            own = steps.setdefault(case_id, [])
            others.setdefault(case_id, 0)
            if row["lifecycle"] in ("", "complete"):
                moment = datetime.fromisoformat(row["timestamp"])
                if moment.tzinfo is None:
                    raise RefusedInputError("a time without an offset")
                own.append((moment, record, row["activity"]))
            else:
                others[case_id] += 1
    cases = []
    for case_id in sorted(steps, key=_bytes):
        instants: list[list[tuple[str, int]]] = []
        last: datetime | None = None
        for moment, record, activity in sorted(steps[case_id]):
            if last is None or moment != last:
                instants.append([])
                last = moment
            instants[-1].append((activity, record))
        cases.append(Case(case_id, tuple(tuple(i) for i in instants), others[case_id]))
    return cases


@dataclass(frozen=True)
class Deviation:
    """An extra or a missing move of a case. ``place`` is the move's place, from 1."""

    case_id: str
    place: int
    kind: str
    activity: str
    event: int | None
    before_event: int | None
    after_event: int | None


def deviations(case: Case, alignment: Alignment) -> list[Deviation]:
    """The deviations of a case, naming its events (ADR-0045, "Events").

    The moves that read a step take the instants in turn; within an instant, the steps of one
    activity are taken in source order.
    """
    instants = iter(case.instants)
    open_steps: list[tuple[str, int]] = []
    read: list[int | None] = []
    for kind, activity in alignment:
        if kind == MISSING:
            read.append(None)
            continue
        if not open_steps:
            open_steps = list(next(instants))
        step = next(step for step in open_steps if step[0] == activity)
        open_steps.remove(step)
        read.append(step[1])
    found = []
    for index, (kind, activity) in enumerate(alignment):
        if kind == SYNCHRONOUS:
            continue
        before = after = None
        if kind == MISSING:
            before = next((r for r in reversed(read[:index]) if r is not None), None)
            after = next((r for r in read[index + 1 :] if r is not None), None)
        found.append(Deviation(case.case_id, index + 1, kind, activity, read[index], before, after))
    return found


@dataclass(frozen=True)
class LogResult:
    """The whole numbers of a result, and what each case got (``None`` without a step)."""

    cases: dict[str, FormResult | None]
    deviations: list[Deviation]
    conforming: int
    deviating: int
    deviating_may_be_incomplete: int
    undetermined_order: int
    cases_without_steps: int
    aligned_cases: int
    alignment_cost: int
    alignment_worst: int

    @property
    def case_fitness(self) -> Fraction | None:
        """Conforming over decided cases; no figure when no case is decided."""
        decided = self.conforming + self.deviating
        return Fraction(self.conforming, decided) if decided else None

    @property
    def alignment_fitness(self) -> Fraction | None:
        """A ratio of sums over conforming and deviating cases; no figure without one."""
        if not self.aligned_cases:
            return None
        return 1 - Fraction(self.alignment_cost, self.alignment_worst)


def check_log(model: Model, cases: Sequence[Case]) -> LogResult:
    """Every case of a log against the model. Equal forms get equal results."""
    by_form: dict[Form, FormResult] = {}
    found: dict[str, FormResult | None] = {}
    named: list[Deviation] = []
    aligned, total_cost, total_worst = 0, 0, 0
    for case in cases:
        if not case.instants:
            found[case.case_id] = None
            continue
        form = case.form
        if form not in by_form:
            by_form[form] = check_form(model, form)
        result = found[case.case_id] = by_form[form]
        if result.verdict == "undetermined":
            continue
        aligned += 1
        total_worst += sum(len(instant) for instant in form) + model.shortest_run
        if result.alignment is not None and result.cost is not None:
            total_cost += result.cost
            named += deviations(case, result.alignment)
    got = [result for result in found.values() if result is not None]
    return LogResult(
        cases=found,
        deviations=named,
        conforming=sum(r.verdict == "conforming" for r in got),
        deviating=sum(r.verdict == "deviating" for r in got),
        deviating_may_be_incomplete=sum(r.may_be_incomplete is True for r in got),
        undetermined_order=sum(r.verdict == "undetermined" for r in got),
        cases_without_steps=len(found) - len(got),
        aligned_cases=aligned,
        alignment_cost=total_cost,
        alignment_worst=total_worst,
    )
