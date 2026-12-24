"""Labelled changes of order for the noisy logs (Phase 06).

A change acts on a whole **execution**: a completed step, together with its start event
where the scenario records one.

* ``skip`` removes it.
* ``swap`` exchanges it with its neighbour: their records change places and the times are
  handed out again in the new order (for two single events, an exact exchange).
* ``repeat`` adds it a second time, directly after itself.
* ``insert`` adds, directly after it, an execution of an activity of the scenario that is
  neither of the two around the new place.

An added step gets a time strictly between its neighbours where a whole second lies between
them, otherwise the time of the step before it. After the last step of a case there is no
later neighbour, so it gets a time up to an hour later.

Each case is changed with probability ``rate``. On top, each scenario has a short list of
**planted** changes, each made in the first case, in case order, that can take it and that
drew no random change. All draws come from a stream of their own, seeded from the log's seed
and a fixed label, so the simulation's stream is not touched.

A **label** says what was done. It says nothing about a verdict.
"""

import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any

from pulse.synthetic.scenarios import GeneratedEvent

NOISY_GENERATOR_VERSION = "pulse-synth/1+changes/1"
CHANGE_RATE = 0.2
OPERATORS = ("skip", "swap", "repeat", "insert")
_STREAM_LABEL = "changes"
_SECONDS_AFTER_THE_LAST_STEP = 3600

ACTIVITIES: dict[str, tuple[str, ...]] = {
    "itsm": (
        "Register incident",
        "Categorise",
        "Assign to group",
        "Reassign",
        "Escalate",
        "Resolve",
        "Reopen",
        "Close",
    ),
    "o2c": (
        "Create order",
        "Check credit",
        "Reject order",
        "Approve order",
        "Pick goods",
        "Ship goods",
        "Send invoice",
        "Send payment reminder",
        "Receive payment",
    ),
    "onboarding": (
        "Sign contract",
        "Create employee record",
        "Create accounts",
        "Grant access rights",
        "Prepare workplace",
        "Order equipment",
        "Deliver equipment",
        "First working day",
    ),
}
# Activities a scenario records with a start and a complete.
_WITH_START = frozenset({"Pick goods"})


@dataclass(frozen=True)
class Label:
    """One change that was made, in the members of ``change-labels.json``."""

    case_id: str
    operator: str
    position: int  # the execution in the unchanged case, from 1
    activities: tuple[str, ...]
    new_time: bool | None  # None for a skip or a swap: nothing was added
    planted: bool

    def as_json(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "operator": self.operator,
            "position": self.position,
            "activities": list(self.activities),
            "new_time": self.new_time,
            "planted": self.planted,
        }


@dataclass(frozen=True)
class Target:
    """A planted change: the operator and the first execution of ``activity``.

    For a swap, ``other`` is the neighbour, on either side. For an insert, it is the
    activity to add after ``activity``.
    """

    operator: str
    activity: str
    other: str | None = None


@dataclass(frozen=True)
class Plant:
    """The planted changes of one case, and which case can take them."""

    targets: tuple[Target, ...]
    present: str | None = None  # the case must have this activity
    absent: str | None = None  # the case must not have this activity
    same_instant_start: bool = False  # the first two executions share an instant


PLANTS: dict[str, tuple[Plant, ...]] = {
    "itsm": (
        Plant((Target("skip", "Assign to group"),)),
        Plant((Target("skip", "Close"),)),
        Plant((Target("skip", "Escalate"),)),
        Plant((Target("swap", "Register incident", "Categorise"),), same_instant_start=True),
        Plant((Target("skip", "Resolve"),), absent="Reopen", same_instant_start=True),
        Plant((Target("repeat", "Categorise"), Target("skip", "Resolve")), absent="Reopen"),
    ),
    "o2c": (
        Plant((Target("skip", "Ship goods"),)),
        Plant((Target("skip", "Receive payment"),)),
        Plant((Target("skip", "Check credit"),), present="Approve order"),
        Plant((Target("repeat", "Send payment reminder"),)),
        Plant((Target("swap", "Ship goods", "Send invoice"), Target("repeat", "Receive payment"))),
    ),
    "onboarding": (
        Plant((Target("skip", "Create employee record"),)),
        Plant((Target("skip", "First working day"),)),
        Plant((Target("swap", "Prepare workplace", "Order equipment"),)),
        Plant((Target("repeat", "Grant access rights"),)),
        Plant((Target("skip", "Prepare workplace"), Target("repeat", "Sign contract"))),
    ),
}


@dataclass(frozen=True)
class _Execution:
    position: int | None  # in the unchanged case; None for an added one
    events: tuple[GeneratedEvent, ...]

    @property
    def activity(self) -> str:
        return self.events[-1].activity


def _executions(events: Sequence[GeneratedEvent]) -> list[_Execution]:
    found: list[_Execution] = []
    started: list[GeneratedEvent] = []
    for event in events:
        if event.lifecycle == "start":
            started.append(event)
            continue
        found.append(_Execution(len(found) + 1, (*started, event)))
        started = []
    return found


def _matches(executions: list[_Execution], target: Target) -> int | None:
    """The index of the execution that ``target`` means, or None if the case has none."""
    names = [execution.activity for execution in executions]
    if target.operator == "swap":
        pair = {target.activity, target.other}
        return next((i for i in range(len(names) - 1) if {names[i], names[i + 1]} == pair), None)
    return names.index(target.activity) if target.activity in names else None


