"""Native variant engines (ADR-0039 to ADR-0042).

Pure computation on Polars frames: no database, HTTP, queue or other Pulse module is imported
here (enforced by import-linter). This package exports the grouping: events in, a ``Grouping``
out. The comparison and cluster engines are imported from their own files.
"""

from pulse.modules.variants.engine.canonical import (
    canonical,
    canonical_json,
    checksum,
    table_digest,
)
from pulse.modules.variants.engine.grouping import (
    ACTIVITY_SCHEMA,
    ALGORITHM,
    ALGORITHM_VERSION,
    CASE_SCHEMA,
    CONFIG,
    INPUT_COLUMNS,
    SCHEMA_VERSION,
    VARIANT_SCHEMA,
    Grouping,
    GroupingTotals,
    group,
)
from pulse.modules.variants.engine.invariants import violations

__all__ = [
    "ACTIVITY_SCHEMA",
    "ALGORITHM",
    "ALGORITHM_VERSION",
    "CASE_SCHEMA",
    "CONFIG",
    "INPUT_COLUMNS",
    "SCHEMA_VERSION",
    "VARIANT_SCHEMA",
    "Grouping",
    "GroupingTotals",
    "canonical",
    "canonical_json",
    "checksum",
    "group",
    "table_digest",
    "violations",
]
