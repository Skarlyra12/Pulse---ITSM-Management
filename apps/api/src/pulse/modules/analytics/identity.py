"""Analytics result identity (ADR-0030): what a result is computed from names it.

``cache_key`` = SHA-256 of the canonical JSON of the dataset fingerprint, the model's
identity and checksum, the algorithm and its version, the result schema version and the
normalized configuration (completion, lifecycle, temporal and statistical policies). The
result ID is the UUIDv5 of that key: the same inputs always name the same result, and a
new algorithm version, policy or model names a new one.
"""

import hashlib
import uuid

from pulse.modules.analytics.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    RESULT_SCHEMA_VERSION,
    AnalyticsConfig,
    canonical_json,
)

RESULT_NAMESPACE = uuid.UUID("c3e0a7f2-6b8d-4e51-9a3c-1f7d2b9e4a60")


def cache_key(
    dataset_fingerprint: str,
    model_id: uuid.UUID,
    model_checksum: str,
    config: AnalyticsConfig,
    algorithm_version: str = ALGORITHM_VERSION,
) -> str:
    content = {
        "dataset": dataset_fingerprint,
        "model": {"id": str(model_id), "checksum": model_checksum},
        "algorithm": ALGORITHM,
        "algorithm_version": algorithm_version,
        "schema_version": RESULT_SCHEMA_VERSION,
        "config": config.normalized(),
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def result_id_for(key: str) -> uuid.UUID:
    return uuid.uuid5(RESULT_NAMESPACE, key)
