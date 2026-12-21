"""What an analytics computation is given and configured with, and the versions that name
its results (ADR-0028 to ADR-0031).

Everything a result depends on is spelled out in ``AnalyticsConfig.normalized()``: the
declared completion policy, the lifecycle pairing policy, and the temporal and statistical
rules this algorithm version applies. Identities are built from that form only.
"""

import json
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

ALGORITHM = "performance"
# Bump on any change that can alter a result: it is part of every result's identity.
ALGORITHM_VERSION = "1.1.0"  # 1.1.0: the tie at a case's last instant follows ADR-0038
RESULT_SCHEMA_VERSION = 1

# The process models whose transitions this engine reproduces (ADR-0030): the
# directly-follows graph of Phase 02, algorithm "dfg" 1.0.0, model schema 1. Its
# adjacency is the one used here; a model from any other version is refused.
SUPPORTED_MODELS = frozenset({("dfg", "1.0.0", 1)})

# Durations are counted in whole microseconds of UTC time. Histogram bins, in
# microseconds: [0, 1 s), [1 s, 1 min), [1 min, 10 min), [10 min, 1 h), [1 h, 8 h),
# [8 h, 1 d), [1 d, 7 d), [7 d, 30 d) and [30 d, ∞).
SECOND = 1_000_000
HISTOGRAM_EDGES: tuple[int, ...] = (
    0,
    SECOND,
    60 * SECOND,
    600 * SECOND,
    3_600 * SECOND,
    28_800 * SECOND,
    86_400 * SECOND,
    604_800 * SECOND,
    2_592_000 * SECOND,
)

# Fixed by ALGORITHM_VERSION, and written into every identity so that it names them.
TEMPORAL_POLICY: dict[str, Any] = {
    "clock": "UTC",
    "unit": "microsecond",
    "order": ["case_id", "timestamp", "source_sequence"],
    "execution": "an event without lifecycle, or with lifecycle complete",
    "last_instant_tie": (
        "a start that every order of its instant pairs with a complete there cannot be last"
    ),
}
STATISTICS_POLICY: dict[str, Any] = {
    "quantiles": "hyndman-fan-7",
    "rounding": "half-even",
    "histogram_edges_us": list(HISTOGRAM_EDGES),
}


class Projection(StrEnum):
    """How the model's nodes were formed (ADR-0018): its values, read from the model."""

    ACTIVITY_LIFECYCLE = "activity_lifecycle"
    ACTIVITY = "activity"


class ResourcePolicy(StrEnum):
    """Whether resources take part in lifecycle pairing (ADR-0029)."""

    # Resources separate overlapping executions, and a start and a complete recorded by
    # two different resources are not taken to be one execution. The default.
    DISAMBIGUATE = "disambiguate"
    # Resources are never consulted: overlapping executions stay ambiguous, and a start
    # and a complete by different resources pair (a hand-over within one execution).
    IGNORE = "ignore"


def _byte_order(names: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    return tuple(sorted(set(names), key=lambda name: name.encode()))


@dataclass(frozen=True)
class CompletionPolicy:
    """Which cases count as complete (ADR-0028). Nothing declared: none are known to be.

    A case is complete when its last event is a finished execution of a declared end
    activity and, if start activities are declared, its first event is one of them.
    """

    end_activities: tuple[str, ...] = ()
    start_activities: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "end_activities", _byte_order(self.end_activities))
        object.__setattr__(self, "start_activities", _byte_order(self.start_activities))
        if self.start_activities and not self.end_activities:
            msg = "start activities can only be declared together with end activities"
            raise ValueError(msg)
        if any(not name for name in (*self.end_activities, *self.start_activities)):
            raise ValueError("an activity name cannot be empty")

    @property
    def declared(self) -> bool:
        return bool(self.end_activities)

    def normalized(self) -> dict[str, list[str]]:
        return {
            "end_activities": list(self.end_activities),
            "start_activities": list(self.start_activities),
        }


@dataclass(frozen=True)
class LifecyclePolicy:
    resources: ResourcePolicy = ResourcePolicy.DISAMBIGUATE

    def normalized(self) -> dict[str, str]:
        return {"resources": self.resources.value}


@dataclass(frozen=True)
class AnalyticsConfig:
    completion: CompletionPolicy = field(default_factory=CompletionPolicy)
    lifecycle: LifecyclePolicy = field(default_factory=LifecyclePolicy)

    def normalized(self) -> dict[str, Any]:
        """Every setting spelled out, the fixed policies included: the form identities use."""
        return {
            "completion": self.completion.normalized(),
            "lifecycle": self.lifecycle.normalized(),
            "temporal": TEMPORAL_POLICY,
            "statistics": STATISTICS_POLICY,
        }

    @classmethod
    def from_normalized(cls, value: dict[str, Any]) -> "AnalyticsConfig":
        completion = value.get("completion", {})
        return cls(
            CompletionPolicy(
                tuple(completion.get("end_activities", ())),
                tuple(completion.get("start_activities", ())),
            ),
            LifecyclePolicy(
                ResourcePolicy(value.get("lifecycle", {}).get("resources", "disambiguate"))
            ),
        )


@dataclass(frozen=True)
class ModelNode:
    id: uuid.UUID
    activity: str
    lifecycle: str | None
    position: int


@dataclass(frozen=True)
class ModelEdge:
    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID
    position: int
    occurrences: int


@dataclass(frozen=True)
class ModelInput:
    """The stored process model a computation is scoped to: its identity and elements."""

    id: uuid.UUID
    checksum: str
    algorithm: str
    algorithm_version: str
    schema_version: int
    projection: Projection
    events: int
    cases: int
    nodes: tuple[ModelNode, ...]
    edges: tuple[ModelEdge, ...]

    @property
    def supported(self) -> bool:
        return (self.algorithm, self.algorithm_version, self.schema_version) in SUPPORTED_MODELS


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
