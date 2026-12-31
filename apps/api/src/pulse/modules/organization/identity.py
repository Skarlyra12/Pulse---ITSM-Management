"""The identity of rules and results (ADR-0050).

A result's cache key names what it is computed from: the dataset's fingerprint, the algorithm and
its version, the schema version, the rules of the record that the computation follows and, for an
evaluation, the checksum of the rule. No limit and no setting is part of it. The result's ID is
the UUIDv5 of the key, in a namespace of its own for each kind, so the same inputs always name the
same result.
"""

import hashlib
import uuid
from typing import Any

from pulse.modules.organization.engine import (
    NETWORK_ALGORITHM,
    NETWORK_ALGORITHM_VERSION,
    NETWORK_CONFIG,
    SCHEMA_VERSION,
    SLA_ALGORITHM,
    SLA_ALGORITHM_VERSION,
    SLA_CONFIG,
    canonical_json,
)

# Fixed for good: changing one would give every stored rule or result another ID.
SLA_RULE_NAMESPACE = uuid.UUID("5a3f0c1e-7b62-4d0a-9a4e-2f6c8b1d4e97")
ORGANIZATION_RESULT_NAMESPACE = uuid.UUID("c2d81b4a-0e95-4f37-8b6a-91d5a7e3f204")
SLA_RESULT_NAMESPACE = uuid.UUID("8e74a2d9-3c10-4b85-a2f1-6d0b9c5e7a38")


def _key(content: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(content)).hexdigest()


def rule_id_for(checksum: str) -> uuid.UUID:
    return uuid.uuid5(SLA_RULE_NAMESPACE, checksum)


def analysis_cache_key(dataset_fingerprint: str) -> str:
    return _key(
        {
            "dataset": dataset_fingerprint,
            "algorithm": NETWORK_ALGORITHM,
            "algorithm_version": NETWORK_ALGORITHM_VERSION,
            "schema_version": SCHEMA_VERSION,
            "config": NETWORK_CONFIG,
        }
    )


def evaluation_cache_key(dataset_fingerprint: str, rule_checksum: str) -> str:
    return _key(
        {
            "dataset": dataset_fingerprint,
            "algorithm": SLA_ALGORITHM,
            "algorithm_version": SLA_ALGORITHM_VERSION,
            "schema_version": SCHEMA_VERSION,
            "config": SLA_CONFIG,
            "rule": rule_checksum,
        }
    )


def analysis_id_for(cache_key: str) -> uuid.UUID:
    return uuid.uuid5(ORGANIZATION_RESULT_NAMESPACE, cache_key)


def evaluation_id_for(cache_key: str) -> uuid.UUID:
    return uuid.uuid5(SLA_RESULT_NAMESPACE, cache_key)
