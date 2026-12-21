"""Variant result identity (ADR-0040): what a result is computed from names it.

``cache_key`` = SHA-256 of the canonical JSON of the inputs of the computation. For a grouping
those are the dataset's fingerprint, the algorithm and its version, the result schema version and
the normalised configuration (step rule and same-instant rule). The result ID is the UUIDv5 of
that key, in a namespace of its own for each kind of computation: the same inputs always name the
same result, and a new algorithm version, rule or dataset names a new one.

A limit that only refuses, such as the event limit, is not part of an identity. The versions of
Pulse, Python and Polars are stored beside a result and are in neither its key nor its checksum.
"""

import hashlib
import uuid

from pulse.modules.variants.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    CONFIG,
    SCHEMA_VERSION,
    canonical_json,
)

# One namespace for each kind of computation, so that two kinds can never name one result.
GROUPING_NAMESPACE = uuid.UUID("5b0e5f0a-7d3c-4c1e-9a64-2f8e1d7b3c90")


def grouping_cache_key(dataset_fingerprint: str, algorithm_version: str = ALGORITHM_VERSION) -> str:
    content = {
        "dataset": dataset_fingerprint,
        "algorithm": ALGORITHM,
        "algorithm_version": algorithm_version,
        "schema_version": SCHEMA_VERSION,
        "config": CONFIG,
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def grouping_id_for(key: str) -> uuid.UUID:
    return uuid.uuid5(GROUPING_NAMESPACE, key)
