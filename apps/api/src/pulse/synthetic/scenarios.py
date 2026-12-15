"""The three reference scenarios, written as small, readable process simulations.

Each scenario turns a random source into the events of one case. Structure (choices,
loops, parallel work, automated steps) is explicit code, so the generated logs have
properties a reviewer can check by reading this file. Timestamps are whole seconds in UTC.
"""

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta


@dataclass(frozen=True)
class ExecutionTruth:
    """One execution the simulation ran with a recorded start: what it really took."""

    activity: str
    started: datetime
    completed: datetime


@dataclass
class CaseBuilder:
    """Accumulates the events of one case on a moving clock.

    Besides the events, it keeps what the simulation *did* (``executions``): the ground
    truth that analytics results are checked against, independent of how Pulse pairs
    lifecycle events afterwards.
    """

    case_id: str
    clock: datetime
    rng: random.Random
    events: list["GeneratedEvent"] = field(default_factory=list)
    executions: list[ExecutionTruth] = field(default_factory=list)

    def wait(self, minutes_median: float, spread: float = 0.6) -> None:
        minutes = self.rng.lognormvariate(0, spread) * minutes_median
        self.clock += timedelta(seconds=max(1, round(minutes * 60)))

    def emit(
        self,
        activity: str,
        resource: str | None,
        lifecycle: str = "complete",
        **attributes: str | None,
    ) -> None:
        self.events.append(
            GeneratedEvent(
                case_id=self.case_id,
                activity=activity,
                timestamp=self.clock,
                resource=resource,
                lifecycle=lifecycle,
                attributes={key: value for key, value in attributes.items() if value is not None},
            )
        )


    def execute(
        self, activity: str, resource: str | None, minutes_median: float, **attributes: str | None
    ) -> None:
        """Start an activity, work on it, complete it: two events, one known execution."""
        self.emit(activity, resource, lifecycle="start", **attributes)
        started = self.clock
        self.wait(minutes_median)
        self.emit(activity, resource, lifecycle="complete", **attributes)
        self.executions.append(ExecutionTruth(activity, started, self.clock))


@dataclass(frozen=True)
class GeneratedEvent:
    case_id: str
    activity: str
    timestamp: datetime
    resource: str | None
    lifecycle: str
    attributes: dict[str, str]


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    case_prefix: str
    attribute_names: tuple[str, ...]
    simulate: Callable[[CaseBuilder], None]
    # The activities every simulated case ends with: the generating model's end, declared
    # here rather than read from the events (ADR-0028).
    end_activities: tuple[str, ...] = ()


# --- IT Service Management: incident management --------------------------------------------

_SERVICE_DESK = ("Service Desk L1",)
_RESOLVER_GROUPS = ("Network Ops", "Database Team", "Workplace Support", "Identity & Access")


def _itsm(case: CaseBuilder) -> None:
    rng = case.rng
    priority: str | None = rng.choices(["P1", "P2", "P3", "P4"], weights=[5, 15, 50, 30])[0]
    if rng.random() < 0.04:
        priority = None  # missing optional attribute
    category = rng.choice(["network", "database", "hardware", "access"])
    automated = rng.random() < 0.3  # created by monitoring: register + categorise together
    case.emit(
        "Register incident",
        None if automated else _SERVICE_DESK[0],
        priority=priority,
        category=category,
    )
    if not automated:
        case.wait(4)
    case.emit(
        "Categorise", None if automated else _SERVICE_DESK[0], priority=priority, category=category
    )
    case.wait(10)
    group = rng.choice(_RESOLVER_GROUPS)
    case.emit("Assign to group", _SERVICE_DESK[0], priority=priority, category=category)
    while rng.random() < 0.25:  # wrong group: reassignment loop ("ping-pong")
        case.wait(45)
        group = rng.choice([g for g in _RESOLVER_GROUPS if g != group])
        case.emit("Reassign", group, priority=priority, category=category)
    if priority in {"P1", "P2"} and rng.random() < 0.4:
        case.wait(20)
        case.emit("Escalate", group, priority=priority, category=category)
    case.wait(120)
    case.emit("Resolve", group, priority=priority, category=category)
    if rng.random() < 0.12:  # user reopens: rework
        case.wait(300)
        case.emit("Reopen", None, priority=priority, category=category)
        case.wait(90)
        case.emit("Resolve", group, priority=priority, category=category)
    case.wait(1440, spread=0.3)
    case.emit("Close", None, priority=priority, category=category)


# --- Order-to-Cash ------------------------------------------------------------------------------


