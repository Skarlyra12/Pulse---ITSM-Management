# Phase 05: Process variant explorer, G1 architectural plan

- Status: **Approved** at G1 (owner, 2026-12-21), with refinements to G1-7 and G1-8: [decision](g1-decision.md).
- Date: 2026-12-21. Base: `main` at `1139327`; branch `phase-05/variant-explorer`, local only.
- Follows the [G0 brief](g0-brief.md) and the [owner's decisions](g0-decision.md) D1 to D11.

**The package**

| Part | Where |
| --- | --- |
| What a variant is; steps, order, ranking, denominators | [ADR-0039](../../../adr/0039-variant-semantics-completed-activities-in-source-order.md) |
| Stored results, identity, tables, provenance, retention | [ADR-0040](../../../adr/0040-variant-results-three-stored-computations.md) |
| Filters, periods and comparisons | [ADR-0041](../../../adr/0041-case-filters-and-stored-variant-comparisons.md) |
| Distance and clusters | [ADR-0042](../../../adr/0042-variant-clusters-around-representatives.md) |
| Columns, migrations, API, contract updates | [Data model and API](data-and-api.md) |
| Pages, navigation, design direction | [Interface](interface.md) |
| Hand-calculated reference data | [Fixtures](../../../../datasets/synthetic/variant-fixtures/), checked by [`g1_spec_check.py`](evidence/g1_spec_check.py) |
| Measurements | [Evidence](evidence/README.md) |
| Task specifications | [Tasks](tasks/README.md) |
| Architecture, budgets, execution, gates, risks, open decisions | This document |

**In one paragraph.** A new module, `variants`, groups the cases of a dataset by the sequence of their completed
activities, in the worker, and stores the result. Rankings with filters are queries over the stored cases.
Comparisons of two filters, and groups of similar variants, are computed by the worker and stored under their own
identities, so they open again with the same numbers. When the log did not record an order, the answer is
"undetermined". It adds nine tables in three additive migrations, new API paths and eight pages. It adds no
dependency, and changes no existing table or path, and no rule of an accepted ADR.

## 1. What changed since G0

| Change | Why |
| --- | --- |
| Four ADRs written, all Proposed | Owner, G1 |
| **Only one way to assign a case to a period: its start.** The brief also offered "ended" and "within" | Owner, D5. With one rule, every case belongs to exactly one of several adjoining periods |
| A variant is named by its **number** in a grouping. The brief had a separate UUID | Nothing in scope reads the UUID, and its index cost 4.8 MB per 98,000 variants (measured) |
| Two indexes of the brief's kind left out (case start, comparison class) | Measured: 6.5 ms and 2.3 ms without them |
| `variant-results` in paths became `variant-groupings` | It names what it is, now that three kinds of result exist |
| The variant an undetermined one *could be* is exactly defined, and so are the forms of cases with repeated steps at one instant | Both were gaps, found by checking the records against hand calculations ([evidence](evidence/README.md), section 3) |
| Filtered rankings have a tighter budget: 200 and 300 ms instead of 500 ms and 1 s | Measured at 11 to 31 ms in the database |
| "New" and "disappeared" need two adjoining or separate periods, in order, *and* the same step conditions on both sides | Otherwise a variant that was only filtered out would read as new (found in review) |
| Common variants that rest only on unrecorded order are marked and counted | The brief showed the order-dependent cases of a row and drew no conclusion (found in review; decision G1-8) |
| A variant's difference from its representative is shown on the page of similar variants, not on the variant's own page | It needs a clustering, which may not exist |
| ADR-0029's status note now names ADR-0038 (`89dfdca`) | The correction you asked for when Phase 05 began. Its rules did not change |
| The engines are tasks of their own, benchmarks belong to an engineer, and the reference check runs after each engine | The engines are pure, so they can be built side by side. The QA role may only edit tests. A defect is found before anything is built on it |

## 2. Architecture and ownership

```mermaid
flowchart TB
    subgraph web["apps/web"]
        P["variants, variant-comparisons,<br/>variant-clusterings, variant-jobs"]
    end
    subgraph variants["pulse.modules.variants (new)"]
        API[api, schemas] --> S[service]
        S --> F[filters: one SQL outcome]
        T[tasks] --> PL[pipeline] --> F
        PL --> EN["engine: grouping, order,<br/>filters, comparison, distance, clustering"]
        S & PL --> M[(nine tables)]
    end
    P -->|generated types| API
    S -->|enqueue| Q[(Redis)] --> T
    PL & S --> EL["event_logs.service<br/>(unchanged)"]
    PL & S --> L["pulse.leasing (unchanged)"]
```

| Part | Owns | May depend on |
| --- | --- | --- |
| `engine/` | Every rule of ADR-0039 to 0042 that is computation. Frames in, frames out | Polars and the standard library only |
| `filters.py` | The one SQL expression for a filter's outcome | `models`, `engine.filters` |
| `identity.py`, `jobs.py`, `pipeline.py`, `tasks.py` | Cache keys and IDs; the lease binding; one attempt of any kind; the Celery entry points | `engine`, `models`, `pulse.leasing`, `event_logs.service` |
| `service.py` | Requests and reads. The module's only public interface | The same, never `pipeline` |
| `api.py`, `schemas.py` | HTTP and the public contract | `service` |

**Import-linter contracts** (T4 and T6): the variants engine is pure, with the same forbidden list as the analytics
engine; `variants` reaches Event Log Management only through its service, and not Ingestion, Discovery or Analytics; none
of those four imports `variants`.

**Fixed interface of the engines,** so that they can be built side by side:

```python
# engine/grouping.py (T4). Columns are those of the tables in data-and-api.md.
def group(events: pl.DataFrame) -> Grouping: ...            # totals, activities, variants, cases

# engine/filters.py, engine/order.py, engine/comparison.py (T8)
class CaseFilter: ...                                       # normalised; .canonical()
def compatible(a: Form, b: Form) -> bool: ...
def compare(variants: pl.DataFrame, cases: pl.DataFrame, max_steps: int) -> Comparison: ...
#   variants: number, position, steps      cases: variant_number, instants, a, b (outcomes)

# engine/distance.py, engine/clustering.py (T9)
def difference(a: Sequence[int], b: Sequence[int]) -> list[Change]: ...
def cluster(
    variants: pl.DataFrame, max_variants: int, max_steps: int, progress: Callable[[], None]
) -> Clustering: ...
#   variants: number, position, cases, steps      progress: called between rows, to renew the lease
```

Each engine also has `violations(result, …) -> list[str]`, the invariants of ADR-0040 (T4 in `invariants.py`, T8 and T9 in their
own files), and `checksum(…)` over what that record lists. The pipeline passes in what an engine does not see, such as the
grouping's checksum, and stores nothing while `violations` returns a line. Only T4 edits `engine/__init__.py`; the other
engines are imported from their own files, so that no two tasks edit one file.

## 3. Data model and migrations

Specified in [Data model and API](data-and-api.md), sections 1 and 2, and justified table by table, index by index in
[ADR-0040](../../../adr/0040-variant-results-three-stored-computations.md). In short:

- Migration 1, grouping: `variant_job`, `variant_grouping`, `variant_activity`, `variant`, `variant_case`. Migration 2:
  `variant_comparison` and its items. Migration 3: `variant_clustering` and its members.
- **Additive only**, serial, one head, no backfill, reversible, and tested from the previous head with data in it.
- **Retention:** none. Results leave with their dataset. TB-06 decides cleanup for every module (D11).
- **Going back** to code from before this phase needs the downgrade in that document first: an older build does not start on
  a newer schema (ADR-0011).
- **Demo:** visitors read prepared results. Every new `POST` is refused by the existing write guard.

## 4. API, contracts and interface

- Twenty-one new operations under `/api/v1`, no change to an existing one: [Data model and API](data-and-api.md),
  section 3. Contract updates are serial, additive and generated: section 5.
- Pages, states, words and design rules: [Interface](interface.md). Approving G1 approves the design direction, so
  Unslop's checkpoint is met before T13 starts.

## 5. Traceability: every number has a way back

| Shown | Opens | Ends at |
| --- | --- | --- |
| Cases of a variant, with or without a filter | `cases?variant=` with the same filter | The events of each case, with file and row |
| Selected, borderline, without a step, order-dependent, with other events | `cases` with that parameter | The same |
| Each count of a comparison: a side, both, neither, borderline, without a step; on the whole or in one row | `variant-comparisons/{id}/cases?side=&variant=&order_dependent=` | The same |
| Variants of a class; a group and its members; variants left out | Their lists | A variant, then its cases |
| "Could be" | That variant | Its cases |

The sum of each list equals the number it came from. T17 checks this over every page (AC-5).

## 6. Requirements and acceptance

The requirements FR-1 to FR-11 and the criteria AC-1 to AC-9 of the [G0 brief](g0-brief.md) stand, with "period basis"
removed. Where each is proved:

| Criterion | Proved by | Task |
| --- | --- | --- |
| AC-1 `itsm-tiny` gives the hand-written variants (roadmap) | A literal test: INC-1 with INC-4, INC-2, INC-3; INC-1 order-dependent | T4 |
| AC-2 Fixtures agree with engine and reference | Fifteen fixtures, committed before the engine | T2, T3, T4, T8, T9 |
| AC-3 One checksum per log, also from CSV, JSON and XES | Integration test | T6 |
| AC-4 A stored comparison opens unchanged beside newer versions (roadmap) | Integration test with a second grouping *and* comparison version | T10 |
| AC-5 Every number equals its list | Reconciliation over the API and pages | T17 |
| AC-6, AC-7 "Undetermined" is exact, in both directions, and independent of the written order | Property test against the slow definition | Check after T8 |
| AC-8 Clusters keep their guarantee, and the scope adds up | Property test and invariant | Check after T9 |
| AC-9 Limits refuse or state their scope | Tests at and above each limit | T6, T10, T11 |
| AC-10 (new, D6) No text or field suggests that all pairs of a cluster are within the threshold | The fields and sentence of the interface specification, asserted in tests | T11, T15 |
| AC-11 (new, D2) Exclusions and both totals are shown when they are not zero | Component and end-to-end tests on a log with lifecycle gaps | T13 |

## 7. Test strategy

- **Fifteen hand-calculated fixtures first** (T2). They are already written, in [fixtures](../../../../datasets/synthetic/variant-fixtures/). They cover ranking and
  ties, step and lifecycle rules, rework, same-instant order, filters with their boundaries, comparisons in every class,
  the limit on checks, clusters, ties between representatives, differences, and a log without anything to group.
- **An independent reference** (T3), standard library only. It tries every order. It may start from the check script of this
  package, so it is independent of the *engines*, not of this plan. **The engineers of T4, T8 and T9 read neither the reference
  nor the scripts in the evidence folder.** This rests on instruction and on their handoffs; nothing enforces it.
- **Checks against the reference** after each engine, on random logs and the committed datasets.
- **Property tests** as in the G0 brief, section 7. `g1_spec_check.py` already shows that the records themselves satisfy
  them.
- **Reconciliation with discovery, in tests only:** where every event is a step, adjacent pairs inside the variants add up
  to the transitions of the activity graph.
- **Deliberate breaks** (T17): the ranking tie, "undetermined" in both directions, the period boundary, a tied last step,
  the nearest representative, and the cluster limit. Each has to be caught.
- **Existing data:** `itsm-tiny` and the three small logs in every run. The large tier (10,000,000 events) cannot be
  imported, so a refusal test covers it.
- **End to end:** T13, T14 and T15 each run the whole suite before their merge, not only the last one.

## 8. Performance: method and budgets

**Method** (a new script, `benchmark_variants.py`, written by T7 and extended by T12), the same as Phase 04's: the production pipeline on a throwaway,
migrated database; one cold attempt per fresh subprocess, so that peak memory belongs to that attempt; three runs, median
and range; every rerun has to give the same checksum; stages timed by the pipeline; first and middle pages of each list
through the HTTP API, five times each; table and index sizes from the catalog. Same machine as the earlier reports, with
nothing else running. The raw JSON is committed with the report.

**Who runs it.** The scripts need uv's Python and PostgreSQL, which no agent's sandbox reaches. So an engineer writes the
script, **you run the prepared commands in your own terminal** (decision G1-9), and the engineer writes the report from the raw
output.

| Log | Why |
| --- | --- |
| ITSM at 10,000, 100,000 and 1,000,000 events; order-to-cash at 1,000,000 | The usual shapes, and growth. Comparable with Phases 02 and 04 |
| High cardinality, 1,003,536 events, 98,040 cases nearly all distinct | The largest variant tables. The benchmark raises the event limit, as Phase 04 did |
| Dates only, 1,000,000 events, second half with another same-instant order | The worst realistic comparison |
| Same steps in every possible order | Uses up the limit on compared steps |
| 1,000 variants of 200 steps, nothing alike | Clustering at both budgets |
| Long names: 1,000,000 events, case IDs and activity names of 64 characters | Memory when text dominates (the concern of TB-04). Longer names would exceed the upload limit of 200 MiB |

**Budgets**

| Measure | ITSM, 1,000,000 | High cardinality | Other logs |
| --- | --- | --- | --- |
| Grouping, end to end | ≤ 6 s | ≤ 14 s | Order-to-cash: ≤ 6 s. Dates only: ≤ 10 s |
| Comparison of two halves, end to end | ≤ 3 s | ≤ 8 s | Dates only, and the limit used up: ≤ 20 s |
| Clustering, end to end | ≤ 5 s | ≤ 5 s | Both budgets used: ≤ 60 s (planned with 42 s for the distances; T9 brought them to 4 s) |
| **Peak memory of an attempt** of any kind | ≤ 1.0 GiB | ≤ 1.0 GiB | Long names: ≤ 1.4 GiB. Every other log: ≤ 1.0 GiB |
| Unfiltered ranking, stored comparison, clusters, any case list: a page | ≤ 100 ms | ≤ 100 ms | |
| Filtered ranking: a page | ≤ 200 ms | ≤ 300 ms | |
| Difference of two variants of 200 steps | | | ≤ 50 ms |
| Stored grouping, with indexes | ≤ 60 MB | ≤ 60 MB | |
| Stored comparison; stored clustering | ≤ 20 MB; ≤ 1 MB | ≤ 20 MB; ≤ 1 MB | |

- **What is held against a budget:** for a time, the *median* of the runs, and for a page, the slower of the first and the middle
  page. For memory and storage, the *highest* of the three runs. If the slowest run of a series takes more than 1.5 times its
  median, the series is repeated once. Both are reported, and the second one counts.
- **Everything not in this table is information,** with no budget: the logs of 10,000 and 100,000 events, and time and storage with
  long names.
- **Memory** follows the worker: 3 GiB for two jobs at once and the main process ([resource
  budget](../../../operations/resource-budget.md)). 1.0 GiB keeps the present sizing rule. 1.4 GiB is the most that two jobs
  could use together without the container being killed.
- **Sequence length:** no limit on what can be grouped, because the events bound it. 200 steps for clustering and for a
  difference; lists show 30.

**What happens with a result (D10)**

| Result | Action |
| --- | --- |
| Every budget met | Recorded. Work continues without approval |
| A time over its budget by at most 10% | Recorded in the report and at G2. Work continues |
| **Material:** a time more than 10% over; *any* memory or storage budget exceeded; a checksum that differs between runs; or a fix that would lower a limit, or change a budget, an ADR or a table | **Stop.** The owner decides (GX) |

A benchmark is never made to pass by changing its log, runs or budget. The limits of D7 count as confirmed only with T7
(one million events) and T12 (compared steps, 1,000 variants). Nothing later relies on them before that.

## 9. Execution plan

```mermaid
flowchart LR
    G1{{G1}} --> T2[T2 fixtures] --> T3[T3 reference]
    T2 --> T4[T4 grouping engine]
    G1 --> T5[T5 shared fixes]
    T4 --> T6[T6 grouping: store and serve]
    T5 --> T6 --> T7[T7 benchmark 1]
    T4 --> T8[T8 comparison engine]
    T4 --> T9[T9 cluster engine]
    T3 -.-> C[checks after T4, T8, T9]
    T7 & T8 --> T10[T10 filters and comparisons: store and serve]
    T10 & T9 --> T11[T11 clusters: store and serve] --> T12[T12 benchmark 2]
    T10 --> T13[T13 ranking and cases pages] --> T14[T14 comparison pages]
    T14 & T11 --> T15[T15 similar variants page]
    T12 --> T16[T16 documents]
    T15 & T12 --> T17[T17 QA]
    T16 & T17 --> T18[T18 security audit] & T19[T19 independent review] --> T20[T20 fixes and closing] --> G2{{G2}}
```

| Task | Role | Model, effort | Needs | Tier (routed) |
| --- | --- | --- | --- | --- |
| [T2](tasks/t02-fixtures.md) Fixtures into the test data | engineer, not T4's, T8's or T9's | Sonnet, medium | G1 | medium |
| [T3](tasks/t03-reference.md) Independent reference | qa-engineer | Sonnet, medium | T2 | medium |
| [Checks](tasks/checks-against-the-reference.md) after T4, T8 and T9 | qa-engineer | Sonnet, medium | T3 and the engine | medium |
| [T4](tasks/t04-grouping-engine.md) Grouping engine | engineer | **Opus, high** | T2 | critical |
| [T5](tasks/t05-shared-fixes.md) Shared fixes (TB-18 and TB-20, in part) | engineer | Sonnet, medium | G1 | high |
| [T6](tasks/t06-grouping-service.md) Store and serve groupings | engineer | Sonnet, high | T4, T5 | critical |
| [T7](tasks/t07-benchmark-grouping.md) Benchmark the grouping | engineer, not T4's or T6's | Sonnet, medium | T6 | medium |
| [T8](tasks/t08-comparison-engine.md) Comparison engine | engineer | **Opus, high** | T4 | high |
| [T9](tasks/t09-cluster-engine.md) Cluster engine | engineer | **Opus, high** | T4 | high |
| [T10](tasks/t10-comparison-service.md) Filter, store and serve comparisons | engineer | Sonnet, high | T7, T8 | critical |
| [T11](tasks/t11-cluster-service.md) Store and serve clusters | engineer | Sonnet, medium | T9, T10 | critical |
| [T12](tasks/t12-benchmark-comparison-clusters.md) Benchmark comparisons and clusters | engineer, as T7 | Sonnet, medium | T11 | medium |
| [T13](tasks/t13-ranking-pages.md) Pages: ranking, filter, variant, cases | engineer, Unslop | Sonnet, medium | T5, T10 | medium |
| [T14](tasks/t14-comparison-pages.md) Pages: comparison | engineer, Unslop | Sonnet, medium | T13 | medium |
| [T15](tasks/t15-similar-variants-page.md) Page: similar variants | engineer, Unslop | Sonnet, medium | T11, T14 | medium |
| [T16](tasks/t16-documents.md) Threat model, module map, glossary | architect | Sonnet, medium | T12 | critical |
| [T17](tasks/t17-qa.md) QA of the whole phase | qa-engineer | Sonnet, medium | T12, T15 | critical |
| [T18](tasks/t18-security-audit.md) Security audit | security-auditor | Sonnet, medium | T16, T17 | critical |
| [T19](tasks/t19-independent-review.md) Independent review of the whole branch | independent-reviewer | **Opus, high** | T16, T17 | critical |
| [T20](tasks/t20-closing.md) Fix round, acceptance report, map refresh | architect, coordinator | Sonnet, medium | T18, T19 | medium |

**Order and isolation**

- Orca Run of its own. One worktree and branch per task (`phase-05/tNN-…`), from the head of `phase-05/variant-explorer`. The
  coordinator merges with merge commits, locally.
- **Gates take turns.** Agents can run `make check` and `make test` only, each as its own command, and only one at a time on this machine
  (AER-23, and the shared test queue). Work happens side by side; gate runs do not. The coordinator hands out the turn.
- **Side by side:** T3, T4 and T5; then T6, T8 and T9; T16 beside the pages. All other tasks run one after another, because they share
  the module's files, the migrations or the contracts.
- **Only one task at a time** has a migration or the contracts.
- A small worker question goes to the coordinator, a change of an approved decision to the owner.
- **Can be postponed without loss:** T9, T11 and T15 (clusters), if the owner wants a smaller phase.

## 10. Routing and quality gates

Routes come from `scripts/agent_routing.py` and are recorded in every task. Retrieval (RAG) stays off: each task names its
ADRs and documents. Codex is deferred, so the Claude reviewer does every review.

| Gate | Who decides | What has to be true |
| --- | --- | --- |
| **G1** | **Owner** | This package, reviewed independently, is approved |
| Task handoff | Coordinator | Acceptance evidence item by item, only *May edit* files changed, and `make check` passes on the delivered commit |
| Task review | independent-reviewer (guarded subagent) | Every task that changes product code, from the spec and the diff only. One fix round, more only for a blocker |
| Engine accepted | qa-engineer | The check against the reference passes |
| Benchmark | Budgets of section 8 | Met: continue. Material: **owner (GX)** |
| Interface merge | coordinator | `make e2e` on the merged branch, axe included |
| Phase QA, audit, review | T17, T18, T19 | Every finding triaged; every blocker and major fixed and checked again |
| **G2** | **Owner** | On one commit: `make check`, `make e2e`, contracts and migrations current, secret scan of the history clean, codebase map current, acceptance report complete |
| G3, G4 | **Owner** | Architectural review and merge |

**Stop for the owner (GX)** also on: a new dependency; a change to an existing table, path or accepted ADR; a fourth migration; a
new secret-scan exemption; a permission or sandbox change; work outside this plan.

## 11. Security and privacy

- New public surface: eighteen reads whose parameters are typed and bounded, and three `POST`s that only enqueue bounded
  work. One of them has a body, with a limit on the number and length of names. No file, no outgoing request, no new secret.
- Names from a log reach SQL as parameters only, and the page as text only.
- Case IDs can name people. Lists show them, as the event pages already do; errors and logs never contain them.
- T16 adds a section for this boundary to the threat model, and T18 audits it. RB-8 (rate limits before a public demo) stays a
  release blocker and gets the new paths added to its scope.

## 12. The extra copy of the job code (TB-13), planned before Phase 06

D8 accepts a fourth copy of the leased pipeline for this phase. Its removal is a hardening item of its own, **after Phase 05 is
merged and before the Phase 06 brief is approved**:

1. **Scope.** One runner in `pulse.leasing` with the steps that the copies repeat: claim, attempt limit, heartbeat, stage timing, stable
   failure codes, transient errors, fenced publication. The modules keep what differs: reading, computing, publishing. The unused `get_stored_model`
   and the boundary leak of analytics are part of the same backlog row.
2. **Order.** Variants first, because it is the newest and serves three kinds; then analytics, discovery and ingestion, one merge each.
3. **Proof.** The reliability tests of all four modules pass unchanged; every pinned checksum is unchanged; no migration and no contract change.
4. **Gate.** Its own short brief, with an amendment of ADR-0021 if the protocol's text has to change.

To keep it cheap, T6 writes the pipeline with the shape of the analytics one and puts the three kinds behind one small
interface.

## 13. Risks

| Risk | Effect | Response |
| --- | --- | --- |
| Arbitrary export order at one instant | Too many variants in the ranking | Order-dependent cases shown everywhere; "undetermined" in comparisons; another rule can be added under its own configuration |
| Dates without times | Nearly every difference is undetermined | Correct, and explained on the page |
| Unfinished cases at the end of a log | They look like new, shorter variants | A note on every comparison of periods, and the last-step filter |
| Memory at one million events is an estimate until T7 | A killed worker | Measured before anything relies on it; long names measured too |
| A migration of a user's database | Lost or locked data; older code stops working on it | Additive only, tested from the previous head with data; a downgrade that removes only the new tables |
| Disk growth: nothing removes old results | Up to 60 MB per grouping in the benchmark logs, and more than twice that when a million events are a third of a million different cases | Stored comparisons are listed and reused. TB-06 |
| A mistake shared by engine and reference | Wrong numbers that agree | Hand-calculated fixtures come first; the reference is written by another agent; a third one reviews |
| Clusters read as facts | "These are the same process" | The guarantee, scope and every difference are always shown |
| Four copies of the job code | A lease fix is made four times | Section 12 |
| No CI since the billing lock (EX-1) | Local evidence only | As in Phase 04.1: gates on the exact commit, results recorded |
| New read paths without rate limits | Load in a public demo | Statement timeout and page limits; RB-8 blocks a release |

## 14. Alternatives

Each ADR lists what was considered for its subject. For the plan itself:

- **A smaller phase without clusters.** Possible at any time before T9 (section 9). Not recommended: the roadmap names them, and they
  are independent.
- **One migration for everything.** Simpler history. Rejected: unused tables would ship if clusters are postponed.
- **Comparisons on request** (six tables). Still possible; see ADR-0040. Rejected because an old comparison could not be shown again after
  a change of the code.
- **Extracting the job code first.** See section 12 and D8.

## 15. Decisions for the owner at G1

**Decided on 2026-12-21:** all ten approved ([decision](g1-decision.md)). The table below is the question as it was put.

Everything decided at G0 is applied and not asked again.

| # | Decision | Recommendation |
| --- | --- | --- |
| **G1-1** | The four ADRs as the basis for implementation. They stay *Proposed* until you accept them at the end of the phase, as before | Approve |
| **G1-2** | Nine tables, three migrations, the new API paths, six settings and their lines in `compose.yaml`, and a new threat-model section, as specified. This is the GX approval for exactly those | Approve |
| **G1-3** | A period assigns cases by their start only; "ended" and "within" are dropped | Approve: it follows D5 |
| **G1-4** | The budgets of section 8, and "material" as more than 10% over a time, or any overrun of memory or storage | Approve |
| **G1-5** | The design direction in the interface specification, so that the interface tasks do not stop for it | Approve |
| **G1-6** | Models: Opus with high effort for the three engines and the final review; Sonnet otherwise | Approve: the pattern of Phase 04.1, on your existing subscription |
| **G1-7** | The shared stack: may the coordinator run `make up` for the end-to-end runs of T13, T14, T15, T17 and T20, `make services` if PostgreSQL or Redis is down, and stop the application containers afterwards? Your settings still ask you each time. The tests import small logs and delete them again, except one that leaves an `e2e-xes-…` dataset behind on every run (part of TB-16). T5 edits that file and corrects it. **`make up` also applies the three migrations to your local `pulse` database.** Your data stays, but a build from before this phase then needs the downgrade first (section 3) | Approve for this phase. No volume is removed |
| **G1-8** | Some variants are on both sides only if an unrecorded order was written down correctly. D1, as recorded, asks to classify uncertain comparisons as undetermined. Should these variants stay **common, marked "unsure" and counted**, or become **undetermined**? Counts and shares are the same either way. Measured, unsure among the common ones: with seconds, none; by the hour, 17 of 17 (ITSM) and 6 of 66 (onboarding); with dates only, all of them | Common and marked. With dates only, the stricter reading would give nearly every variant the same class ([ADR-0041](../../../adr/0041-case-filters-and-stored-variant-comparisons.md)) |
| **G1-9** | The two benchmarks (T7, T12): you run prepared commands in your terminal: each time a short trial on one small log, then the full run, and a repeat if a series was disturbed. The full run generates and imports several logs of a million events, so it occupies the machine for a while and needs it idle; it prints its progress. The alternative is to let the sandbox read uv's Python and reach the local database, which changes your settings | Run them yourself. No setting changes |
| **G1-10** | The incremental Cartographer update at the end of the phase (T20), which needs your approval by our rules. `CLAUDE.md` is not touched | Approve |

**After approval,** T2 and T5 start. The next owner gate is G2, unless something material happens before.
