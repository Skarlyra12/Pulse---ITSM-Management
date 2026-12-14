# ADR-0014: Event storage, identity, ordering and immutability

- Status: Proposed
- Date: 2026-12-14

## Context

Every later analysis (discovery, performance, conformance) depends on how events are
identified, ordered and kept. A wrong case grouping, a reordered tie, or a silently
changed event would invalidate results without any visible error. The Phase 00 review
asked for explicit semantics before any algorithm is built.

## Decision

**Storage.** PostgreSQL is the authoritative event store (`event`, owned by Event Log
Management). Polars is the in-memory engine for transformation and analysis. Parquet
snapshots may be added later as a derived, rebuildable cache, never as a second source
of truth. No other database (DuckDB, ClickHouse) is added without measurements; the
[Phase 01 baseline](../benchmarks/phase-01-ingestion.md) is the starting point.

**Datasets.** A dataset is one imported event log. It is written while `staging`
(invisible), becomes `published` in one transaction, and is then immutable.
Re-importing the same name creates version *n + 1*, where *n* is the highest surviving
version; earlier versions stay unchanged and reproducible. The dataset ID is the stable
identity: after the newest version is deleted, its number can be assigned again. Deletion (local mode only) removes a dataset and all its events.

| Semantic | Rule |
| --- | --- |
| Case identity | `case_id` is a string, scoped to its dataset. `C1` in two datasets is two different cases |
| Event identity | `event_id = uuid5(dataset_id, source_sequence)`: deterministic, so an interrupted import cannot create duplicates |
| Source provenance | `source_sequence` is the 1-based position of the record in the source: the data row of a CSV (header excluded), the element of a JSON array, the event of an XES file in document order. Together with the dataset's file name, SHA-256 and mapping, every event leads back to its source record |
| Timestamp | Timezone-aware, stored as UTC, microsecond precision (PostgreSQL `timestamptz`). Instants outside years 1–9999 in UTC are rejected per record. An ISO date without a time (`2026-03-02`) means midnight and, having no offset, still needs `assume_timezone` |
| Missing timezone | Rejected (`timestamp_without_timezone`) unless the import declares `assume_timezone`. Never guessed. Local times skipped by DST are rejected; times that occur twice take their first occurrence and are counted as a warning |
| Canonical order | `case_id`, then `timestamp`, then `source_sequence`. `case_id` and `activity` use the `"C"` collation, so ordering is byte (code point) order on every server, independent of the database locale. Index `(dataset_id, case_id, timestamp, source_sequence)` |
| Ties | Events of one case with equal timestamps are ordered by source position. This is a **deterministic convention, not a claim about causal order**; the quality report counts such groups (`ambiguous_ordering`) |
| Unstorable text | NUL characters and unpaired surrogates cannot be stored in PostgreSQL; a record containing them is rejected (`invalid_character`), never truncated |
| Duplicates | Events identical in every canonical field are reported as *duplicate candidates* and **kept**. Pulse never deletes them, because the source may have recorded two real occurrences |
| Repeated activities | An activity occurring several times in a case is legitimate (rework, loops) and is never treated as a duplicate |
| Immutability | Database triggers reject `UPDATE` on `event`, `INSERT` of an event into a published dataset, and `UPDATE` of a published dataset row. The application deletes only whole datasets; deleting individual event rows is not exposed (a database administrator could still do it, which no trigger prevents, so that cascade deletion keeps working) |
| Retention | Datasets are kept until deleted. Staged uploads are removed when their job finishes. Ingestion reports and rejections outlive a deleted dataset; they contain no event values |

## Alternatives considered

- **Columnar store (DuckDB or Parquet) as the primary store.** It is faster for scans, but
  adds a second consistency model. The Phase 01 baseline does not justify it yet.
- **Random event IDs.** Simpler, but a retried import could not recognise its own events.
- **Deduplicating identical events.** It changes what the source recorded, and repeated
  activities make "duplicate" ambiguous. Reporting is honest; removing is not.
- **Inferring missing time zones (server zone, or the browser's).** It produces plausible
  but wrong instants; rejected.

## Consequences

- Every figure in later phases can be traced to `(dataset_id, source_sequence)`.
- Corrections mean importing a new version; nothing is edited in place.
- Tie order is stable across runs and machines, and the report says where ordering is
  only conventional.
