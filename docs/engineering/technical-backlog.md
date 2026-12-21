# Technical backlog

Findings from architectural reviews that were accepted for later correction rather than
fixed before the merge. Each entry names its source, its severity, its impact, the
recommended disposition and the gate that closes it. Entries leave the backlog only when
the correction is merged with evidence, or when the owner records a different decision.

Gates:

- **Before Phase 05 (mandatory).** Corrected and accepted before Phase 05 begins. Phase
  04.1 (Hardening) carried these; none is open.
- **Deferred.** The owner deferred the work; it is scheduled when a phase plan takes it up.
- **Backlog.** Open; a phase brief (G0) may take it up.

## From architectural review 04 (Phase 04, 2026-12-18)

Source: the [final review of PR #10](ai-engineering/readiness/phase-04-review.md) at
`8620d0c`, merged into `main` as `924b120`. Finding numbers refer to that review. The
owner accepted the review as CONDITIONAL GO with these dispositions.

### Deferred

| ID | Finding | Severity | Impact | Recommended disposition | Gate | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TB-01 | **Missing drill-downs** (finding 1). The result page's quality and lifecycle counts (events at shared instants, duplicate-looking events, zero-elapsed pairs, single-event cases, the lifecycle counts) have no observation list; rework rows (`analytics_rework`) carry no event IDs, although ADR-0032 says every row does; the executions count of an activity without lifecycle events has no list in the UI. The reconciliation test covers cases, transitions, one activity's executions and rework, on one dataset | Major (the claims, corrected at review 04), minor (code) | Figures shown without a path to their source events (ADR-0012 rule 2); the README and threat-model claims were corrected to match | Add case filters or observation lists for the quality counts, store event IDs on rework rows, list executions for activities without lifecycle events, and extend the reconciliation test to every displayed aggregate; or reclassify the quality counts as indicators in ADR-0032 | Deferred (owner, review 04) | Open |

### Backlog (the smaller findings still open)

| ID | Finding | Severity | Impact | Recommended disposition | Gate | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TB-04 | Worst-case worker memory not measured (finding 5): the 1,000,000-event limit (`PULSE_ANALYTICS_MAX_EVENTS`) assumes about 0.9 KiB per event, measured on benign logs; the adversarial log measures about 1.8 KiB per event at 188,000 events. The [published benchmark](../benchmarks/phase-04-analytics.md) was measured on algorithm 1.0.0; 1.1.0 adds grouped counts over the execution rows and has not been measured | Minor | A lifecycle-dense or long-identifier XES log at the limit could exceed the worker's 3 GiB: the worker is killed, the job ends `attempts_exhausted`, and concurrent ingestion or discovery jobs die too (bounded retries, no loop) | Rerun the benchmark on the current algorithm version, with a lifecycle-dense and a long-identifier log at 1,000,000 events; add a byte bound if the measurement requires it; record the result in `docs/operations/resource-budget.md` | Backlog | Open |
| TB-06 | Unbounded jobs and results per model, no retention decision (finding 7): every distinct configuration creates a job and a full copy of its case and execution rows; `GET /models/{id}/analytics` is not paged | Low | Disk growth and large list responses in local mode; demo mode refuses the write | Cap live jobs, page or cap the list, and decide retention in an amendment to ADR-0030 | Backlog | Open |
| TB-09 | The bottleneck list shows the top 10 without saying so (finding 10); its footer gives the full ranked count | Minor | The list reads as complete; ranks 11 and lower are unreachable | Label it "Top 10 of N", or page it (the API allows up to 500) | Backlog | Open |
| TB-11 | The result configuration is untyped in the contract (finding 12): `config` is `{[key: string]: unknown}`, and the UI's completion sentence depends on its key names | Minor | A backend rename would make the UI state "No completion policy" falsely, unseen by type checking | A typed configuration model in the API response, or treat missing keys as unreadable | Backlog | Open |
| TB-12 | Test gaps (finding 13): the invariant test does not prove the negative-duration and model-count checks; no test for the publication conflict path (the cited `previous_event_id` is tested since Phase 04.1); the property test leaves waiting times and ambiguity reasons out of the reference comparison; no unit test for `AnalyticsProgress` or the time-mode graph labels | Minor | Defects in these paths would pass the gates | Add a corruption case per invariant with message assertions, the conflict-path test, and the missing assertions and unit tests | Backlog | Open |
| TB-13 | Duplicated job machinery and a boundary leak (finding 14): the leased pipeline exists three times (ingestion, discovery, analytics), and Phase 05 adds a fourth copy for variants (owner, G0 decision D8, 2026-12-21; one copy for its three computations); analytics receives discovery's ORM rows and engine types through return values; `get_stored_model` in discovery's service has no caller | Minor | A lease fix must be made three times, and four once Phase 05 is merged; module boundaries hold to the letter only | Extract a shared leased pipeline into `pulse.leasing`; route analytics through a transfer object, or delete the unused one | **Before Phase 06** (owner, 2026-12-21): its own hardening item, planned in the [Phase 05 plan](ai-engineering/phase-05/plan.md) | Open |
| TB-14 | README wording "ranked by where cases waited" (finding 15) conflicts with the glossary ("never reported as waiting"); the UI text is correct | Minor | A misleading description of the bottleneck ranking | Reword to "ranked by the elapsed time between events" | Backlog | Open |
| TB-15 | Threat model upkeep (finding 16): the scope line still says "through Phase 01", the diagram stops at B6, B10 has no deletion row, and the immutability triggers refuse UPDATE only (not DELETE or INSERT) with no checksum re-check on read | Info | The model under-describes the analytics boundary | Update the scope line, diagram and B10; decide whether triggers also refuse DELETE and INSERT | Backlog | Open |
| TB-16 | Nits (finding 17): durations from 999,500 to 999,999 µs print "1000 ms"; `share(1, 3000)` prints "0%"; hand-typed enumerations instead of contract types; no index on the analytics foreign keys used by cascades; `ON DELETE SET NULL` on `analytics_job.result_id` can leave a live cache key without a result after a manual delete; the quantile overflow bound is undocumented; the Phase 03 layout tests gained 10 s timeouts; the docstring of `_bounded` in the analytics service says offline callers may leave the timeout out, but `timeout_ms` is now a required keyword they pass as `None` (review finding R-9, Phase 04.1); the end-to-end XES import test does not delete the dataset it imports, so each run adds one `e2e-xes-*` dataset to the stack's database (found at the G3 inventory) | Nit | Small inaccuracies and maintenance costs | Fix opportunistically in the files a phase already touches | Backlog | Open, in part: the XES import test deletes its dataset (Phase 05 T5); the rest stays open |

### Found in Phase 04.1 (reviews T8 and T9), kept open at G3 (2026-12-21)

Source: the [Phase 04.1 acceptance report](ai-engineering/phase-04.1/acceptance-report.md).

| ID | Finding | Severity | Impact | Recommended disposition | Gate | Status |
| --- | --- | --- | --- | --- | --- | --- |
| TB-17 | Outputs other than the case status still follow the source order, as ADR-0038 states (review finding R-2, narrowed by the owner's G2 decision, option C). The case status no longer depends on it. What remains, from ADR-0018, ADR-0028 and ADR-0029: which complete an execution pairs with (so the executions table, the paired and ambiguous counts and the processing times); waiting times, also of an execution whose pairing is certain, when another activity completes at the instant it starts; the displayed first and last event; transitions, their elapsed times and the rankings built on them | Minor | The same events written in another order can give another executions table or other times. A case can be `undetermined` beside a paired execution in the executions table. Visible, never silent | Decide whether a later phase gives these outputs a canonical order (changing ADR-0029's pairing needs a new ADR, and results of other versions stay as computed) | Backlog | Open |
| TB-18 | The event list and the ingestion rejections list convert the cursor's sequence with `int()` and do not bound it against an `Integer` column; `decode_cursor` does not catch the `RecursionError` of a deeply nested JSON cursor. Either can end in a generic 500 (T8 findings M1, m3). The nested cursor is reproduced (Phase 05 T5: a unit test that failed on the base); the unbounded sequence is read from the code, not reproduced (the sandbox blocks the local API) | Low | A 500 instead of a 400 for a crafted request; nothing leaks. Predates Phase 04.1; TB-07 covered analytics and discovery only | Apply the range check to those lists, catch `RecursionError` in `decode_cursor`, reproduce first | Backlog | Open, in part: `decode_cursor` refuses a deeply nested cursor with 400 `invalid-cursor` (Phase 05 T5; unit test, reproduced on the base). Still open: the range check of `EventCursor` and of the ingestion cursor |
| TB-19 | The location of a validation error repeats the name of an unknown body member (T8 finding m4) | Low | A submitted member name returns to the same local requester; ADR-0009 and the threat model say errors never echo input. Stated in the threat model | Decide whether framework-generated locations are in ADR-0009's scope; if so, replace the location | Backlog | Open |
| TB-20 | Tables that scroll sideways on narrow screens, at high zoom or with long identifiers are not reachable by keyboard (axe `scrollable-region-focusable`) | Minor | Phase 04.1 removed the failure for the executions table at 1440 px with the o2c-small data (about 20 px spare); longer case IDs or resource names, or narrow screens, can bring it back, and the same wrapper is older than this phase | Make the scrolling wrapper focusable (an accessible name and `tabIndex`), once, in the shared table wrapper; add an e2e check at a narrow width | Backlog | Open, in part: the shared `ScrollTable` wrapper exists and the dataset page's two tables use it (Phase 05 T5; the 320 px e2e check is written and not yet run). Still open: the other tables that use the `tableWrap` class, which Phase 05's variant pages do not touch |
| TB-21 | The API never fills `previous_completion.activity` and `.resource` although the contract has the fields (T9 finding R-1) | Minor | The waiting cell cannot name the earlier execution's activity or resource (TB-08 is only partly met); the plan said the data was already in the contract | Fill the fields in the analytics read path (traceable through `previous_event_id`), with a test that reads the real response; no migration expected; or drop the fields from the contract. Decide when a phase takes up the analytics API. The contract describes `activity` as given "When it is not the row's own", so an empty value in `previous_completion` reads as the row's own activity while it means "not provided"; correct that text when the fields are filled. The contract is not changed in this phase (owner, G2) | Backlog | Open |

**Release blockers affected** ([register](exceptions-and-release-blockers.md)): RB-8 (request
rate limits) now also covers the analytics read endpoints, and RB-6 (demo write protection)
must be re-checked at release with the new `POST /models/{id}/analytics`.

## Closed in Phase 04.1 (accepted at G3, 2026-12-21)

Merged into `main` as `4b3b55c` (PR #13). The findings are those of review 04; the evidence is in
the [closure report](ai-engineering/phase-04.1/closure-report.md) and the
[acceptance report](ai-engineering/phase-04.1/acceptance-report.md).

| ID | Finding | Outcome | Commits |
| --- | --- | --- | --- |
| TB-02 | An end activity's tied start and complete made the case `undetermined` | Corrected, algorithm version 1.1.0 ([ADR-0038](../adr/0038-completeness-tie-at-last-instant-follows-lifecycle-pairing.md)). The status no longer depends on the order of same-instant events; the outputs that still do are TB-17 | `8c59849`, `3a2f992`; tests `178f276`, `852b0bb`, `082c141`, `a09f41b`; 1.0.0 compatibility `f1ee165` |
| TB-03 | The unknown-activity error repeated the submitted names (ADR-0009) | Corrected: a count only, `unknown_activity_count` | `6ff33ba`; tests `7150dc6`, `3421fb8` |
| TB-05 | Filtered drill-down queries had no statement timeout | Corrected: the cases, executions and rework lists run under `PULSE_PROVENANCE_TIMEOUT_MS` and answer 503 | `20cf8ea`, `f7e4526`; tests `b1bba96` |
| TB-07 | A crafted cursor could end in a 500 | Corrected for the analytics and discovery lists; the event and rejection lists are TB-18 | `910631d`; tests `339d848`, `0c71e00` |
| TB-08 | A waiting time did not show the earlier execution it was measured from | **Accepted as partial delivery:** the cell shows when it completed. Its activity and resource are TB-21 | `3c3d0fe`, `f7e4526`; tests `74b741c` |
| TB-10 | Failed loads were shown as facts on the model analytics page | Corrected: a message per failed list, and the request is blocked while a required list is unreadable | `3c3d0fe`; tests `9ad1adc` |