def _can_take(executions: list[_Execution], plant: Plant) -> bool:
    names = {execution.activity for execution in executions}
    if plant.present is not None and plant.present not in names:
        return False
    if plant.absent is not None and plant.absent in names:
        return False
    if plant.same_instant_start and (
        executions[0].events[-1].timestamp != executions[1].events[-1].timestamp
    ):
        return False
    return all(_matches(executions, target) is not None for target in plant.targets)


class Changer:
    """Changes the cases of one log, one after another in case order, and keeps the labels."""

    def __init__(
        self,
        scenario: str,
        seed: int,
        rate: float = CHANGE_RATE,
        plants: tuple[Plant, ...] | None = None,
    ) -> None:
        if not 0 <= rate <= 1:
            raise ValueError("the change rate is a probability between 0 and 1")
        self.rate = rate
        self.labels: list[Label] = []
        self._activities = ACTIVITIES[scenario]
        self._pending = list(PLANTS[scenario] if plants is None else plants)
        self._rng = random.Random(f"{seed}:{_STREAM_LABEL}")  # noqa: S311  # simulation

    @property
    def unplaced(self) -> tuple[Plant, ...]:
        return tuple(self._pending)

    def apply(self, events: list[GeneratedEvent]) -> list[GeneratedEvent]:
        """The case with its changes. ``events`` are in the order the simulation made them."""
        executions = _executions(events)
        case_id = events[0].case_id
        if self._rng.random() < self.rate:
            executions = self._random_change(case_id, executions)
        else:
            plant = next((p for p in self._pending if _can_take(executions, p)), None)
            if plant is None:
                return events
            self._pending.remove(plant)
            executions = self._planted_changes(case_id, executions, plant)
        return [event for execution in executions for event in execution.events]

    def _random_change(self, case_id: str, executions: list[_Execution]) -> list[_Execution]:
        operator = self._rng.choice(OPERATORS)
        indexes: Sequence[int] = range(len(executions))
        if operator == "swap":
            # Exchanging two steps of one activity would change nothing.
            indexes = [
                i
                for i in range(len(executions) - 1)
                if executions[i].activity != executions[i + 1].activity
            ]
        index = self._rng.choice(indexes)
        added: str | None = None
        if operator == "insert":
            around = {execution.activity for execution in executions[index : index + 2]}
            added = self._rng.choice([a for a in self._activities if a not in around])
        return self._change(case_id, executions, operator, index, added, planted=False)

    def _planted_changes(
        self, case_id: str, executions: list[_Execution], plant: Plant
    ) -> list[_Execution]:
        # Every target is found in the unchanged case, then followed by its position there.
        found = [(target, _matches(executions, target)) for target in plant.targets]
        positions = [(target, index + 1) for target, index in found if index is not None]
        for target, position in positions:
            index = next(i for i, x in enumerate(executions) if x.position == position)
            added = target.other if target.operator == "insert" else None
            executions = self._change(
                case_id, executions, target.operator, index, added, planted=True
            )
        return executions

    def _change(
        self,
        case_id: str,
        executions: list[_Execution],
        operator: str,
        index: int,
        inserted: str | None,
        *,
        planted: bool,
    ) -> list[_Execution]:
        changed = list(executions)
        target = changed[index]
        position = target.position
        assert position is not None  # noqa: S101  # a change never targets an added step
        activities: tuple[str, ...] = (target.activity,)
        new_time: bool | None = None
        if operator == "skip":
            del changed[index]
        elif operator == "swap":
            neighbour = changed[index + 1]
            activities = (target.activity, neighbour.activity)
            changed[index : index + 2] = _exchanged(target, neighbour)
        else:
            if operator == "repeat":
                template = target.events
            else:
                assert inserted is not None  # noqa: S101
                activities = (inserted,)
                lifecycles = ("start", "complete") if inserted in _WITH_START else ("complete",)
                template = tuple(
                    replace(target.events[-1], activity=inserted, lifecycle=lifecycle)
                    for lifecycle in lifecycles
                )
            events, new_time = self._timed(changed, index, template)
            changed.insert(index + 1, _Execution(None, events))
        self.labels.append(Label(case_id, operator, position, activities, new_time, planted))
        return changed

    def _timed(
        self, executions: list[_Execution], index: int, template: tuple[GeneratedEvent, ...]
    ) -> tuple[tuple[GeneratedEvent, ...], bool]:
        """``template`` placed after ``executions[index]``, and whether it got new times."""
        before = executions[index].events[-1].timestamp
        if index + 1 < len(executions):
            after = executions[index + 1].events[0].timestamp
            latest = int((after - before).total_seconds()) - 1
        else:
            latest = _SECONDS_AFTER_THE_LAST_STEP
        if latest < 1:
            return tuple(replace(event, timestamp=before) for event in template), False
        offsets = sorted(self._rng.randint(1, latest) for _ in template)
        return tuple(
            replace(event, timestamp=before + timedelta(seconds=offset))
            for event, offset in zip(template, offsets, strict=True)
        ), True


def _exchanged(first: _Execution, second: _Execution) -> list[_Execution]:
    times = [event.timestamp for event in (*first.events, *second.events)]
    handed = iter(times)
    return [
        replace(x, events=tuple(replace(event, timestamp=next(handed)) for event in x.events))
        for x in (second, first)
    ]
