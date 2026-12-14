"""Native process discovery engine (ADR-0017).

Pure computation on Polars frames: no database, HTTP, queue or other Pulse module is
imported here (enforced by import-linter). Callers hand it events and receive a
``ProcessGraph``.
"""

from pulse.modules.discovery.engine.dfg import (
    INPUT_SCHEMA,
    discover,
    discover_ordered,
    order_events,
)
from pulse.modules.discovery.engine.invariants import violations
from pulse.modules.discovery.engine.model import (
    ALGORITHM,
    ALGORITHM_VERSION,
    MODEL_SCHEMA_VERSION,
    ActivityNode,
    DiscoveryConfig,
    GraphLimitExceededError,
    Limits,
    ProcessGraph,
    Projection,
    TransitionEdge,
    canonical_json,
    edge_id,
    node_id,
)

__all__ = [
    "ALGORITHM",
    "ALGORITHM_VERSION",
    "INPUT_SCHEMA",
    "MODEL_SCHEMA_VERSION",
    "ActivityNode",
    "DiscoveryConfig",
    "GraphLimitExceededError",
    "Limits",
    "ProcessGraph",
    "Projection",
    "TransitionEdge",
    "canonical_json",
    "discover",
    "discover_ordered",
    "edge_id",
    "node_id",
    "order_events",
    "violations",
]