def _o2c(case: CaseBuilder) -> None:
    rng = case.rng
    amount = f"{rng.lognormvariate(6, 0.8):.2f}"
    region: str | None = rng.choice(["EMEA", "AMER", "APAC"])
    if rng.random() < 0.03:
        region = None
    case.emit("Create order", "Sales", amount=amount, region=region)
    case.wait(30)
    if float(amount) > 1500:
        case.emit("Check credit", "Credit Control", amount=amount, region=region)
        case.wait(240)
        if rng.random() < 0.1:
            case.emit("Reject order", "Credit Control", amount=amount, region=region)
            return
    case.emit("Approve order", "Sales Manager", amount=amount, region=region)
    case.wait(60)
    case.execute("Pick goods", "Warehouse", 90, amount=amount, region=region)
    case.wait(180)
    case.emit("Ship goods", "Logistics", amount=amount, region=region)
    case.wait(20)
    case.emit("Send invoice", None, amount=amount, region=region)  # automated
    case.wait(20160, spread=0.5)  # ~14 days
    while rng.random() < 0.2:  # dunning loop
        case.emit("Send payment reminder", None, amount=amount, region=region)
        case.wait(10080, spread=0.3)
    case.emit("Receive payment", "Accounts Receivable", amount=amount, region=region)


# --- Employee Onboarding ----------------------------------------------------------------------


def _onboarding(case: CaseBuilder) -> None:
    rng = case.rng
    department = rng.choice(["Engineering", "Finance", "Operations", "Sales"])
    location: str | None = rng.choice(["Lisbon", "Berlin", "São Paulo", "Remote"])
    if rng.random() < 0.05:
        location = None
    case.emit("Sign contract", "HR", department=department, location=location)
    case.wait(1440)
    case.emit("Create employee record", "HR", department=department, location=location)
    start = case.clock
    # Parallel provisioning by three teams; each branch has its own clock.
    branches: list[list[GeneratedEvent]] = []
    for team, activities in (
        ("IT Service Desk", ["Create accounts", "Grant access rights"]),
        ("Facilities", ["Prepare workplace"]),
        ("IT Logistics", ["Order equipment", "Deliver equipment"]),
    ):
        branch = CaseBuilder(case.case_id, start, rng)
        for activity in activities:
            branch.wait(720, spread=0.9)
            branch.emit(activity, team, department=department, location=location)
            if activity == "Grant access rights":
                while rng.random() < 0.15:  # missing permission requested again
                    branch.wait(240)
                    branch.emit(
                        "Grant access rights", team, department=department, location=location
                    )
        branches.append(branch.events)
    merged = sorted((e for branch in branches for e in branch), key=lambda e: e.timestamp)
    case.events.extend(merged)
    case.clock = max(e.timestamp for e in merged)
    case.wait(1440)
    case.emit("First working day", "Manager", department=department, location=location)


# --- High cardinality: a stress log, not a business process --------------------------------

HIGH_CARDINALITY_ACTIVITIES = 2_000


def _high_cardinality(case: CaseBuilder) -> None:
    """A random walk over 2,000 activities, each followed by one of 40 neighbours.

    Up to 80,000 distinct transitions are possible, so large logs stress the graph size
    (activities, edges), not the event count. There is no generating model to compare
    with: the walk is the model.
    """
    rng = case.rng
    step = rng.randrange(HIGH_CARDINALITY_ACTIVITIES)
    for _ in range(max(1, round(rng.lognormvariate(2.2, 0.5)))):
        case.emit(f"Step {step:04d}", None)
        case.wait(5)
        step = (step + rng.randrange(1, 41)) % HIGH_CARDINALITY_ACTIVITIES


SCENARIOS: dict[str, Scenario] = {
    "itsm": Scenario(
        "itsm",
        "IT Service Management: incident registration, assignment, reassignment, "
        "escalation, resolution, reopening and closure.",
        "INC",
        ("priority", "category"),
        _itsm,
        ("Close",),
    ),
    "o2c": Scenario(
        "o2c",
        "Order-to-Cash: order, credit check, approval, picking, shipping, invoicing, "
        "payment reminders and payment.",
        "SO",
        ("amount", "region"),
        _o2c,
        ("Receive payment", "Reject order"),
    ),
    "onboarding": Scenario(
        "onboarding",
        "Employee Onboarding: contract, record, parallel provisioning by three teams, "
        "first working day.",
        "EMP",
        ("department", "location"),
        _onboarding,
        ("First working day",),
    ),
    "high-cardinality": Scenario(
        "high-cardinality",
        "Stress log: random walks over 2,000 activities with up to 80,000 distinct "
        "transitions. Not a business process.",
        "HC",
        (),
        _high_cardinality,
    ),
}
