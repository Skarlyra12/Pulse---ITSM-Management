# ADR-0030: Analytics result identity, versioning, execution and caching

- Status: Accepted with qualifications (architectural review 04, 2026-12-18)
- Date: 2026-12-14
- Amended by: [ADR-0043](0043-one-runner-for-leased-jobs.md) (accepted 2026-12-23), for the
  note that the leased job machinery is duplicated: it is shared now.

## Context

An analytics result depends on a dataset, the process model whose transitions it measures,
the engine version, and the policies of ADR-0028 and ADR-0029. Reruns must be recognisable
as the same result, and different policies as different results. The computation reads up
to millions of events and has to survive the same failures as discovery: duplicate
deliveries, workers that die or stall, datasets deleted midway.

## Decision

**Scope.** A computation is requested for a **stored process model** and runs over its
dataset's events. Transition metrics are reported per model edge, with the model's edge
identities. Case and activity metrics do not depend on the model, but are computed in the
same pass.

**Identity.** `cache_key` is the SHA-256 of the canonical JSON of:

- the dataset fingerprint;
- the model's ID and graph checksum;
- the algorithm (`performance`) and its version;
- the result schema version;
- the *normalized configuration*, which spells out the completion policy (end and start
  activities, in byte order), the lifecycle pairing policy, and the temporal and
  statistical rules this version applies (UTC microseconds, canonical order, the
  definition of an execution, Hyndman-Fan 7 quantiles, half-even rounding, the histogram
  bins).

The result ID is the UUIDv5 of the key. The same inputs always name the same result.
Another policy, model or engine version names another.

**Checksum: content, not identity.** The result checksum is the SHA-256 of the canonical
result. That covers the summary, every metric and distribution, and digests of every
observation row (cases, executions, rework). Events are named in it by their source
position, and the model by its graph checksum. Like a graph checksum (ADR-0019), it
describes content: the same log imported from CSV, JSON or XES gives the same checksum,
and the result ID tells the three results apart. Execution metadata never enters it.

**Compatibility with discovery versions.** The engine reproduces the adjacency of the
directly-follows graph, `dfg` 1.0.0, model schema 1. A model from any other version is
refused at request time (`model-not-supported`) and again by the worker
(`model_version_unsupported`): its edges might count pairs differently. Every result also
proves its model matches its events: each transition's pair count must equal the model's
count for that edge, or the result is not stored.

**Execution** follows discovery (ADR-0021), on the shared lease protocol:

- *Requests* are idempotent. A partial unique index allows one live job per cache key,
  so identical concurrent requests share it; a completed result answers with 200.
- *Claims, fencing and recovery* come from `pulse.leasing`. Every write transaction
  begins with a fenced lease renewal, and a reconciler hands over lost jobs.
- *Snapshot.* Dataset identity, model and events are read in one REPEATABLE READ
  transaction. Retries are for infrastructure errors only.
- *Publication* is atomic. The result and all its tables are written with `COPY`, with
  the job's completion, in one transaction that holds the dataset against deletion.
  Results are immutable: triggers refuse every UPDATE. They go only with their dataset or
  model, by cascade.
- *Stable failure codes:* `dataset_not_found`, `dataset_changed`, `model_not_found`,
  `model_changed`, `model_version_unsupported`, `algorithm_version_mismatch`,
  `too_many_events`, `invariant_violation`, `attempts_exhausted`, `internal_error`.
- *Limits:* `PULSE_ANALYTICS_MAX_EVENTS` (1,000,000), a lease of 600 s, three attempts.
  The event limit is half discovery's. Analytics holds more per event: about 0.9 KiB at
  peak against 0.48 KiB, measured at 1M events. With it, two concurrent jobs fit the
  worker's 3 GiB limit ([resource budget](../operations/resource-budget.md)). A larger
  dataset is refused at request time (`dataset-too-large`), never killed halfway.

**Caching.** A stored result *is* the cache: a repeated request answers from it, in 14 to
30 ms (measured). Rankings and overlays are derived from it on request (ADR-0031,
ADR-0032) and not stored. No other cache or store is added.

## Alternatives considered

- **Analytics on the dataset alone, without a model.** Transition metrics would then need
  a projection of their own and could drift from the model the explorer draws. Rejected.
  The model is the scope, and its counts are the invariant.
- **A dataset-specific checksum** (event IDs and model ID in it). It would give three
  checksums for one log in three formats, as Phase 04's first integration test showed.
  Rejected for content, like the graph checksum.
- **Storing rankings.** A ranking is a cheap function of stored statistics and parameters
  the reader chooses. Storing one per parameter set is a second store for no gain.

## Consequences

- A result can be cited by ID and checked by checksum, and its policy is part of what the
  ID names.
- Changing the engine's semantics requires a new `ALGORITHM_VERSION`, and with it new
  results. Old results stay readable as they were computed.
- Persistence is the largest stage for large logs, because every case and lifecycle
  observation is stored for provenance (measured in the Phase 04 benchmark).

## Review 04 qualifications (2026-12-18)

Accepted at the [final architectural review of Phase 04](../engineering/ai-engineering/readiness/phase-04-review.md) with these
qualifications. Backlog entries are in the [technical backlog](../engineering/technical-backlog.md).

- **Retention is not decided.** Every completion or resource policy stores a full copy
  of the case and execution rows; jobs and results per model are unbounded in local
  mode, and a model's list of results is not paged (TB-06). Retention is decided by an
  amendment to this record.
- The 1,000,000-event limit rests on about 0.9 KiB per event measured on benign logs;
  lifecycle-dense and long-identifier logs were not measured at the limit (TB-04).
- ADR-0012 rule 3 (the library versions recorded with each result) is not met:
  results record the algorithm and schema versions, not the library versions.
  Inherited from Phase 02, and recorded here as a known gap.
- The leased job machinery duplicates discovery's and ingestion's (TB-13).
