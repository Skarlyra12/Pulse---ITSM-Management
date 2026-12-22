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
    clustering,
    comparison,
)
from pulse.modules.variants.engine.filters import CaseFilter

# One namespace for each kind of computation, so that two kinds can never name one result.
GROUPING_NAMESPACE = uuid.UUID("5b0e5f0a-7d3c-4c1e-9a64-2f8e1d7b3c90")
COMPARISON_NAMESPACE = uuid.UUID("c3a91d47-2e68-4f0b-8b15-6d9f4a2c7e31")
CLUSTERING_NAMESPACE = uuid.UUID("8e4f2b6a-1c95-4d37-a0b8-5f2d9c7e4a16")

# The versions of ``variant-grouping`` that a clustering reads (ADR-0040). A new version of the
# grouping is refused until it is declared here.
CLUSTERING_GROUPING_VERSIONS = ("1.0.0",)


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


def comparison_cache_key(
    grouping_id: uuid.UUID,
    grouping_checksum: str,
    filter_a: CaseFilter,
    filter_b: CaseFilter,
    max_steps: int,
) -> str:
    """Both filters in their canonical form, so that two spellings of one filter are one key."""
    content = {
        "grouping_id": str(grouping_id),
        "grouping_checksum": grouping_checksum,
        "algorithm": comparison.ALGORITHM,
        "algorithm_version": comparison.ALGORITHM_VERSION,
        "schema_version": comparison.SCHEMA_VERSION,
        "filter_a": filter_a.canonical(),
        "filter_b": filter_b.canonical(),
        "max_steps": max_steps,
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def comparison_id_for(key: str) -> uuid.UUID:
    return uuid.uuid5(COMPARISON_NAMESPACE, key)


def clustering_cache_key(
    grouping_id: uuid.UUID, grouping_checksum: str, max_variants: int, max_steps: int
) -> str:
    """Both budgets are part of the key: another budget is another clustering (ADR-0042)."""
    content = {
        "grouping_id": str(grouping_id),
        "grouping_checksum": grouping_checksum,
        "algorithm": clustering.ALGORITHM,
        "algorithm_version": clustering.ALGORITHM_VERSION,
        "schema_version": clustering.SCHEMA_VERSION,
        "max_variants": max_variants,
        "max_steps": max_steps,
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def clustering_id_for(key: str) -> uuid.UUID:
    return uuid.uuid5(CLUSTERING_NAMESPACE, key)
