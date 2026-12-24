"""Native conformance engine (ADR-0044 to ADR-0046).

Pure computation: no database, HTTP, queue or other Pulse module is imported here (enforced by
import-linter). ``model`` reads a reference-model document with the standard library only.
"""

from pulse.modules.conformance.engine.model import (
    FORMAT,
    FORMAT_VERSION,
    Machine,
    Model,
    ModelLimits,
    ModelRefused,
    read_document,
)

__all__ = [
    "FORMAT",
    "FORMAT_VERSION",
    "Machine",
    "Model",
    "ModelLimits",
    "ModelRefused",
    "read_document",
]
