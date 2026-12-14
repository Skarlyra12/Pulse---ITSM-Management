"""The process model the engine produces, its identities and its canonical form (ADR-0019).

Everything here is deterministic. Identities are UUIDv5 values over canonical JSON, never
Python's randomised ``hash``. The canonical serialization sorts keys and elements by
their UTF-8 bytes and holds integers only, so the same graph always produces the same
bytes, and the same checksum, on any machine.
"""

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

ALGORITHM = "dfg"
# Bump on any change that can alter a result: it is part of every model's identity.
ALGORITHM_VERSION = "1.0.0"
MODEL_SCHEMA_VERSION = 1

# Fixed namespace for node and edge identities. Never change it: identities would move.
NAMESPACE = uuid.UUID("87ac4852-4d3f-414b-83b8-db989ac8b7bd")


class Projection(StrEnum):
    """How events become graph nodes (ADR-0018). Every event is counted under both."""

    # One node per (activity, lifecycle transition): "Pick goods · start" and
    # "Pick goods · complete" stay apart. Nothing is merged. The default.
    ACTIVITY_LIFECYCLE = "activity_lifecycle"
    # One node per activity: a start and a complete event of the same activity are two
    # occurrences of one node, and a self-loop wherever one directly follows the other.
    # Chosen explicitly, never implied.
    ACTIVITY = "activity"


@dataclass(frozen=True)
class DiscoveryConfig:
    projection: Projection = Projection.ACTIVITY_LIFECYCLE

    def normalized(self) -> dict[str, str]:
        """Every setting spelled out, defaults included: the form identities are built from."""
        return {"projection": self.projection.value}


@dataclass(frozen=True)
class Limits:
    """Explicit ceilings. Exceeding one is an error; graph elements are never dropped."""

    max_activities: int
    max_transitions: int


class GraphLimitExceededError(Exception):
    def __init__(self, kind: str, limit: int, actual: int) -> None:
        super().__init__(f"{actual} distinct {kind} exceed the limit of {limit}")
        self.kind = kind
        self.limit = limit
        self.actual = actual


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def node_id(projection: Projection, activity: str, lifecycle: str | None) -> uuid.UUID:
    return uuid.uuid5(
        NAMESPACE, canonical_json(["node", projection.value, activity, lifecycle]).decode()
    )


def edge_id(source: uuid.UUID, target: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, canonical_json(["edge", str(source), str(target)]).decode())


def node_sort_key(activity: str, lifecycle: str | None) -> tuple[bytes, bool, bytes]:
    """Byte order of the label, then no lifecycle before any lifecycle."""
    return (activity.encode(), lifecycle is not None, (lifecycle or "").encode())


@dataclass(frozen=True)
class ActivityNode:
    id: uuid.UUID
    activity: str
    lifecycle: str | None
    occurrences: int  # events projected onto this node
    cases: int  # distinct cases with at least one such event
    starts: int  # cases whose first observed event is this node
    ends: int  # cases whose last observed event is this node

    def canonical(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "activity": self.activity,
            "lifecycle": self.lifecycle,
            "occurrences": self.occurrences,
            "cases": self.cases,
            "starts": self.starts,
            "ends": self.ends,
        }


@dataclass(frozen=True)
class TransitionEdge:
    id: uuid.UUID
    source: uuid.UUID
    target: uuid.UUID
    occurrences: int  # adjacent event pairs within a case
    cases: int  # distinct cases with at least one such pair

    def canonical(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "source": str(self.source),
            "target": str(self.target),
            "occurrences": self.occurrences,
            "cases": self.cases,
        }


@dataclass(frozen=True)
class ProcessGraph:
    """A directly-follows graph: observed successions, not causality (ADR-0018)."""

    config: DiscoveryConfig
    events: int
    cases: int
    nodes: tuple[ActivityNode, ...]
    edges: tuple[TransitionEdge, ...]
    # The versions that produced the graph: the running ones, or a stored model's own.
    algorithm_version: str = ALGORITHM_VERSION
    schema_version: int = MODEL_SCHEMA_VERSION
    _checksum: str = field(default="", init=False, repr=False, compare=False)

    @property
    def start_nodes(self) -> tuple[ActivityNode, ...]:
        return tuple(node for node in self.nodes if node.starts > 0)

    @property
    def end_nodes(self) -> tuple[ActivityNode, ...]:
        return tuple(node for node in self.nodes if node.ends > 0)

    def canonical(self) -> dict[str, Any]:
        """The deterministic result. Execution metadata (times, durations) never enters it."""
        return {
            "schema_version": self.schema_version,
            "algorithm": ALGORITHM,
            "algorithm_version": self.algorithm_version,
            "config": self.config.normalized(),
            "events": self.events,
            "cases": self.cases,
            "nodes": [node.canonical() for node in self.nodes],
            "edges": [edge.canonical() for edge in self.edges],
        }

    def canonical_bytes(self) -> bytes:
        return canonical_json(self.canonical())

    def checksum(self) -> str:
        if not self._checksum:
            object.__setattr__(
                self, "_checksum", hashlib.sha256(self.canonical_bytes()).hexdigest()
            )
        return self._checksum
