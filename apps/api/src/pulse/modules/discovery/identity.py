"""Model identity (ADR-0019): what a model is computed from decides what it is called.

``cache_key`` = SHA-256 of the canonical JSON of the dataset fingerprint, the algorithm
and its version, the model schema version and the normalized configuration. The model
ID is the UUIDv5 of that key, so the same inputs always name the same model, and a new
algorithm version names a new one.
"""

import hashlib
import uuid

from pulse.modules.discovery.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    MODEL_SCHEMA_VERSION,
    DiscoveryConfig,
    canonical_json,
)

MODEL_NAMESPACE = uuid.UUID("5b0f4a0e-8f0c-4a52-9d2a-7e0c3c1d6b41")


def cache_key(
    dataset_fingerprint: str, config: DiscoveryConfig, algorithm_version: str = ALGORITHM_VERSION
) -> str:
    content = {
        "dataset": dataset_fingerprint,
        "algorithm": ALGORITHM,
        "algorithm_version": algorithm_version,
        "schema_version": MODEL_SCHEMA_VERSION,
        "config": config.normalized(),
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def model_id_for(key: str) -> uuid.UUID:
    return uuid.uuid5(MODEL_NAMESPACE, key)
