"""Native process analytics engine (ADR-0028 to ADR-0031).

Pure computation on Polars frames: no database, HTTP, queue or other Pulse module is
imported here (enforced by import-linter). Callers hand it events and the model they are
scoped to, and receive an ``AnalyticsResult``.
"""

from pulse.modules.analytics.engine.analysis import UnsupportedModelError, analyse, analyse_ordered
from pulse.modules.analytics.engine.config import (
    ALGORITHM,
    ALGORITHM_VERSION,
    HISTOGRAM_EDGES,
    RESULT_SCHEMA_VERSION,
    SUPPORTED_MODELS,
    AnalyticsConfig,
    CompletionPolicy,
    LifecyclePolicy,
    ModelEdge,
    ModelInput,
    ModelNode,
    Projection,
    ResourcePolicy,
    canonical_json,
)
from pulse.modules.analytics.engine.invariants import violations
from pulse.modules.analytics.engine.lifecycle import AmbiguityReason, ExecutionStatus
from pulse.modules.analytics.engine.result import (
    CASE_COLUMNS,
    EXECUTION_COLUMNS,
    REWORK_COLUMNS,
    ActivityMetric,
    AnalyticsResult,
    TransitionMetric,
)
from pulse.modules.analytics.engine.statistics import Distribution, Metric, distribution_of
from pulse.modules.analytics.engine.temporal import (
    INPUT_SCHEMA,
    CaseStatus,
    ModelMismatchError,
    order_events,
)

__all__ = [
    "ALGORITHM",
    "ALGORITHM_VERSION",
    "CASE_COLUMNS",
    "EXECUTION_COLUMNS",
    "HISTOGRAM_EDGES",
    "INPUT_SCHEMA",
    "RESULT_SCHEMA_VERSION",
    "REWORK_COLUMNS",
    "SUPPORTED_MODELS",
    "ActivityMetric",
    "AmbiguityReason",
    "AnalyticsConfig",
    "AnalyticsResult",
    "CaseStatus",
    "CompletionPolicy",
    "Distribution",
    "ExecutionStatus",
    "LifecyclePolicy",
    "Metric",
    "ModelEdge",
    "ModelInput",
    "ModelMismatchError",
    "ModelNode",
    "Projection",
    "ResourcePolicy",
    "TransitionMetric",
    "UnsupportedModelError",
    "analyse",
    "analyse_ordered",
    "canonical_json",
    "distribution_of",
    "order_events",
    "violations",
]
