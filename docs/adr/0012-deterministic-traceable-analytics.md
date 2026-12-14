# ADR-0012: Deterministic, explainable, traceable analytics

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Process mining results drive decisions about real work: where cases wait, who hands work
to whom, which cases deviate from the intended process. A number a user cannot
reproduce or trace back to events is worse than no number. The brief rules out fake
analytics, hardcoded metrics, and any LLM dependency in the mining engine.

## Decision

All analytics in Pulse follow five rules. They become test obligations from the first
analytics phase onward.

1. **Deterministic.** The same event log version, algorithm and parameters produce the
   same result, down to the byte where the format allows. Randomised algorithms take an
   explicit seed, which is stored with the result. Ordering is defined, never
   hash-dependent.
2. **Traceable to source events.** Every reported figure can be expanded into the cases
   and events that produced it. A directly-follows edge `A → B` with count 412 links to
   those 412 pairs. Events keep their provenance: source file, content hash, and row or
   XML position.
3. **Recorded provenance.** Each stored result records the event log version, filters,
   algorithm, parameters, and library versions (Pulse, Polars, NetworkX) that produced it.
4. **Explainable.** Each metric has a written definition (see the
   [glossary](../architecture/glossary.md)) that states its formula and how it treats
   edge cases, such as missing timestamps, concurrent events or incomplete cases. The UI
   links to the definitions.
5. **No generative models in the engine.** Discovery, analytics, conformance and
   simulation use algorithms with known semantics. An LLM may later help users phrase
   questions or read results; that would be a separate, optional module that never
   produces figures.

No metric is shown until there are events to compute it from. Empty states say so
plainly; the Phase 00 web shell already does.

## Alternatives considered

- **Opaque precomputed dashboards.** Fast to build, but users cannot audit them.
- **LLM-generated insights.** Non-deterministic and unverifiable; excluded by the brief
  and by rule 1.

## Consequences

- Results tables carry provenance columns, and analyses keep or can recompute the
  event-level lineage. This costs storage and design effort in every analytics phase.
- Correctness is testable: synthetic logs with known ground truth
  ([dataset strategy](../architecture/synthetic-dataset-strategy.md)) give exact expected
  values.
