"""Native conformance engine (ADR-0044 to ADR-0046).

Pure computation: no database, HTTP, queue or other Pulse module is imported here (enforced by
import-linter). ``model`` reads a reference-model document with the standard library only.
``result`` checks an event log against a model: ``conformance``, or its stages one by one, of
which the first, ``forms``, is imported from the file of that name. ``violations`` holds a
result against the invariants, and nothing is stored while it answers a line.
"""

from pulse.modules.conformance.engine.alignment import (
    EXTRA,
    MISSING,
    SYNCHRONOUS,
    Alignment,
    align,
    points,
)
from pulse.modules.conformance.engine.canonical import (
    ALGORITHM,
    ALGORITHM_VERSION,
    SCHEMA_VERSION,
    canonical_json,
    table_digest,
)
from pulse.modules.conformance.engine.forms import INPUT_COLUMNS, Form, Forms
from pulse.modules.conformance.engine.invariants import violations
from pulse.modules.conformance.engine.model import (
    FORMAT,
    FORMAT_VERSION,
    Machine,
    Model,
    ModelLimits,
    ModelRefused,
    read_canonical,
    read_document,
)
from pulse.modules.conformance.engine.result import (
    ACTIVITY_SCHEMA,
    CASE_SCHEMA,
    DEVIATION_SCHEMA,
    FORM_SCHEMA,
    Alignments,
    Budgets,
    Checks,
    Result,
    TooManyDeviationsError,
    Totals,
    align_forms,
    assemble,
    check_forms,
    conformance,
)
from pulse.modules.conformance.engine.verdicts import Check, check

__all__ = [
    "ACTIVITY_SCHEMA",
    "ALGORITHM",
    "ALGORITHM_VERSION",
    "CASE_SCHEMA",
    "DEVIATION_SCHEMA",
    "EXTRA",
    "FORMAT",
    "FORMAT_VERSION",
    "FORM_SCHEMA",
    "INPUT_COLUMNS",
    "MISSING",
    "SCHEMA_VERSION",
    "SYNCHRONOUS",
    "Alignment",
    "Alignments",
    "Budgets",
    "Check",
    "Checks",
    "Form",
    "Forms",
    "Machine",
    "Model",
    "ModelLimits",
    "ModelRefused",
    "Result",
    "TooManyDeviationsError",
    "Totals",
    "align",
    "align_forms",
    "assemble",
    "canonical_json",
    "check",
    "check_forms",
    "conformance",
    "points",
    "read_canonical",
    "read_document",
    "table_digest",
    "violations",
]
