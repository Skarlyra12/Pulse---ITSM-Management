"""Identity of a conformance result (ADR-0046), and the budgets behind it.

``cache_key`` = SHA-256 of the canonical JSON of the dataset's fingerprint, the model's checksum,
the algorithm and its version, the result schema version and the normalised configuration, the
budgets included. The result ID is the UUIDv5 of that key, in a namespace of its own: the same
inputs always name the same result, and a new algorithm version, rule, budget, dataset or model
names a new one. A limit that only refuses, the event limit, is not part of an identity.

The budgets travel as one structure, the engine's ``Budgets``: from the settings at the request,
into the job's ``config``, and from there back to the engine, so that a worker with other settings
computes what was asked. Only the two functions below name the values one by one.
"""

import hashlib
import uuid
from collections.abc import Mapping
from typing import Any

from pulse.config import Settings
from pulse.modules.conformance.engine import (
    ALGORITHM,
    ALGORITHM_VERSION,
    SCHEMA_VERSION,
    Budgets,
    canonical_json,
)

RESULT_NAMESPACE = uuid.UUID("7a0d4c2e-9b15-4f68-a3d2-61c8e5b90f47")


def budgets_of_settings(settings: Settings) -> Budgets:
    """The budgets that a request made now asks for."""
    return Budgets(
        check_per_form=settings.conformance_check_pairs_per_form,
        check_per_result=settings.conformance_check_pairs_per_result,
        alignment_per_form=settings.conformance_alignment_size_per_form,
        alignment_per_result=settings.conformance_alignment_size_per_result,
    )


def budgets_of_config(config: Mapping[str, Any]) -> Budgets:
    """The budgets of a stored configuration: the inverse of ``Budgets.config``."""
    return Budgets(
        check_per_form=config["check"]["per_form"],
        check_per_result=config["check"]["per_result"],
        alignment_per_form=config["alignment"]["per_form"],
        alignment_per_result=config["alignment"]["per_result"],
    )


def cache_key_of(dataset_fingerprint: str, model_checksum: str, budgets: Budgets) -> str:
    content = {
        "dataset": dataset_fingerprint,
        "model": model_checksum,
        "algorithm": ALGORITHM,
        "algorithm_version": ALGORITHM_VERSION,
        "schema_version": SCHEMA_VERSION,
        "config": budgets.config(),
    }
    return hashlib.sha256(canonical_json(content)).hexdigest()


def result_id_for(key: str) -> uuid.UUID:
    return uuid.uuid5(RESULT_NAMESPACE, key)
