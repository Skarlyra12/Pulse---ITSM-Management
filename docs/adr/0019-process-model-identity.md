# ADR-0019: Process model identity, versioning and canonical form

- Status: Accepted (Phase 02 review, with the corrections of findings F-07 to F-12)
- Date: 2026-12-14

## Context

A process model is a derived artifact. Its users must be able to tell whether two
models are the same, which inputs produced a model, and whether it is still what the
current code would compute. Results must not depend on Python's randomised `hash`, on
row order, or on when and where they were computed.

## Decision

**Three identities, never interchangeable** (made explicit at review 02, F-07):

| Identity | Names | Derived from | Used for |
| --- | --- | --- | --- |
| **Dataset** | One imported, immutable event log | Dataset ID; its fingerprint guards it | Reading events and provenance |
| **Process model** | One computation for one dataset | Dataset fingerprint + algorithm + versions + normalized configuration (cache key → model ID) | Caching, lookup, storage, provenance (through the model's dataset) |
| **Graph checksum** | The content of a canonical graph | The canonical form, without the dataset | Comparing results: equal checksums mean equal graphs, even across datasets |

Rules: a model is found only by its ID or its dataset, never by its checksum; the cache
is per dataset (the fingerprint is in the key); provenance always queries the model's
own dataset. Two datasets with identical events therefore share a checksum and nothing
else: separate jobs, models and evidence. A test imports one log twice and checks exactly
that, including that deleting one dataset leaves the other's model and evidence intact.

**Identity of inputs.**

| Name | Definition |
| --- | --- |
| Dataset fingerprint | SHA-256 of canonical JSON of the dataset ID, source SHA-256, parser version and event count. Published datasets are immutable (triggers), so the ID determines the content; the rest guards against a mistaken identity |
| Cache key | SHA-256 of canonical JSON of the fingerprint, algorithm (`dfg`), algorithm version, model schema version and normalized configuration (`{"projection": …}`, defaults spelled out) |
| Model ID | UUIDv5 of the cache key in a fixed namespace: the same inputs always name the same model |

**Identity of elements.** Node ID: UUIDv5 of `["node", projection, activity,
lifecycle]`. Edge ID: UUIDv5 of `["edge", source ID, target ID]`. Both use a fixed
namespace and canonical JSON, never `hash()`. A test checks that they are the same under
different `PYTHONHASHSEED` values.

**Canonical form.** JSON with keys sorted, no whitespace, UTF-8 and integers only:
schema version, algorithm, algorithm version, configuration, totals, nodes, and edges.
Nodes are sorted by the UTF-8 bytes of the activity, then lifecycle (none first); edges
by source, then target. The **checksum** is the SHA-256 of these bytes. Execution
metadata (timestamps, durations, worker, attempts) is never part of it; per-stage timings
are stored on the job instead. Because the dataset is not in the canonical form, the
same log imported as CSV, JSON or XES gives the same checksum (tested).

**Versions.**

- `ALGORITHM_VERSION` (now `1.0.0`) changes with any change that can alter a result. A
  test pins the checksum of the brief's example, so an unintended change fails, and an
  intended one must bump the version.
- `MODEL_SCHEMA_VERSION` (now `1`) changes when the stored form changes.
- Both enter the cache key, so a new version names new models. Old models stay readable
  and immutable; the API marks them `current: false`.
- A job created for one version but run by a worker with another fails with
  `algorithm_version_mismatch`; it is never quietly computed with different code.

**Storage.** `process_model` with its activities and transitions, written once in one
transaction. Triggers refuse every `UPDATE`; rows go only when their dataset is
deleted. Each stored model can be turned back into a `ProcessGraph` whose checksum must
equal the stored one; a test checks this for every fixture. A model already stored with
a different checksum for the same key is an error, never a silent overwrite.

## Alternatives considered

- **Random model IDs.** Identical requests would yield distinct models, and caching would
  need a separate lookup. Rejected.
- **Including the dataset ID in the checksum.** It would make identical graphs from
  different datasets look different, and hide cross-format equality. Rejected: the
  dataset is part of the model's identity, not of its result.
- **Storing the canonical JSON blob.** Up to about 15 MiB at the transition limit, and
  not queryable. The rows reproduce it exactly, so it is not stored.

## Consequences

- "Is this the same model?" is answered by comparing checksums; "is it current?" by its
  versions.
- Recomputing is never needed to serve a model, and never happens silently.
