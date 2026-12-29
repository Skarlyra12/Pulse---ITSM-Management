"""The canonical form behind the checksums of both computations (ADR-0050).

The digest of a table is the method of ADR-0040: the column names, then every row in
primary-key order.
"""

import hashlib
import json
from typing import Any

import polars as pl

# The shape of a stored result: part of the identity of both computations.
SCHEMA_VERSION = 1


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def table_digest(frame: pl.DataFrame) -> str:
    """SHA-256 over the column names, then one JSON array a row, in the order of the frame.

    The frame has the columns of its table, in primary-key order already.
    """
    hasher = hashlib.sha256()
    hasher.update(canonical_json(frame.columns))
    for chunk in frame.iter_slices(50_000):
        for row in chunk.iter_rows():
            hasher.update(canonical_json(list(row)))
            hasher.update(b"\n")
    return hasher.hexdigest()
