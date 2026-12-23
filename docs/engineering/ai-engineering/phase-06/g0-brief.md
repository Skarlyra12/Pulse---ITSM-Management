# Phase 06: Conformance checking, G0 architectural brief

- Status: **Proposed**, for the owner's G0 review. Nothing is implemented, and no ADR is written.
- Date: 2026-12-23. Base: `main` at `240afbe` (FM-01 and TB-13 merged, pull requests #17 and #18), read with the
  closure commit `dbc812c`, which changes documents only.
- Route (`scripts/agent_routing.py`, run on this text): medium tier, because a brief lists no paths to edit; reviewer: an
  independent Claude reviewer; Codex not needed. The tasks are routed one by one at G1. By the
  [routing table](../routing.md), new ADRs, migrations, contracts and a threat-model change put the implementation in a higher tier.
- Inputs: the [roadmap](../../../roadmap.md), the [readiness report](../maintenance/phase-06-readiness.md), the
  [module map](../../../architecture/domain-modules.md), the [dataset strategy](../../../architecture/synthetic-dataset-strategy.md),
  the [threat model](../../../security/threat-model.md), the [backlog](../../technical-backlog.md), the
  [codebase map](../../../CODEBASE_MAP.md), ADR-0004, 0009, 0012 to 0014, 0017 to 0023, 0027, 0028, 0030, 0032 and
  0038 to 0043, and measurements made for this brief on the three committed synthetic logs: the
  [script](evidence/g0_measurements.py) (standard library only, read-only) and the [output](evidence/g0-measurements.txt) of one
  run. The coordinator ran it a second time and got the same counts.

**In one paragraph.** A new module, `conformance`, compares the cases of a dataset with a *reference model* that a
person declares: a small JSON document that says which steps may follow which, built from sequence, choice, parallel
work and repetition. A worker computes once, per dataset and model, which cases fit the model and, for those that do
not, which steps are extra or missing. A case is called *deviating* only when no order of its same-instant steps
fits; where the log did not record the order that would decide, the answer is "undetermined". Every count opens onto
its cases, and every extra step onto its event. The stored directly-follows graph is not proposed as a reference:
on the onboarding log it accepts 444 of 791 single skipped steps (measured). Token-based replay is not needed for
the exit criterion and is not proposed; precision is defined and can be postponed. The phase needs no new dependency
and no Petri net. It needs new tables, a new kind of input with its own threat-model entry, and new synthetic logs
with injected deviations, because the committed ones contain none. **Section 10 lists the fourteen decisions for
the owner.**

No independent review of this brief has been made yet.

## 1. Functional requirements

### Definitions (they become the glossary entries)

| Term | Definition |
| --- | --- |
| Reference model | A declared description of the sequences of steps a process allows. It is written by a person or by a scenario's generator. It is not discovered from a log |
| Block | A part of a model: one *activity*; a *sequence* of blocks; a *choice* of exactly one block; *parallel* blocks, whose steps may interleave in any order; a *repetition* of a block; an *optional* block |
| Run | A sequence of activities that the model allows from its start to its end |
| Sequence | The activities of a case's steps (completed activities), by timestamp, then source position: [ADR-0039](../../../adr/0039-variant-semantics-completed-activities-in-source-order.md), unchanged |
| Fits | A sequence fits when it is a run of the model |
| Alignment | A pairing of a sequence with a run, move by move: *synchronous* (both agree), *extra* (a step the model has no place for) or *missing* (a step the model requires here). Its cost is the number of extra and missing moves. An *optimal* alignment has the least cost; among several, one fixed rule chooses |
| Deviation | One extra or missing move of the optimal alignment of a case |
| Case status | `conforming`, `deviating`, `undetermined`, `not_checked` or `without_steps` (section 3) |
| Order-sensitive case | A conforming case that would not fit under another order of its same-instant steps |
| Case fitness | Conforming cases divided by the cases with at least one step |
| Alignment fitness | One minus the cost, divided by the steps of the sequence plus the shortest run of the model: the cost of the worst possible alignment |
| Precision (optional) | Of everything the model allows next after what conforming cases did, the part that some case did |

### Requirements

| # | Requirement |
| --- | --- |
| FR-1 | Import a reference model as a JSON document, validate it, and store it unchanged under an identity derived from its content. List models and show one as an indented outline |
| FR-2 | Check a dataset against a model in the worker, and store the result so that it opens again with the same numbers |
| FR-3 | Give every case exactly one status. The statuses add up to the dataset's cases |
| FR-4 | Never call a case deviating when an unrecorded same-instant order could explain it: it is *undetermined*. Count the order-sensitive cases beside the conforming ones |
| FR-5 | For every sequence that does not fit, store an optimal alignment and say in words which steps are extra and which are missing, and where |
| FR-6 | Give case fitness and alignment fitness, each with the whole numbers behind it and the cases left out of it |
| FR-7 | Say for each activity how often it is synchronous, extra and missing, and in how many cases |
| FR-8 | Open every count onto its cases, every extra step onto its event, and every missing step onto the case and the two events between which it is missing |
| FR-9 | Count what is not assessed, so that nothing disappears silently: cases without steps, events that are not steps, activities of the log that the model does not know, and activities of the model that the log never shows |
| FR-10 | When a budget ends a search, say so: the cases are *not checked*, never conforming and never deviating |
| FR-11 | Refuse what exceeds a limit (events, size of a model), with the limit |
| FR-12 | Optional, see D4: precision, with every unused possibility listed |

**Not in this phase:** the stored directly-follows graph as a reference (D2), any discovery of block models (the
inductive miner), Petri nets, PNML or BPMN import and export, token-based replay (D3), rules on data (for example
"credit check above an amount"), rules on time and SLA (Phase 07), resources, probabilities or durations in a model
(Phase 08), a drawing of the model, deviations on the process map, comparing two results, editing a model in the
browser, costs other than 1 per move, and the least cost over all same-instant orders.

## 2. Current architecture assessment

| Need | Today | Gap |
| --- | --- | --- |
| Events of a dataset, in bulk | `event_logs.service.read_trace_events` (case, activity, lifecycle, timestamp, source position); `read_analysis_events` adds event IDs | None. **No change to Event Log Management** |
| Dataset identity and deletion lock | `read_dataset_identity`, `fingerprint()`, `lock_published_dataset` | None |
| Background jobs | `pulse.leasing.LeasedPipeline` runs one attempt for four job types (ADR-0043) | A fifth type sets `jobs`, `logger`, `events`, `failure` and `subject`, implements `_claim` and `_process`, keeps a one-line `_heartbeat`, and uses `**LEASED_TASK`. `apps/api/tests/integration/test_job_runner_parity.py` must be extended with its first commit |
| Versioned, immutable results | The pattern of ADR-0019, ADR-0030 and ADR-0040 | None to invent |
| Sequence and same-instant form of a case | In the variants engine only. A module reaches another through its service, the variants service has no bulk read of sequences, and ADR-0040 states that nothing depends on variants | Conformance needs its own sequence code, or a decision (D9) |
| A reference model | Only directly-follows graphs are stored. Each belongs to one dataset, and its nodes are every event under a projection (ADR-0018), not steps | New. Order-to-cash shows the difference: 736 events, 636 steps |
| Declared models of the scenarios | `apps/api/src/pulse/synthetic/generating_models.py` declares allowed starts, ends and pairs. The dataset strategy names a model file per dataset that does not exist | A block model per scenario has to be written |
| Import of a model | None. The only import is event logs (threat model, B5) | New trust boundary |
| Deviations in the synthetic logs | None. `apps/api/src/pulse/synthetic/generator.py` has no deviation operator. Its only disorder is writing two records out of time order in about 5% of cases, which the canonical order undoes | New generator code and new datasets |
| Ground truth for conformance | None. The truth file of each dataset records times and how often each activity ran, not which order is allowed | New |
| Lists, cursors, problem errors, polling page, scrolling tables | Reusable | TB-18 and TB-22 stay open; new lists must not add to them |
| Boundary to discovery (TB-29) | Analytics receives discovery's ORM row and engine types | A second reader would copy that (D10) |

**The three committed logs, as a check would see them** (measured for this brief):

| | ITSM | Order-to-cash | Onboarding |
| --- | --- | --- | --- |
| Cases; events; steps | 100; 571; 571 | 100; 736; 636 | 100; 812; 812 |
| Distinct sequences | 9 | 5 | 36 |
| Cases written out of time order | 9 | 4 | 2 |
| Cases with steps of two activities at one instant | 30 | 0 | 0 |
| Cases that fit the scenario's block model | 100 | 100 | 100 |

The block models were written by hand from `apps/api/src/pulse/synthetic/scenarios.py` for this measurement. Their
starts, ends and pairs equal those of the committed generating models in all three scenarios (for order-to-cash with
the start event of "Pick goods" left out). **So the committed data holds no deviation at all**, and the order-to-cash
log never shows "Reject order", one of its model's two ends.

**Five rules pull in different directions, and this phase has to settle them:**

1. The roadmap says "discovered or imported models". The only discovered model is a directly-follows graph, and
   ADR-0018 says what it cannot tell: choice and parallel work look the same.
2. The roadmap names token-based replay. It is defined on Petri nets, and the roadmap's Phase 02 puts Petri nets
   behind their own architectural approval.
3. The order inside one instant is "a deterministic convention, not a claim about causal order" (ADR-0014), but a
   replay is made of order (TB-17).
4. The module map stores an imported model "through Discovery's interface", but every model of discovery belongs to
   a dataset, and a declared model belongs to none.
5. The dataset strategy lists example deviations that no check of step order can see (a delay, a skipped credit
   check that depends on an amount) or that the scenarios' code does not contain (an approval before access).

## 3. Proposed architecture

```mermaid
flowchart LR
    U[Browser] -->|import a model, request, read| API[conformance API]
    API -->|validated model| DB[(model and result tables)]
    API -->|job| Q[(Redis)] --> W[Worker]
    W -->|read events, identity, lock| EL[Event Log Management]
    W --> E[conformance engine<br/>pure Polars and Python]
    E --> W -->|one transaction| DB
    API -->|statuses, sequences, deviations, cases| DB
```

### Module

`pulse.modules.conformance` owns the reference models and the results. In this phase it depends on
`event_logs.service` only. Its `engine/` package is pure, like those of discovery, analytics and variants. New
import-linter contracts enforce both. It reads neither discovery nor variants (D9, D10).

### The reference model

A model is one JSON document in a format that Pulse defines (section 6). It is **block-structured**, so it always
has at least one run and cannot deadlock. That is what makes an alignment well defined without a soundness check.
The engine reads the model as a set of states ("what may come next"), built on demand. No Petri net is built,
stored or shown.

The three scenarios fit this form. Onboarding, for example: Sign, Record; then in parallel "Create accounts and
one or more Grant access", "Prepare workplace" and "Order, then Deliver equipment"; then First working day. The
three models have 9, 8 and 21 states (measured); section 6 shows the ITSM model as a document.

### One computation

1. Read the events in a `REPEATABLE READ` snapshot and build each case's sequence by ADR-0039.
2. Group equal sequences. Everything below is computed once per distinct sequence, not per case.
3. For each sequence, search the optimal alignment. Cost 0 means that it fits.
4. For each case with steps of two activities at one instant, decide the status over all orders (below).
5. Store, for every deviating case, one row per extra or missing step, with the event it concerns.
6. Check the invariants and publish in one transaction that holds the dataset against deletion.

**Invariants, checked before publishing:** the statuses add up to the dataset's cases; steps plus other events are
the dataset's events; a sequence fits exactly when its cost is 0; the stored alignment is valid, that is its model
side is a run and its log side is the sequence; a deviating case has as many deviation rows as its cost; every
extra step names an event of that case and activity.

### Order inside one instant (TB-17)

**Recommended: keep the written order for the sequence and its alignment, and let the status depend on every
order.**

| Status | When |
| --- | --- |
| `conforming` | The sequence fits as written. It is also marked *order-sensitive* when some other order of its same-instant steps would not fit |
| `deviating` | **No** order of its same-instant steps fits |
| `undetermined` | It does not fit as written, but another order of the same events fits |
| `not_checked` | A budget ended the search or the check of the orders |
| `without_steps` | The case has no completed activity, so it has no sequence |

- The sequence is the one of the variant explorer, so both pages agree.
- "Deviating" never depends on the written order. That is the claim of the exit criterion.
- The deviations listed for a deviating case follow the written order; the page says so when the case has
  same-instant steps.
- The rule's name is part of the configuration, as in ADR-0039, so another rule would be a new result.

Measured by rounding the clock of the three logs. "Changed" cases are the clean cases with one step skipped or two
neighbouring steps swapped, kept only when the change leaves the model:

| Log and clock | Clean cases a replay in written order calls deviating | With the rule | Changed cases | Deviating | Undetermined | Read as conforming |
| --- | --- | --- | --- | --- | --- | --- |
| ITSM, seconds | 0 | 0 | 991 | 961 | 30 | 0 |
| ITSM, hours | 3 | 0 | 991 | 800 | 188 | 3 |
| ITSM, dates only | 8 | 0 | 991 | 636 | 347 | 8 |
| Order-to-cash, seconds | 0 | 0 | 1,129 | 1,129 | 0 | 0 |
| Order-to-cash, hours | 0 | 0 | 1,129 | 1,015 | 114 | 0 |
| Order-to-cash, dates only | 0 | 0 | 1,129 | 752 | 377 | 0 |
| Onboarding, seconds | 0 | 0 | 1,183 | 1,183 | 0 | 0 |
| Onboarding, hours | 0 | 0 | 1,183 | 1,183 | 0 | 0 |
| Onboarding, dates only | 0 | 0 | 1,183 | 1,016 | 167 | 0 |

**In every row the rule calls no clean case deviating.** A plain replay does, once two records written out of time
order share an instant (3 and 8 ITSM cases). The price is visible in the same table: with dates only,
347 of 991, 377 of 1,129 and 167 of 1,183 real changes can no longer be told from an unrecorded order. That is
correct, and the page says so.

**What the rule does not do.** Three and eight changed ITSM cases read as conforming, because the order in which
they were written happens to fit. They are order-sensitive, and counted as such. And even at full precision, 30
changed ITSM cases are undetermined: incidents created by monitoring register and categorise in the same second, so
a swap of those two steps cannot be seen. TB-17 stays open for the outputs of ADR-0018 and ADR-0029.

### Lifecycle, unknown activities, unfinished cases

- **Steps only.** A start event is not a step (ADR-0039), so it is neither extra nor missing. It is counted.
- **An activity the model does not know** is always an extra step. The result lists these activities.
- **A case that stops early** fits the beginning of a run and nothing more. The log cannot say whether it is
  unfinished or deviating. It is `deviating`, marked *stops early* (every deviation is a missing step after its
  last event), and counted apart (D7).
- **Repetitions** are kept as observed. Whether a second "Resolve" is rework or a deviation is what the model says.

### Complexity and memory

N events, C cases, V distinct sequences, L steps of one sequence, M states of the model, A activities.

| Part | Time | Bound |
| --- | --- | --- |
| Read, sort, group | O(N log N), O(N) memory | Event limit, 1,000,000 to begin with |
| One alignment | At most (L + 1) × M search states, each with at most A + 2 moves | A budget of search states per sequence; beyond it, `not_checked` |
| All alignments | V searches | V ≤ C |
| Orders of one instant | The product of (count + 1) over its activities, times M | A budget per case; beyond it, `not_checked` |
| Stored result | C case rows, V sequence rows, one row per deviation of a deviating case | Grows with the log |

M is the product of the sizes of parallel blocks: twenty single activities in parallel have 2²⁰ states (reasoned,
not measured). That is why a model has size limits and a search has a budget. On the three scenarios the search is
small: 565, 393 and 2,457 distinct changed sequences were aligned with at most 44, 39 and 79 search states each, in
0.01, 0.01 and 0.08 s in plain Python (the instrument of this brief, one run, not the engine).

### User interface (tables and text; no drawing)

- **Models:** a list, an import form (paste or choose a JSON file), and the model as an indented outline.
- **Request and progress** from the dataset page, as for variants.
- **Result:** a summary in words (conforming, of which order-sensitive; deviating, of which stops early;
  undetermined; not checked; without steps), both fitness figures with their whole numbers, then the sequences
  that do not fit, most cases first, each with its deviations in words ("missing: Categorise, after Register
  incident"; "extra: Resolve"). Never by colour alone.
- **Activities:** synchronous, extra and missing, per activity.
- **Cases** by status, sequence or activity; a case's deviations link to its events.

## 4. Alternatives and trade-offs

### A. What a reference model is

| Option | For | Against |
| --- | --- | --- |
| **A declared block model (recommended)** | Tells choice from parallel work and "once" from "any number of times". Always has a run. Small format, written by hand. The dataset strategy already calls each scenario a process tree | A new format and a new input. No model comes from a log |
| The stored directly-follows graph | Nothing to import; linear check | Cannot see a skipped or added step inside parallel work (below). Checked against the log it came from, everything fits by construction. Its nodes are events under a projection, not steps |
| A filtered view of the stored graph (ADR-0023) | A "main path" without a new format | Calls rare behaviour a deviation. The threshold decides the answer |
| Petri nets, imported as PNML, or BPMN 2.0 XML | Standards that modelling tools write; token-based replay is defined on nets | An XML parser on a new boundary; nets can deadlock or grow without bound, so import needs a soundness check; only a part of BPMN is block-structured; both behind their own approval since Phase 02 |
| A discovered block model (inductive miner) | "Discovered" in the roadmap's sense | A second discovery algorithm. Not needed for the exit criterion |

Measured on the committed logs: every single change of every case, and what each kind of model says.

| Change | ITSM: sites; still allowed | Order-to-cash | Onboarding | Deviating, but accepted by the scenario's directly-follows graph |
| --- | --- | --- | --- | --- |
| Skip one step | 571; 41 | 636; 36 | 812; 21 | Onboarding: **444 of 791**. Others: 0 |
| Swap two neighbours | 461; 0 | 529; 0 | 703; 311 | 0 |
| Repeat one step | 571; 35 | 636; 30 | 812; 112 | 0 |
| Insert one known activity | 4,236; 169 | 5,359; 171 | 5,681; 175 | Onboarding: **1,216 of 5,506**. Others: 0 |

The graph discovered from the log itself gives the same numbers as the declared one. Only single changes were
measured. Two changes can also pass a graph in ITSM (a second reopening follows only allowed pairs), which is
reasoned, not measured.

### B. Techniques

| Technique | On a block model | Needed for the exit criterion | Opens onto |
| --- | --- | --- | --- |
| **Fit check** | Is the sequence a run: exact | **Yes.** It is the flag | Cases |
| **Check of all same-instant orders** | Section 3 | **Yes**, for "exactly": ITSM has 30 such cases | Cases |
| **Alignment** | Least number of extra and missing steps: exact | Not for the flag. Yes for "deviations per case", and to explain a flag (ADR-0012, rule 4) | Extra: the event. Missing: the case and its two neighbouring events |
| **Fitness** | Two ratios of whole numbers | No | Cases |
| **Precision** | For each beginning that a conforming case has: what the model allows next, and what some case did next | No | Each unused possibility, and the cases that reached it |
| **Token-based replay** | Needs a Petri net made from the model, with silent transitions for every choice, loop and parallel block | No | Places, which a block model does not have |

- **Token-based replay is not proposed.** With silent transitions it has to guess which to fire, and can report
  missing tokens for a sequence that fits (from the literature; not measured here). So it could not decide the flag
  "exactly", and would be a second, weaker number beside an exact one. Its usual reason, speed, does not apply:
  alignments run once per distinct sequence.
- **Precision** costs one more pass and one more table. On the clean logs (measured, the end of a case counted as
  one possibility):

  | | ITSM | Order-to-cash | Onboarding |
  | --- | --- | --- | --- |
  | Block model | 1,020 of 1,041 (0.980) | 958 of 972 (0.986) | 1,504 of 1,677 (0.897) |
  | Directly-follows graph of the scenario | 1,020 of 1,056 (0.966) | 958 of 972 (0.986) | 1,504 of 2,860 (0.526) |

  It is the figure that shows when a model allows too much. It can be delivered last, or postponed (D4).
- A fit check without alignments would meet the criterion's words with less code. Not recommended: a flag without
  the step that causes it cannot be explained or traced.

### C. Order inside one instant

| Option | For | Against |
| --- | --- | --- |
| **Written order for the sequence; status over all orders (recommended)** | Agrees with the variant explorer. No clean case is called deviating in any measured row | A conforming case can depend on the written order; it is counted, not hidden |
| Status over all orders, and "conforming" only when every order fits | The status never follows the written order, which is what ADR-0038 decided for the completeness status of analytics | 30 of 100 clean ITSM cases would be undetermined at full precision, all 100 by the hour, and 82 of 100 order-to-cash cases by the hour (measured) |
| Replay in written order, without a word | Simplest | Calls clean cases deviating: 3 and 8 in the measured ITSM rows |
| Steps of one instant as one unordered step | Claims nothing | Disagrees with the variant explorer and the map; a new sequence definition |

The four outcomes behind the first two options are stored either way, so the wording can change without a new
computation (D6).

### D. Where sequences come from

| Option | For | Against |
| --- | --- | --- |
| **Conformance builds them itself, by ADR-0039 (recommended)** | No new dependency between modules; one job | A second implementation of the same rule. A test reconciles it with the stored variant grouping |
| Read the stored variant grouping | One implementation; no events read | Changes "nothing depends on variants" in the accepted ADR-0040, needs a grouping first, and needs transfer objects there too |
| Move the rule into shared code | One implementation | Changes a working module for a second caller |

## 5. Required ADRs

Written for G1 and approved there. Nothing is implemented before that.

| Proposed | Decides |
| --- | --- |
| ADR-0044 Reference models | The block model, its JSON format and version, canonical form and identity, limits and validation, who owns it, and what is left out (graphs, Petri nets, PNML, BPMN, discovery) |
| ADR-0045 Conformance semantics | Sequence, fit, alignment, cost and the rule among optimal alignments, the statuses and the same-instant rule, cases that stop early, fitness, what is counted but not assessed |
| ADR-0046 Conformance results | Identity, versions, storage, the job, budgets and their scope, invariants, provenance of a deviation |
| ADR-0047 Precision (only with D4) | Definition, denominators, what is listed |

No accepted ADR changes. Three differences have to be said in the new records. A missing step has no event of its
own, so it is traced to its case and its neighbours (ADR-0012, rule 2). A budget states its scope instead of
refusing the whole result, as in ADR-0041 and unlike ADR-0022 and ADR-0023. And the module map's sentence about
imported models is corrected (D9). If D2 and D3 are approved, the roadmap's sentence for Phase 06 is reworded at
G1; the ground-truth rules go into the dataset strategy, not an ADR.

## 6. Proposed data and API contracts

### The model document (format version 1; fixed in ADR-0044)

```json
{"format": "pulse-process-model", "version": 1, "name": "Incident management",
 "model": {"sequence": [
   {"activity": "Register incident"}, {"activity": "Categorise"}, {"activity": "Assign to group"},
   {"optional": {"repeat": {"activity": "Reassign"}}}, {"optional": {"activity": "Escalate"}},
   {"activity": "Resolve"},
   {"optional": {"sequence": [{"activity": "Reopen"}, {"activity": "Resolve"}]}},
   {"activity": "Close"}]}}
```

Six kinds of block: `activity`, `sequence`, `choice`, `parallel`, `repeat` (one or more times) and `optional`. An
activity may appear in several places. Names are compared exactly with the log's, as ADR-0039 compares them.

### Tables

| Migration | Table | Content |
| --- | --- | --- |
| 1, models | `reference_model` | ID, name, format version, the canonical document, its checksum, counts of blocks and activities, the SHA-256 of what was submitted |
| 2, results | `conformance_job` | The lease columns every job has; one live job per cache key |
| | `conformance_result` | Dataset and fingerprint, model and its checksum, algorithm and versions, typed configuration, totals per status, the whole numbers of both fitness figures, scope, checksum, library versions |
| | `conformance_activity` | The names behind the numbers; per activity its synchronous, extra and missing moves and their cases; whether the model knows it |
| | `conformance_sequence` | Number, steps as whole numbers, cases, cost, whether it fits as written |
| | `conformance_case` | Case, its sequence, status, order-sensitive, stops early; indexed by status and by sequence |
| | `conformance_deviation` | One row per extra or missing step of a deviating case: place, kind, activity, the event of an extra step, the neighbouring events of a missing one |
| 3, only with D4 | One table | The unused possibilities, per state reached |

Rows are immutable (triggers). Results go with their dataset. The deviation table has at most one row per step of
a deviating case plus its missing steps; its real size is measured in the benchmark, not known today.

### Identity and versions

- **Model ID:** a UUIDv5 of the checksum of the canonical document (sorted keys, no whitespace, UTF-8, the name left
  out). Importing the same model twice gives the same model.
- **Cache key of a result:** dataset fingerprint, model checksum, algorithm `conformance`, `ALGORITHM_VERSION`,
  `RESULT_SCHEMA_VERSION` and the normalised configuration: step rule, same-instant rule, cost rule, and every
  budget that can change an outcome. A limit that only refuses is not part of it (ADR-0040).
- **Checksum:** content only, by the method of ADR-0040, so one log imported as CSV, JSON and XES gives one
  checksum. Library versions are stored beside the result.
- A result names the model's format version and the algorithm version; an old result stays readable after either
  changes (ADR-0030).

### API (paths under `/api/v1`; generated contracts change)

| Method and path | Returns |
| --- | --- |
| `POST /reference-models` | 201 and the model, or 200 if the same content exists |
| `GET /reference-models`, `GET /reference-models/{id}` | The paged list; one model with its document and counts |
| `DELETE /reference-models/{id}` | Local mode only; refused while a result uses the model |
| `POST /datasets/{id}/conformance` | 202 and a job, or 200 if the result exists |
| `GET /conformance-jobs/{id}` | Status, timings, result |
| `GET /datasets/{id}/conformance` | Results, newest first, paged |
| `GET /conformance-results/{id}` | Identity, configuration, totals, fitness, scope, what is not assessed |
| `GET /conformance-results/{id}/sequences?fits=` | Distinct sequences with cases and cost; paged |
| `GET /conformance-results/{id}/sequences/{number}` | One sequence and its alignment; moves are paged |
| `GET /conformance-results/{id}/activities` | Per activity: synchronous, extra, missing; paged |
| `GET /conformance-results/{id}/cases?status=&sequence=&activity=&kind=` | The cases behind any count; paged |
| `GET /conformance-results/{id}/deviations?case_id=` | The deviations of one case, with their events; paged |

Errors follow ADR-0009 and never repeat a submitted value: a refused model gets the rule it broke, a count and a
position in the document, never a name. Lists use the range and surrogate checks of the variant lists (TB-18) and
run under `PULSE_PROVENANCE_TIMEOUT_MS`.

### Settings (initial values are proposals; none is measured yet)

`PULSE_CONFORMANCE_MAX_EVENTS` (1,000,000, as for variants), `PULSE_CONFORMANCE_LEASE_SECONDS`,
`PULSE_CONFORMANCE_MAX_ATTEMPTS`, `PULSE_CONFORMANCE_MAX_SEARCH_STATES` (per sequence) and
`PULSE_CONFORMANCE_MAX_ORDER_STATES` (per case), both part of a result's identity and both with a ceiling, and
`PULSE_REFERENCE_MODEL_MAX_BYTES`, `PULSE_REFERENCE_MODEL_MAX_BLOCKS` and `PULSE_REFERENCE_MODEL_MAX_DEPTH`.

### Imported models: a new trust boundary (a proposed entry B12 of the threat model)

The XES import needed a hardened XML parser, streaming, a staged file and a worker (B5). A model is far smaller,
so the boundary is simpler, but it is new:

| Threat | Control |
| --- | --- |
| A huge or deeply nested document | A byte limit below the API's request limit, enforced before parsing; limits on blocks and depth; a `RecursionError` of the JSON parser answered as a refusal, not a 500 (the lesson of TB-18) |
| A model whose states explode (wide parallel blocks, nested repetitions) | Nothing heavy at import. In the worker: budgets per sequence and per case, `not_checked` beyond them, and the lease renewed during the search, with a test (the lesson of TB-25) |
| A document that two readers understand differently | A strict schema; duplicate keys refused; unknown members refused without repeating their name (TB-19); no numbers; NUL and lone surrogates refused, as ADR-0014 refuses them in events |
| A model changed after a result was computed | Models are immutable; a result holds the model's checksum |
| An error or a failed job repeats an activity name | Rules, counts and positions only; a fixed failure text |
| A deviation read as a fact where the log is silent | `undetermined`, order-sensitive and stops early are counted on the page |
| A wrong result from an engine defect | Invariants, the validity check of every alignment, an independent reference, hand-calculated fixtures |
| Demo visitors import models or start checks | Every `POST` and `DELETE` is a write, refused by the single write guard (ADR-0013). The demo reads prepared models and results; seeding them is Phase 10 |
| Results fill the disk | One result per dataset, model and configuration; no retention (TB-06). RB-8 gains the new paths |

A model arrives in the request body, not as a staged file, so the path and staging threats of B5 do not apply. It
holds activity names, which can say what a business does: it stays on the local deployment and can be deleted.

## 7. Acceptance criteria and test strategy

### Ground truth: what "exactly equal" requires

Today there is nothing to compare with (section 2). The phase adds, **before the engine and by other agents**:

1. **The three block models,** written by hand from the scenarios' code, committed as files.
2. **Deviation operators in the generator** (skip, swap, repeat, insert), with their own random stream, so that the
   committed datasets stay byte-identical (`apps/api/tests/unit/test_synthetic.py` pins them). The generator
   records what it did: case, operator, position, activities. An operator acts on a whole execution, so a skipped
   "Pick goods" loses its start event too.
3. **Three new noisy datasets,** complete cases only, beside the clean ones.
4. **A verdict per changed case, written by hand** from the model's text: deviating, changed but still allowed, or
   undetermined. With about 100 cases a scenario, every changed case can be read.

"Exactly" then depends on four definitions. The first two are measured above:

| Question | Rule | Evidence |
| --- | --- | --- |
| A change leaves an allowed sequence | It is not a deviation. Truth is the verdict on the resulting case, not the operator | 311 of 703 swaps in onboarding, and 41 of 571 skips in ITSM, stay allowed |
| A change that an unrecorded order could explain | Undetermined, in the truth and in the result | 30 such swaps in ITSM |
| Several changes in one case | One verdict on the result; they can cancel | Reasoned |
| Rules on data or time | Not deviations in this phase; the truth does not list them | A skipped credit check is a run of the model |

The noisy logs must hold each kind at least once in every scenario where it can occur, and the ITSM log a
same-instant case of each status.

### Functional

| # | Criterion | Evidence |
| --- | --- | --- |
| AC-1 | **The roadmap's criterion.** In each of the three noisy logs, the `deviating` cases are exactly the cases the hand verdicts call deviating, and the `undetermined` cases exactly those called undetermined. No case is `not_checked` | Three literal tests, set against set |
| AC-2 | Every hand-calculated fixture agrees with the engine and with the reference: statuses, costs and the listed deviations | Expected values committed before the engine |
| AC-3 | Two computations give one checksum, also from CSV, JSON and XES | Integration test |
| AC-4 | Rewriting the same-instant order of a log never changes which cases are deviating | Fixture, and a property test against every permutation |
| AC-5 | Every displayed number of cases equals the rows of its list, and every deviation names an event of its case | Reconciliation test over all pages |
| AC-6 | A stored result opens with the same numbers after a newer algorithm version exists | Integration test |
| AC-7 | Each refusal of a model names its rule and never a submitted value; each limit and budget behaves as written, at and above it | Tests per rule |
| AC-8 | The clean logs: all 300 cases conform; the 30 ITSM cases are order-sensitive | Test on the committed datasets |

### Non-functional

**Targets to confirm in the first benchmark,** for ITSM with 1,000,000 events and injected deviations: a check in
6 s end to end, a peak of 1.0 GiB for an attempt, and 100 ms for the first page of every list. They start from the
grouping of Phase 05, which reads the same events ([benchmark](../../../benchmarks/phase-05-variants.md): 2.70 s and
631.3 MiB for that log, with 33 distinct sequences). A miss is reported to the owner, not tuned away. No target is
given for a log in which most cases differ, a wide parallel model or a log with dates only: nothing measured
supports one, so the benchmark reports them first, with order-to-cash.

### Accessibility and end to end

- WCAG 2.2 A and AA rules with axe on every state, at 1440, 390 and 320 CSS pixels: automated evidence, not a claim
  of conformance (RB-9). Everything works with the keyboard; tables use the shared scrolling wrapper (TB-20).
- One path: import a model, request a check, read the result, open a deviating case and its event. States: no
  model, refused model, running, undetermined, not checked, failed load, deleted dataset, read-only demo.
- The suite runs when each interface change is merged.

### Test strategy

- **Hand-calculated fixtures:** each kind of block; an activity in two places; unknown activities; extra and
  missing steps at the start, inside and at the end; a case that stops early; lifecycle events that are not steps;
  a case without steps; same-instant steps with each of the four outcomes; a budget that is reached.
- **Independent reference:** standard library only, from the ADR text, written without seeing the engine. It lists
  the runs of a model up to a length, takes the least number of insertions and deletions as the cost, and tries
  every order of every instant.
- **Property tests:** cost 0 exactly when the sequence is a run; the cost never exceeds the steps plus the shortest
  run; the cost to a model with one run equals the insert-and-delete distance; results do not depend on the hash
  seed or on the written order of events at different instants.
- **Reconciliation with variants, in tests only:** the sequences equal those of the stored grouping.
- **Regression:** a pinned checksum, and deliberate breaks for the same-instant rule in both directions, leaving a
  repetition, interleaving, the rule among optimal alignments and each budget.

## 8. Risks and dependencies

| Risk | Effect | Response |
| --- | --- | --- |
| The truth is tuned to the engine | The exit criterion proves nothing | Models, generator and verdicts come first, from other agents; the engine's author does not see the verdicts' reasoning or the reference |
| The generator change alters committed datasets | Their pinned checksums fail, and every test built on them | A separate random stream; a test that the clean datasets are byte-identical |
| A model with many parallel blocks | Slow checks, `not_checked` | Limits at import, budgets in the worker, both shown |
| Coarse clocks, and unfinished cases in a real log | Many cases undetermined, or "stopping early" | Correct; both are counted apart and said on the page (D5, D7) |
| Declared models only | A user without a model cannot use the page | The outline and three examples; a graph or a miner as a later phase (D2) |
| Two implementations of the sequence rule | They drift | The reconciliation test (D9) |
| Memory and time at the event limit are not measured | A killed worker | Measure before fixing the limit |
| Storage: a row per case and per deviation, no retention | Growth (TB-06) | D13 |
| New read paths without rate limits (RB-8) | Load in a public demo | Bounded pages; heavy work only in the worker |
| One gate at a time, 7 to 8 minutes (TB-27); one intermittent failure without a name (TB-28) | Agents wait; a gate may fail without a defect | Section 9. The failing test's name is recorded if it returns; no retry to make it pass |
| No CI since the billing lock (EX-1) | Only local evidence | As in Phase 05 |

**Dependencies:** none new in Python or JavaScript. No change to Event Log Management, discovery, analytics or
variants. TB-17, TB-22, TB-25 and TB-29 stay open and unchanged. The framework stays frozen.

## 9. Preliminary execution plan

It becomes the plan and task specs at G1. Routes come from `scripts/agent_routing.py`, per task.

| # | Task | Role | Needs |
| --- | --- | --- | --- |
| T1 | Plan, task specs, ADR-0044 to ADR-0046 (0047 with D4), glossary, dataset strategy, module map; **owner gate G1** | architect | G0 |
| T2 | Hand-calculated fixtures: models, events and expected values, committed first | qa-engineer | G1 |
| T3 | The three block models; deviation operators and labels in the generator; the three noisy datasets | engineer (not the engine's author) | G1 |
| T4 | A hand verdict for every changed case of the three noisy logs | qa-engineer | T3 |
| T5 | The independent reference | qa-engineer | T2 |
| T6 | The model format (validation, canonical form, identity) and the engine: alignment, statuses, fitness, invariants | engineer | T2 |
| T7 | Migrations 1 and 2, model import, the job as a fifth leased type with the parity test, results, lists, API, contracts | engineer | T6 |
| T8 | The exit test on the three scenarios, the benchmark; **limits reported to the owner** | qa-engineer | T4, T5, T7 |
| T9 | Interface: models, request, result, sequences, activities, cases, deviations; end-to-end suite | engineer, Unslop | T7 |
| T10 | Optional (D4): precision: engine, migration 3, API, page | engineer | T8 |
| T11 | Threat model B12, module map, operations notes | architect | T8 |
| T12 | QA: reconciliation, deliberate breaks, accessibility | qa-engineer | T9, T10 |
| T13 | Security audit of the import and the new paths; independent review of the whole branch | security-auditor, independent-reviewer | T11, T12 |
| T14 | Fix round, acceptance report, map refresh, final gates (G2) | architect, coordinator | T13 |

- **T5 and T6 run in parallel without seeing each other's code.** T4 is written without the engine, and T6 without
  the verdicts.
- **Serial:** the migrations; the generated contracts (T7, then T10); the ADR index; the codebase map.
- **One gate at a time** (TB-27): each `make check` takes 7 to 8 minutes, so tasks are few and large, and T2 to T6
  overlap only where they need no API gate at the same moment. No change to the gates is proposed.
- Nothing is built on a limit before T8 has measured it. T10 can be left out without changing T1 to T9.
- New datasets and fixtures are scanned for secrets before they are merged.

## 10. Decisions requiring owner approval

| # | Decision | Recommendation |
| --- | --- | --- |
| **D1** | What a reference model is | A declared block model: sequence, choice, parallel, repetition, optional. No Petri net. Alternative: the stored graph, which cannot see 444 of 791 skipped steps in onboarding |
| **D2** | "Discovered models" in the roadmap | Not in this phase: no stored graph as a reference and no new discovery algorithm. The roadmap's sentence is reworded at G1. Alternative: add the graph as a second kind of model, with its own trace definition (every event under the model's projection) |
| **D3** | Techniques | Alignments decide and explain; two fitness figures; deviations per case. **Token-based replay is left out**, and the roadmap says so. Alternative: build it on a Petri net form of the model, as a second and weaker figure |
| **D4** | Precision | In the phase, delivered last (T10), and it can be dropped without touching the rest. Smaller option: postpone it |
| **D5** | Same-instant steps | The written order for the sequence and its deviations; "deviating" only when no order fits; "undetermined" when only another order fits |
| **D6** | A case that fits as written but not in every order | Conforming, counted as order-sensitive on every result. Alternative: undetermined, which would take 30 of the 100 clean ITSM cases. Both are stored, so the choice is wording |
| **D7** | A case that stops early | Deviating, marked and counted apart, because the log cannot say that it is unfinished. Alternative: a status of its own, which a skipped last step would also get |
| **D8** | Imported models | Pulse's own JSON, format version 1, in the request body, with limits on bytes, blocks and depth; local mode only. No PNML or BPMN |
| **D9** | Ownership and dependencies | Conformance owns the reference models and depends on Event Log Management only. It builds sequences itself by ADR-0039, with a test against the variant grouping. The module map's sentence is corrected |
| **D10** | TB-29, transfer objects | Decide the rule now: conformance never receives discovery's ORM rows or engine types. With D2 it reads nothing from discovery in this phase, so nothing is copied. Changing what analytics receives stays TB-29, its own task, not part of Phase 06 |
| **D11** | Ground truth | New noisy datasets beside the clean ones; truth is a hand verdict on each changed case; changes that stay allowed and same-instant swaps are not deviations; rules on data and time are out. The dataset strategy is corrected |
| **D12** | Tables and limits to begin with | Seven tables in two additive migrations, one more with D4. 1,000,000 events; budgets and model limits proposed at G1 and confirmed by T8. A budget states its scope instead of refusing |
| **D13** | Demo and storage | Demo visitors read prepared models and results and cannot import or check. Results accumulate until their dataset is deleted; retention stays with TB-06 |
| **D14** | Gates | The plan and the ADRs approved together at G1. An owner check after the benchmark (T8). TB-27 is planned around, not changed |

**The smallest phase that still meets the exit criterion** is D1, D5, D8, D9, D11 and D12 with T1 to T9 and T11 to
T14: declared models, the three noisy logs with their truth, alignments with the same-instant rule, stored results,
and pages in tables. Precision (D4), the stored graph (D2) and token-based replay (D3) are not needed for it.

**If G0 is approved,** the next step is G1: the plan, the task specs and the proposed ADRs, for another approval.
Implementation starts only after that.
