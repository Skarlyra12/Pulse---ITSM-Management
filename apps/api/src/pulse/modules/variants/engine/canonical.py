"""The canonical form of a result, and a grouping's checksum (ADR-0040).

The checksum covers every total and, through one digest per table, every column of every row.
It describes content only: no ID, cache key, dataset fingerprint, time of creation or library
version. One log imported from CSV, JSON or XES therefore gives one checksum.
"""

import hashlib
import json
from typing import Any

import polars as pl

from pulse.modules.variants.engine.grouping import (
    ACTIVITY_SCHEMA,
    ALGORITHM,
    ALGORITHM_VERSION,
    CASE_SCHEMA,
    CONFIG,
    SCHEMA_VERSION,
    VARIANT_SCHEMA,
    Grouping,
)


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def table_digest(frame: pl.DataFrame, columns: tuple[str, ...]) -> str:
    """SHA-256 over the column names, then one JSON array a row, in the order of the frame.

    The frame has to be in primary-key order already.
    """
    hasher = hashlib.sha256()
    hasher.update(canonical_json(list(columns)))
    for chunk in frame.select(columns).iter_slices(50_000):
        for row in chunk.iter_rows():
            hasher.update(canonical_json(list(row)))
            hasher.update(b"\n")
    return hasher.hexdigest()


def canonical(grouping: Grouping) -> dict[str, Any]:
    """Everything the checksum covers, with the tables as digests."""
    return {
        "algorithm": ALGORITHM,
        "algorithm_version": ALGORITHM_VERSION,
        "schema_version": SCHEMA_VERSION,
        "config": CONFIG,
        **grouping.totals.canonical(),
        "tables": {
            "variant_activity": table_digest(grouping.activities, tuple(ACTIVITY_SCHEMA)),
            "variant": table_digest(grouping.variants, tuple(VARIANT_SCHEMA)),
            "variant_case": table_digest(grouping.cases, tuple(CASE_SCHEMA)),
        },
    }


def checksum(grouping: Grouping) -> str:
    return hashlib.sha256(canonical_json(canonical(grouping))).hexdigest()
