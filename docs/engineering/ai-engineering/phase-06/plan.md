# Phase 06: Conformance checking, G1 architectural plan

- Status: **Approved at G1** (owner, 2026-12-24): all thirteen decisions as recommended, with clarifications
  ([record](g1-decision.md)). The text below is the package as it was proposed, with the three additions to AC-11
  that the clarifications brought.
- Date: 2026-12-24. Base: `main` at `43b7359`; branch `phase-06/conformance-checking`, local only.
- Follows the [G0 brief](g0-brief.md) and the [owner's G0 decision](g0-decision.md): D1 to D14 approved with
  refinements, D6 changed.

**The package**

| Part | Where |
| --- | --- |
| What a reference model is; the document, what is refused, identity, states | [ADR-0044](../../../adr/0044-reference-models-are-declared-block-models.md) |
| Verdicts over admissible orders, marks, alignments, fitness | [ADR-0045](../../../adr/0045-conformance-verdicts-over-admissible-orders.md) |
| Stored results, budgets, identity, tables, invariants | [ADR-0046](../../../adr/0046-conformance-results-per-form-with-budgets.md) |
| Every limit, budget and target, with its origin | [Budgets](budgets.md) |
| Columns, migrations, API, settings, contract updates | [Data model and API](data-and-api.md) |
| Pages, states and the exact words | [Interface](interface.md) |
| Measurements | [G0](evidence/g0-measurements.txt), [G1](evidence/g1-measurements.txt), the [corrections](evidence/g1-corrections.txt) after its review and the [import's bound](evidence/g1-import-bound.txt) after the last one: four saved outputs, each with its script |
| Task specifications | [Tasks](tasks/README.md) |
| Scope, acceptance, tests, execution, gates, risks, decisions | This document |

**In one paragraph.** A new module, `conformance`, lets a person import a reference model and check a dataset
against it in the worker. Every case with a completed activity gets one of three verdicts over every admissible
order of its same-instant steps: conforming, deviating or undetermined, the last with its reason. A deviating case
is marked when it may only be incomplete, and is explained by an alignment of least cost. Results are stored per
form and open again with the same numbers. The phase adds seven tables in two additive migrations, sixteen API
operations and eight pages. It adds no dependency, and changes no existing table or path and no rule of an accepted
ADR. Before the engine exists, other agents write hand-calculated fixtures, three noisy logs and a hand verdict on
their cases. The work is 19 tasks with 18 specifications. **Section 15 lists the thirteen decisions for the
owner.**

## 1. What changed since G0

| Change | Why |
| --- | --- |
| Three ADRs written, all Proposed | Owner, G1 |
| Conforming needs **every** admissible order to fit. "Order-sensitive" is gone; such a case is undetermined | Owner, D6 |
| `not_checked` is gone: a limit gives `undetermined` with the reason `limit` and its scope | Owner, D12 |
| **The written order decides no verdict, cost or alignment.** The brief took the deviations and the cost from the written order (D5). Only the source positions of the events that a deviation names still belong to the file | With verdicts over all orders, the written order would only remain as a caveat. Measured: 28 and 66 changed ITSM cases need more deviations as written, by the hour and with dates only. **Changes the approved D5: decision G1-4** |
| The stored unit is the **form**, not the written sequence | It follows from the row above. Still seven tables. **Changes the tables approved with D12: decision G1-2** |
| "Stops early" became the mark `may_be_incomplete`, defined on the form | Owner, D7. Decision G1-3 |
| A model has **states**, defined on its runs, and the import has a limit on the states and transitions that one fixed construction builds | It bounds every later step, and closes the re-review's point about an activity that begins several parallel branches. It bounds the import's own work only for an engine that reads, at each built state, the activities that the state can begin with; ADR-0044 requires that, and the measurement shows why (12.34 s against 0.13 s for one accepted document). **New against the approved D8: decision G1-7** |
| Budgets are properties of the input: reachable pairs for the check, points times states for an alignment | A second implementation reaches the same outcome at a limit. The brief counted search states |
| The proposed threat-model entry sits in ADR-0044 until the code exists | No control is built yet |
| Precision has no ADR and no task | It is proposed for deferral. Decision G1-6, and section 13 |

## 2. Scope

**In scope**, as decided at G0: declared reference models and their import; the three verdicts with reasons; the
mark of a deviating case; alignments, deviations per case and both fitness figures; stored results with their
drill-downs; the pages; three noisy synthetic logs with independent ground truth.

**Not in this phase:** models discovered from a log, in any form (D2); token-based replay (D3); precision, if G1-6
is approved; Petri nets, PNML and BPMN; rules on data, time or resources; probabilities and durations in a model; a
drawing of a model; deviations on the process map; comparing two results; editing a model in the browser; costs
other than 1; removing old results (TB-06); rate limits (RB-8); a bound on a page in bytes (TB-22); seeding the
demo (Phase 10).

## 3. Architecture and ownership

```mermaid
flowchart TB
    subgraph web["apps/web"]
        P["reference-models, conformance,<br/>conformance-jobs"]
    end
    subgraph conformance["pulse.modules.conformance (new)"]
        API[api, schemas] --> S[service]
        T[tasks] --> PL[pipeline]
        PL & S --> EN["engine: model, forms,<br/>verdicts, alignment, result, invariants"]
        S & PL --> M[(seven tables)]
    end
    P -->|generated types| API
    S -->|enqueue| Q[(Redis)] --> T
    PL & S --> EL["event_logs.service<br/>(unchanged)"]
    PL & S --> L["pulse.leasing (unchanged)"]
```

| Part | Owns | May depend on |
| --- | --- | --- |
| The engine package | Every rule of ADR-0044 to 0046 that is computation: the document, its states, forms, verdicts, alignments, fitness, invariants, checksum | Polars and the standard library only |
| Identity, jobs, pipeline, tasks | Cache keys and IDs; the lease binding on `LeasedPipeline`; one attempt; the Celery entry points | The engine, the models, `pulse.leasing`, `event_logs.service` |
| The service | Imports, requests and reads. The module's only public interface | The same, never the pipeline |
| API and schemas | HTTP and the public contract | The service |

**Import-linter contracts** (T6 and T9): the conformance engine is pure, with the forbidden list of the variants
engine; the module reaches Event Log Management only through its service, and not Ingestion, Discovery, Analytics
or Variants; none of those imports it.

**Fixed interface of the engine,** so that T7, T9 and the reference can be written side by side:

```python
# engine/model.py (T6)
def read_document(body: bytes, limits: ModelLimits) -> Model: ...   # raises ModelRefused(rule, limit, exceeded,
                                                                    #                    count, position)
class Model:      # name, canonical (bytes), checksum, blocks, activities, states, shortest_run
    def machine(self) -> Machine: ...
class Machine:    # start; next(state, activity) -> state | None; may_end(state) -> bool; activities

# engine/forms.py, verdicts.py, alignment.py, result.py, invariants.py (T7)
def forms(events: pl.DataFrame) -> Forms: ...                       # activities, forms, cases, other events
def check(machine: Machine, form: Form, allowed: int) -> Check: ... # verdict, reason, mark, pairs; at most allowed + 1 pairs
def align(machine: Machine, form: Form) -> Alignment: ...           # cost, canonical moves
def conformance(events: pl.DataFrame, model: Model, budgets: Budgets,
                progress: Callable[[], None]) -> Result: ...        # called between forms, and inside one check or
                                                                    # search at least every 100,000 pairs or nodes
def violations(result: Result, model: Model) -> list[str]: ...
```

`Result` holds the frames of the five result tables with the columns of the data model, and `checksum()` over what
ADR-0046 lists. The pipeline stores nothing while `violations` returns a line.

## 4. Data, API and interface

- Seven tables in two additive migrations, the identities, sixteen operations and eleven settings:
  [data model and API](data-and-api.md). Migration 1 is the model table (T9); migration 2 the job and the five
  result tables (T10a). Four operations come with T9, five with T10a and seven with T10b.
- **Every number that a page shows is stored or is the length of a list**, and the data model names the member and
  the list for each one, page by page. Nothing of a result is counted per request.
- Pages, states and words: [interface](interface.md). It keeps the direction approved in Phase 05.
- **Going back** to code from before this phase needs the downgrade of that document first (ADR-0011).
- **Demo:** visitors read prepared models and results. The three writes are refused by the existing write guard.

## 5. Ground truth

The roadmap's criterion is read as the owner decided, and as the roadmap now says: **the truth is a verdict per
case**, written by hand before the engine, for every case that the generator changed and for every unchanged case
in which two activities share an instant. A label says what the generator did to a case and is not a verdict. Three
things are added before the engine, by other agents than its author.

| Part | What | Task |
| --- | --- | --- |
| The three reference models | One document per scenario, written by hand from the scenario's code, in a new folder for reference models under `datasets/synthetic/` | T3 |
| Change operators in the generator | Skip, swap, repeat and insert, on whole executions (a start event goes with its step), from a random stream of their own. The clean datasets stay byte-identical | T3 |
| Three noisy datasets | 100 cases each, beside the clean ones, complete cases only. Each case is changed with probability 0.2, and a few **planted** changes make sure that every class below occurs | T3 |
| Labels | Per changed case: operator, position, activities, and whether a new timestamp was needed. Generated; a label is not a verdict | T3 |
| **Hand verdicts** | For every case with a label, and every case in which two different activities share an instant: the verdict, the reason or the mark, and the reasoning in words, from the model's text | T4 |

Every case without a label and without such an instant is conforming by rule; T8 confirms that with the reference.

**The files, fixed here.** None exists today; all go under `datasets/synthetic/`.

| File | Where | Holds |
| --- | --- | --- |
| The model documents: itsm.json, o2c.json and onboarding.json | A new folder reference-models | One document in the format of ADR-0044 each. Beside each, a note of the same name ending in .md that quotes the lines of the scenario's code behind each block |
| The noisy datasets | Three new folders: itsm-noisy, o2c-noisy and onboarding-noisy | events.csv, events.json, events.xes and manifest.json, as in the clean folders, and the two files below |
| The labels: change-labels.json | Each noisy folder, generated by T3 | One JSON object. `generator` (the version string), `seed`, `rate`, and `changes`: a list in case order, one entry per change, with `case_id`, `operator` (`skip`, `swap`, `repeat` or `insert`), `position` (the number of the execution in the unchanged case, from 1), `activities` (the names involved), `new_time` (true when an added step got a time of its own, false when it took the time of the step before it, null for a skip or a swap) and `planted` (true or false). A case changed twice has two entries |
| The hand verdicts: conformance-truth.json, named after the temporal-truth.json of the clean folders | Each noisy folder, written by T4 | One JSON object. `model` (the file name of the scenario's model) and `cases`: a list in case order, one entry per case that gets a verdict, with `case_id`, `verdict` (`conforming`, `deviating` or `undetermined`), `reason` (`order` for an undetermined case, otherwise null), `may_be_incomplete` (true or false for a deviating case, otherwise null) and `why` (the reasoning in words). No deviation, no cost |

The manifest of a noisy dataset names the model and both files. It carries no checksum of the verdict file, which
is written by hand later. If the owner chooses the alternative of G1-3, `may_be_incomplete`
leaves this format and `reason` gets a third value, in the correction round that the decision names.

**The classes that must occur,** in every scenario where they can:

| Class | Example |
| --- | --- |
| Changed, deviating, cannot be completed | A skipped middle step |
| Changed, deviating, may be incomplete | A skipped last step |
| Changed, still conforming | A skipped optional step; two parallel steps swapped (onboarding) |
| Changed, undetermined for order | Register and Categorise swapped inside their shared second (ITSM) |
| Unchanged, undetermined for order | An incident created by monitoring (ITSM, about 30 in 100) |
| Changed twice | Two changes in one case, one verdict on the result |
| Deviating with same-instant steps | A skipped step in an incident created by monitoring (ITSM) |

A hand verdict never gives `limit` as a reason: a person does not run out of budget. So no case of the three noisy
logs may be undetermined for that reason, and no deviating form unlisted.

## 6. Traceability: every number has a way back

| Shown | Opens | Ends at |
| --- | --- | --- |
| Cases per verdict, reason, scope, mark; cases without a step | `cases` with that parameter | The events of each case, with file and record |
| Forms per verdict, reason, scope, mark: the numbers on the links above the forms table, stored with the result | `forms` with that parameter | A form, then its cases |
| Cases and forms that a budget left out, by scope | `cases` and `forms` with `reason`, `limit_scope` or `not_listed` | The same |
| Cases with events that are not steps | `cases` with `with_other_events` | The events of each case |
| Activities that only the log, or only the model, has | `activities` with `in_model` or `in_log` | Those activities, each with its number of steps |
| Deviations of a form | Its alignment and its cases | Each case's deviations |
| One case | `cases` with `case_id`, and its deviations | Its events |
| An extra step of a case | Its record number | That event, in the case's events |
| A missing step of a case | The records before and after it | Those events. A missing step has no event of its own (ADR-0045) |
| Extra and missing counts of an activity | `cases` with `activity` and `kind` | The cases, then their deviations |
| Both fitness figures | The verdict counts and the cost sums behind them | The lists above |

The length of each list equals the number it came from. The [data model](data-and-api.md), section 4, has the full
table, page by page: every number of the [interface](interface.md) with its member and its list. T10a proves each
stored total against the stored rows, T10b each list against its total through the API, and T14 the same over
every page (AC-5).

## 7. Acceptance criteria

| # | Criterion | Proved by | Task |
| --- | --- | --- | --- |
| **AC-1** | **The roadmap's exit criterion.** In each of the three noisy logs, through the API: the deviating cases are exactly those the hand verdicts call deviating, with the same mark; the undetermined cases are exactly those called undetermined, all for the reason `order`; every other case with a step is conforming; every case with a label or a shared instant has a verdict; no case is undetermined for `limit`; no deviating form is unlisted | Three literal tests, set against set | T8 (engine), T10b (API; T10a compares the counts first) |
| AC-2 | The clean logs under their scenario's model: ITSM 70 conforming and 30 undetermined for order; order-to-cash and onboarding 100 conforming; no deviating case | Test on the committed datasets | T8, T10a |
| AC-3 | Every hand-calculated fixture agrees with the engine (verdict, reason, mark, pairs, cost, canonical alignment, fitness numbers, refusals, states) and with the reference | Expected values committed before the engine | T2, T5, T6, T7, T8 |
| AC-4 | **One checksum** for two computations, and for one log as CSV, JSON and XES. **For the same log written with another order of its same-instant events:** every total and the tables of activities, forms and cases are equal row for row, and the deviation rows are equal in case, place, kind and activity. Their event positions may differ, and with them the checksum, because a position belongs to the source file (ADR-0046) | Integration tests. T14 repeats the second half on the noisy ITSM log cut to the hour, where deviating cases have same-instant steps | T10a (first half), T10b (second half), T14 |
| AC-5 | Every displayed number of cases, forms or activities equals the rows of its list, for every row of the data model's table "Every number of the interface, and where it comes from", and every deviation names a record of its case with that activity | Each stored total against the stored rows; each list against its total; reconciliation over the API and the pages | T10a, T10b, T14 |
| AC-6 | Each of the four budgets behaves as ADR-0046's tables say, at and above its value, with the scope stored; when same-instant events are rewritten, no verdict, reason, scope, mark, cost or alignment changes, also at a limit; another budget is another result | Unit tests with hand-counted pairs and sizes; integration test | T7, T10a |
| AC-7 | Each refusal rule of a model, at and above its limit, answers with the rule, the limit or count and a position, and never with a submitted value, also when the document repeats a member name that the format does not have; the last rule says which of its two limits was passed; the engine makes one reading per transition while it builds a model; the same content twice is one model; the canonical form and checksum are pinned | Unit and integration tests | T6, T9 |
| AC-8 | The check is the fifth leased job: the parity test pins its log events, failure texts and stage names; the lease is renewed during a computation longer than the lease; a lost lease and a stale attempt store nothing; identical requests share one job | Integration tests | T10a |
| AC-9 | A stored result is immutable, opens unchanged beside a newer version, and leaves with its dataset; a model cannot be deleted while a result or a live job names it; a job whose model is gone fails with `model_not_found` | Integration tests | T9, T10a |
| AC-10 | On random models and forms, the verdict and the mark equal a check of every admissible order one by one, and the cost equals the least over those orders; each invariant catches the corruption it guards | Property tests against the reference | T8 |
| AC-11 | The pages use the words of the interface specification; the three verdicts are shown together with every denominator; an undetermined case is never shown or counted as conforming; every list of deviations says that another explanation can be equally short, and for a form with same-instant steps that the explanation does not say in which order they happened; the result and the case say what a verdict is about; the rate over the decided cases and the possible range are two statements; an empty population shows no figure; the sentence of a mark speaks of orders and never says that a case's steps fit the model | Component and end-to-end tests | T12a, T12b |
| AC-12 | Demo mode refuses the three writes and serves stored models and results | The test that enumerates every state-changing operation; integration tests | T9, T10a (the writes), T10b (the seven reads) |
| AC-13 | Both migrations are additive and reversible, rehearsed, and leave existing rows unchanged | Migration tests from the previous head with data; `make migration-rehearsal` | T9, T10a |
| AC-14 | The clean datasets are byte-identical after the generator change; the noisy ones regenerate byte for byte; every label is complete | `test_synthetic.py` | T3 |
| AC-15 | Every page and state passes axe at 1440, 390 and 320 CSS pixels, works by keyboard alone and does not scroll sideways at 320 | End-to-end suite, in two parts | T12a, T12b, T14 |
| AC-16 | The targets of the [budgets](budgets.md), section 5, are measured and reported as they are | Benchmark report | T11 |

## 8. Test strategy, independence and disagreement

- **Hand-calculated fixtures first** (T2): small models and logs with every expected value worked out by hand from
  the ADR text. They cover each kind of block; an activity in several blocks; each refusal rule; states and
  shortest runs; one, several and no admissible order that fits; both marks; cases without a step and lifecycle
  events that are not steps; unknown activities; equal-cost alignments and where a missing step is placed; hand-counted
  pairs and sizes at and above a small budget; both fitness figures, also with an empty population.
- **An independent reference** (T5), standard library only, from the ADR text: it lists the runs of a model up to a
  length, tries every admissible order, takes the least number of insertions and deletions as the cost, and picks
  the canonical alignment by listing every alignment of that cost. It has no budgets.
- **Checks against the reference** (T8): random models and forms, the fixtures, the clean and the noisy datasets.
- **Property tests:** as AC-10; cost 0 exactly when a form is not deviating; the cost never exceeds the steps plus
  the shortest run; results do not depend on the hash seed or the order of the input rows, and but for the event
  positions of deviation rows not on the written order of same-instant events.
- **Reconciliation with variants, in tests only:** for a log without same-instant steps the forms are the
  sequences of the stored grouping; for the others the instants agree with what the grouping stores.
- **Deliberate breaks** (T14): "every order" read as "some order"; the mark; the order of kinds in the canonical
  alignment; each budget's boundary; the stop at the result budget; the population of each fitness figure; a
  refusal rule. Each has to be caught.
- **End to end:** the suite of this phase has two parts, one per interface task. `make e2e`, the whole suite, runs
  on the merged branch after T12a and again after T12b, and T14 runs it on the final commit.

**How independence is kept, by the existing means.** Nothing enforces what an agent reads; these rules are in the
specs, and each handoff states that they were followed.

| Rule | Where |
| --- | --- |
| The engine's author (T6, T7) never opens the hand verdicts, the reference or its tests, or the **four** evidence scripts of this package (`evidence/g0_measurements.py`, and beside it g1_measurements.py, g1_corrections.py and g1_import_bound.py) | *Must not edit* and the context lists of T6 and T7 |
| T4 and T5 work on their own branches. The coordinator merges them into the phase branch only after T7 is handed over, so **until then** the engine's worktree does not hold them. From T8 on the phase branch has them: in a fix round after T8 the engine's author gets the failing case described in terms of the ADR, works in a worktree that holds those files, still does not open them, and says so in the handoff. Nothing but that rule keeps them closed then | Integration order, section 10; rule 4 of the tasks README |
| The reference's author (T5) never opens the engine package, and writes T8 only after handing T5 over | T5 and T8 |
| The fixtures (T2), the verdicts (T4) and the reference (T5) are written by three different sessions, none of which is the engine's | Roles in section 10 |
| The fixtures' author does not use the four evidence scripts. The architect compares the fixtures with the instrument of this package before they are merged, and reports a difference in terms of the ADR | T2 |

**How a disagreement is settled.** When the fixtures, the verdicts, the reference and the engine do not agree,
nobody changes their own side to agree. The finder describes the case in terms of the ADR, without code. The
architect works it out from the ADR text and says which side is wrong. If the text allows both, or is wrong, the
task stops and the owner decides; an accepted answer is then written into the record before work goes on. A hand
verdict is never changed to match the engine without that step.

## 9. Performance

**Method**, as in Phase 05: the production pipeline on a throwaway, migrated database; one cold attempt per fresh
subprocess; three runs, median and range; every rerun must give the same checksum; stages timed by the pipeline;
first and middle pages of each list through the HTTP API; table and index sizes from the catalog; the raw JSON
committed with the report. The logs, limits, budgets and targets are those of the [budgets](budgets.md).

**Who runs it.** An engineer writes a new benchmark script beside the existing ones in `scripts/` (T11). The owner
runs the prepared commands in their own terminal, first a short trial on one small log, then the full run
(decision G1-12). No make target, stack script or permission is added, because the framework is frozen.

**What happens with a result**

| Result | Action |
| --- | --- |
| Every target met | Recorded. Work continues without approval |
| A time over its target by at most 10%, or a miss of a target whose origin is "chosen" in the budgets, other than memory | Recorded with the measurement and a proposed value, and reported at G2. Work continues |
| **Material:** a derived time more than 10% over; peak memory above 1.0 GiB for any log; a checksum that differs between runs; a case of the three scenarios undetermined for `limit`; or a fix that would change a limit, a budget, an ADR or a table | **Stop.** The owner decides |

A benchmark is never made to pass by changing its log, runs or target. Nothing relies on a limit before T11 has
measured it.

## 10. Execution plan

```mermaid
flowchart LR
    G1{{G1}} --> T2[T2 fixtures] & T3[T3 models, generator, noisy logs]
    T3 --> T4[T4 hand verdicts]
    T2 --> T5[T5 reference] & T6[T6 model document]
    T6 --> T7[T7 engine] & T9[T9 models: store and serve]
    T4 & T5 & T7 --> T8[T8 checks]
    T8 & T9 --> T10a[T10a results: store, job, result]
    T10a --> T10b[T10b results: lists] & T12a[T12a pages: models, check, result]
    T10b --> T11[T11 benchmark]
    T10b & T12a --> T12b[T12b pages: forms, activities, cases]
    T11 --> T13[T13 documents]
    T11 & T12b --> T14[T14 QA]
    T13 & T14 --> T15[T15 security audit] & T16[T16 independent review] --> T17[T17 fixes and closing] --> G2{{G2}}
```

| Task | Role | Model, effort | Needs |
| --- | --- | --- | --- |
| T1 This package; **owner gate G1** | architect | | G0 |
| [T2](tasks/t02-fixtures.md) Hand-calculated fixtures | qa-engineer | Sonnet, high | G1 |
| [T3](tasks/t03-models-generator-noisy-logs.md) Scenario models, change operators, three noisy logs | engineer, not T6's, T7's, T10a's or T10b's | Sonnet, medium | G1 |
| [T4](tasks/t04-hand-verdicts.md) Hand verdicts for the noisy logs | qa-engineer, not T2's or T5's | Sonnet, high | T3 |
| [T5](tasks/t05-reference.md) Independent reference | qa-engineer, not T2's or T4's | Sonnet, high | T2 |
| [T6](tasks/t06-model-document.md) The model document: reading, refusals, identity, states | engineer | Sonnet, high | T2 |
| [T7](tasks/t07-engine.md) The engine: forms, verdicts, alignments, fitness, invariants | engineer, T6's | **Opus, high** | T6 |
| [T8](tasks/t08-checks.md) Checks against the reference, the fixtures and the verdicts | qa-engineer, T5's | Sonnet, medium | T4, T5, T7 |
| [T9](tasks/t09-models-service.md) Store and serve models: migration 1, import, API | engineer | Sonnet, high | T6 |
| [T10a](tasks/t10a-results-store-and-job.md) Store results and run the check: migration 2, the fifth leased job, the request, the job and the result (five operations) | engineer | Sonnet, high | T8, T9 |
| [T10b](tasks/t10b-results-lists.md) Serve the lists behind a result: activities, forms, steps, alignments, cases, deviations (seven operations, reads only) | engineer | Sonnet, high | T10a |
| [T11](tasks/t11-benchmark.md) Benchmark, and the limits confirmed | engineer, not T6's, T7's, T10a's or T10b's | Sonnet, medium | T10b |
| [T12a](tasks/t12a-pages-models-and-result.md) Pages: dataset section, models and import, job, result; end-to-end part 1 | engineer | Sonnet, medium | T10a |
| [T12b](tasks/t12b-pages-forms-and-cases.md) Pages: forms table, one form, activities, cases, one case; end-to-end part 2 | engineer | Sonnet, medium | T10b, T12a |
| [T13](tasks/t13-documents.md) Threat model, module map, glossary, operations notes | architect | Sonnet, medium | T11 |
| [T14](tasks/t14-qa.md) QA of the whole phase | qa-engineer | Sonnet, medium | T11, T12b |
| [T15](tasks/t15-security-audit.md) Security audit | security-auditor | Sonnet, medium | T13, T14 |
| [T16](tasks/t16-independent-review.md) Independent review of the whole branch | independent-reviewer | **Opus, high** | T13, T14 |
| [T17](tasks/t17-closing.md) Fix round, acceptance report, map refresh | architect, coordinator | Sonnet, medium | T15, T16 |

**Order and isolation**

- One worktree and branch per task, from the head of `phase-06/conformance-checking`. Workers reuse finished
  worktrees, because the disk is short. The coordinator merges with merge commits, locally. Workers cannot push,
  merge or approve.
- **Gates take turns.** One `make check` at a time on this machine, 7 to 8 minutes each (TB-27). The coordinator
  hands out the turn. No change to the gates is proposed.
- **Why T10 and T12 of the first plan are two tasks each.** The final review of this package found each larger
  than any task of Phase 05. T10a is the
  store and the job, with five operations; T10b is seven reads and changes no table. T12a is the pages that need
  T9 and T10a only; T12b is the pages that need the lists. Each has its own spec, criteria, *May edit* list and
  end-to-end part. The letters keep every other task's number.
- **Side by side:** T2 and T3; then T4, T5 and T6; then T7 and T9; then T10b and T12a; then T11 and T12b and,
  after T11, T13; then T15 and T16. Tasks that share a file run in the order of the
  [tasks README](tasks/README.md).
- **Integration order:** T2, T3, T6, T7, then T4 and T5 (held back until T7 is handed over), T8, T9, T10a, T10b,
  T12a, T11, T12b, T13, T14.
- **Only one task at a time** has the contracts: T9, then T10a, then T10b. Only T9 and T10a have a migration.
  T12a reads the contracts as T10a left them and never edits them, so it does not collide with T10b.
- Routes come from `scripts/agent_routing.py`, run on each spec when its task starts, and are recorded in the spec
  then. Retrieval stays off: each task names its ADRs and documents. Codex is not used.

**What will ask the owner during the phase.** These are permission prompts of the existing settings, not gates:

| When | Command | What it does |
| --- | --- | --- |
| T9 and T10a | The edit of `compose.yaml`, once each | Adds the lines of the new settings (four, then seven) to the shared API environment. The file is protected since FM-01, so the edit asks; a worker that is refused stops and reports, and writes the file in no other way |
| T9 and T10a, before their handoff | `make migration-rehearsal`, once each | Tries the pending migration up, back and up on a database of its own |
| After T10a is merged | `make up`, once | Rebuilds the stack and applies both migrations to the local `pulse` database. Data stays; an older build then needs the downgrade first |
| T11 | The benchmark commands, in the owner's terminal | A short trial, then the full run on generated logs |
| T17 | The incremental codebase map update | As at the end of Phase 05 |

`make app-refresh`, `make app-stop` and `make db-report` need no approval and are used for every end-to-end run
after the migrations are applied.

## 11. Gates

| Gate | Who decides | What has to be true |
| --- | --- | --- |
| **G1** | **Owner** | This package, reviewed independently, is approved |
| Task handoff | Coordinator | Acceptance evidence item by item, only *May edit* files changed, and `make check` passes on the delivered commit |
| Task review | independent-reviewer | Every task that changes product code, from the spec and the diff only. One fix round, more only for a blocker |
| Engine accepted | qa-engineer | T8 passes: reference, fixtures, verdicts |
| Benchmark | Section 9 | Met or recorded: continue. Material: **owner** |
| Interface merge, twice (T12a, T12b) | Coordinator | `make e2e` on the merged branch, axe included |
| Phase QA, audit, review | T14, T15, T16 | Every finding triaged; every blocker and major fixed and checked again |
| **G2** | **Owner** | On one commit: `make check`, `make e2e`, contracts and migrations current, secret scan of the history clean, codebase map current, acceptance report complete |
| G3, G4 | **Owner** | Architectural review and merge |

**Stop for the owner** also on: a new dependency; a change to an existing table, path or accepted ADR; a third
migration; a disagreement that the ADR text does not settle (section 8); a new secret-scan exemption; a permission,
sandbox or framework change; work outside this plan. Routine operations do not stop.

## 12. Security and privacy

- New surface: one write that takes a document, with the refusals of ADR-0044; one write that only enqueues bounded
  work; one deletion; thirteen reads with typed, bounded parameters. No file, no outgoing request, no new secret.
- Activity names from a model or a log reach SQL as parameters only and the page as text only. Errors, failure
  texts and logs hold rules, counts and positions, never a name or a case ID.
- The proposed threat-model entry is two tables: the import's in ADR-0044 and the check's in ADR-0046. T13 writes
  both into the threat model as built, with their tests, and T15 audits them. RB-8 gets the new paths added to its scope, and TB-22 the new lists.

## 13. If the owner keeps precision

The proposal is to defer it **beyond v1.0, with a backlog row** (G1-6). The coordinator adds that row when the
owner approves; no task of this phase does. Precision is worth taking up if models discovered from a log are ever
added, because that is where the figure separates models. Such models are in no phase of the roadmap, and this
proposal does not place them in one: deferring precision promises no release for it.

Nothing in T2 to T17 depends on it. Keeping it adds, after T11: an ADR-0047 that first settles how a conforming
case with several admissible orders counts (three readings give three numbers, ADR-0045), approved by the owner
before any work; fixtures and a reference function for it; one engine function; a third migration with one table;
two API operations and a section of the result page; a line in the benchmark. That is one more task of the size of
T10a, and one more owner decision.

## 14. Risks

| Risk | Effect | Response |
| --- | --- | --- |
| A mistake shared by truth, reference and engine | Wrong verdicts that agree | Three different authors from the ADR text; hand fixtures first; the architect's instrument as a fourth reading; an independent review |
| The ADR text has a gap | Two correct implementations differ | Section 8: stop, the owner decides, the record is corrected before work goes on |
| The generator change alters a committed dataset | Pinned checksums fail | A random stream of its own; `test_synthetic.py` proves byte identity before anything else is merged |
| Random changes miss a class | AC-1 proves less than it says | Planted changes, and a test that every class of section 5 occurs |
| A model with many states, or many steps at one instant | Undetermined for `limit`, or deviations not listed | Limits at import, four budgets, scopes stored and shown; measured for 14 parallel activities |
| An engine that tries every activity at every built state | An accepted model takes seconds to import: measured 12.34 s for one, against 0.13 s | ADR-0044 requires reading only what a state can begin with; T6 tests one reading per transition; T11 times that document |
| Logs with coarse clocks | Few conforming cases: none in two of the three logs with dates only | Correct, and said on the page |
| The ITSM scenario shows 30 undetermined cases in 100 | A reader expects 100 conforming | The verdict paragraph explains the reason; noted for the owner (G1-13) |
| Time, memory and storage of a check are not measured | A killed worker, or a missed target | T11 before anything relies on a limit |
| Two implementations of steps and forms | They drift | The reconciliation test |
| Results accumulate | Disk growth | One result per dataset, model and configuration; TB-06 |
| One gate at a time; one intermittent failure without a name (TB-28) | Waiting; a gate that fails without a defect | Few tasks; the failing test's name is recorded if it returns; no retry to make it pass |
| No CI since the billing lock (EX-1) | Local evidence only | Gates on the exact commit, results recorded |

## 15. Decisions for the owner at G1

Everything decided at G0 is applied and not asked again.

| # | Decision | Recommendation |
| --- | --- | --- |
| **G1-1** | The three ADRs as the basis for implementation. They stay *Proposed* until you accept them at the end of the phase. With them: a model's name is not part of its identity; a model may have the empty run; "extra" comes before "missing" in the canonical order; the checksum keeps the event positions of deviations, so it is equal across the three formats and not across a rewritten order | Approve |
| **G1-2** | Seven tables, two migrations, sixteen API operations, eleven settings with their lines in `compose.yaml`, and a threat-model section written as built: the approval for exactly those. **The stored unit is the form, not the written sequence, which changes the tables you approved with D12.** Every number that a page shows is a stored column or the length of a list | Approve |
| **G1-3** | A deviating case that may only be incomplete (your D7 asks that it is told apart). **Deviating with the mark** `may_be_incomplete`, counted apart everywhere; or **undetermined** with a third reason. Measured: the mark applies to 100 of 530, 600 and 791 single skipped steps, the skip of each case's last step. Under the first reading a skipped last step is flagged, AC-1 expects it among the deviating cases, and **such cases count among the deviating in case fitness**, so a log with many unfinished cases shows a lower figure, with their number beside it. Under the second it is never flagged, AC-1 expects it among the undetermined, and it is in neither fitness figure. **The package is written for the first. Choosing the second needs a correction round before T2 starts:** ADR-0045 (the verdict table, the mark and both fitness populations), the roadmap's exit sentence, the words of the interface, the `reason` column with its check constraint and the counts beside it, the format of the hand verdicts, and AC-1; that round is reviewed like this one | Deviating with the mark: it is your definition of deviating, and the mark keeps the two apart |
| **G1-4** | Deviations and cost as the least over every admissible order, not in the written order. **This changes the approved D5**, which took the written order and listed the least cost over all orders under "not in this phase" | Approve: verdict, cost and alignment then depend on what the log recorded and on nothing else |
| **G1-5** | A case without a completed activity is not assessed, and is counted beside the three verdicts | Approve: it follows ADR-0039 |
| **G1-6** | Precision is deferred **beyond v1.0, with a backlog row** that the coordinator adds on approval; the roadmap's sentence then says so. It is worth taking up if models discovered from a log are ever added. **Those models stay in no roadmap phase: this decision defers precision and schedules neither it nor them,** so it removes a figure from v1.0 without naming a release for it. Four reasons, of unequal weight: its population empties with a coarse clock (0, 0 and 2 of 100 cases with dates only), which is the strong one; its definition is open for cases with several admissible orders, though the three readings differ little where measured (0.896, 0.897, 0.900); it tells little about a declared model (0.897 to 0.986 at G0, against 0.526 for a graph, which is out of scope); and it is a task of the size of T10a | Defer. Section 13 says what keeping it adds |
| **G1-7** | The limits, budgets and targets of the [budgets](budgets.md) as initial values, and "material" as section 9 defines it. **One limit is new against the approved D8**, which named bytes, blocks and depth: a model is refused above 10,000 built states or 200,000 transitions, so that the import stays within 2 s. That holds for an engine that reads only the activities a built state can begin with, which ADR-0044 now requires: one accepted document took 12.34 s when every activity was tried and 0.13 s otherwise | Approve |
| **G1-8** | The reworded texts of stage A: the roadmap's section and exit criterion for Phase 06, the dataset strategy, the glossary and the module map | Approve |
| **G1-9** | The ground truth of section 5: three new noisy datasets of 100 cases, a change rate of 0.2 with planted changes, labels from the generator, and hand verdicts for every labelled case and every case with a shared instant | Approve |
| **G1-10** | The interface specification: no new direction, and the words of its section 3 | Approve |
| **G1-11** | Models: Opus with high effort for the engine (T7) and the final review (T16); Sonnet otherwise. This is a choice beyond the routing: the routing table and script give a tier, roles and skills, and no model. By the framework's own rule every role inherits the model of the session that starts it, so without this decision each task runs on whatever model you start its worker with | Approve: the pattern of Phase 05, on your existing subscription |
| **G1-12** | The five kinds of prompt in section 10: two edits of the protected `compose.yaml` for the settings' lines, two migration rehearsals, one `make up` that applies both migrations to your local database, the benchmark run by you in your terminal, and the map update at the end | Approve for this phase. No permission or sandbox setting changes, and no volume is removed |
| **G1-13** | To note, not to decide: under the decided verdicts the ITSM scenario shows 30 undetermined cases in 100 at full precision, in the clean log and in the demo | Noted |

**After approval,** T2 and T3 start. The next owner gate is G2, unless something material happens before.
