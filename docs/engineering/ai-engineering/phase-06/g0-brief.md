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
with injected deviations, because the committed ones contain none. The exit criterion is read as a verdict on each
changed case, which is an interpretation of the roadmap's words (D11). **Section 10 lists the fourteen decisions for
the owner.**

An independent review of the first version found it ready with corrections; this version has them. Its re-review
found this version ready for G0 and left small points, which are corrected here or given to ADR-0045 and ADR-0046.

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
| Deviation | One extra or missing move of the optimal alignment of a *deviating* case, taken in its written order. The same moves of an undetermined case are not deviations |
| Case status | `conforming`, `deviating`, `undetermined`, `not_checked` or `without_steps` (section 3) |
| Order-sensitive case | A conforming case that would not fit under another order of its same-instant steps |
| Stops early | A deviating case whose sequence, as written, is the beginning of a run |
| Assessed cases | The conforming and the deviating cases. Both fitness figures are over them only (section 3) |
| Case fitness | Conforming cases divided by the assessed cases |
| Alignment fitness | Of a sequence: one minus its cost, divided by its steps plus the shortest run of the model, which is the cost of the worst possible alignment. Of a log: one minus the sum of the costs, divided by the sum of the worst costs, case by case |
| Precision (optional) | Of everything the model allows next after what conforming cases did, the part that some case did, each case counted once at each of its steps |

### Requirements

| # | Requirement |
| --- | --- |
| FR-1 | Import a reference model as a JSON document, validate it, and store its canonical form, with the SHA-256 of what was submitted, under an identity derived from its content. List models and show one as an indented outline |
| FR-2 | Check a dataset against a model in the worker, and store the result so that it opens again with the same numbers |
| FR-3 | Give every case exactly one status. The statuses add up to the dataset's cases |
| FR-4 | Never call a case deviating when an unrecorded same-instant order could explain it: it is *undetermined*. Count the order-sensitive cases beside the conforming ones |
| FR-5 | For every sequence that does not fit as written, store one optimal alignment with the sequence, and say in words which steps are extra and which are missing, and where. For a deviating case these are its deviations; for an undetermined case the page shows them as what the written order would need, never as deviations |
| FR-6 | Give case fitness and alignment fitness over the assessed cases, each with the whole numbers behind it, and beside it the cases left out and the cases whose figure follows the written order |
| FR-7 | Say for each activity how often it is extra and how often missing, and in how many cases. Only the deviations of deviating cases are counted; the activity's steps in the assessed cases are given beside them |
| FR-8 | Open every count of cases onto its cases (also the order-sensitive ones and those that stop early), every extra step onto its event, and every missing step onto the case and the two events between which the rule places it |
| FR-9 | Count what is not assessed, so that nothing disappears silently: cases without steps, events that are not steps, activities of the log that the model does not know, and activities of the model that the log never shows |
| FR-10 | When a budget ends the check of a case, say so: the case is *not checked*, never deviating. When it ends only the search for an alignment, the case keeps its status and its deviations are *not listed*. Both are counted |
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
| Lists, cursors, problem errors, polling page, scrolling tables | Reusable | TB-18 and TB-22 stay open. The new lists are bounded in rows and time, not in bytes, so they join the scope of TB-22 |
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
2. The roadmap names token-based replay. It is defined on Petri nets, and the roadmap's Phase 02 puts Petri nets,
   as discovery algorithms, behind their own architectural approval. This G0 could give it; it is not asked for.
3. The order inside one instant is "a deterministic convention, not a claim about causal order" (ADR-0014), but a
   replay is made of order (TB-17).
4. The module map stores an imported model "through Discovery's interface", but every model of discovery belongs to
   a dataset, and a declared model belongs to none.
5. The dataset strategy lists example deviations that no check of step order can see (a delay, a credit check
   skipped for a large amount) or that the scenarios' code does not contain (an approval before access).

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

A model is one JSON document in a format that Pulse defines (section 6). It is **block-structured**, so it cannot
deadlock, and it always has a run because the import refuses a block without parts. That is what makes an alignment
well defined without a soundness check. The import also refuses a repetition whose block may be empty, which would
repeat without end; it can be written as an optional repetition. The engine reads the model as a set of states
("what may come next"), built on demand. No Petri net is built, stored or shown. The three scenarios fit this
form, with 9, 8 and 21 states (measured); section 6 shows the ITSM model as a document.

### One computation

1. Read the events in a `REPEATABLE READ` snapshot and build each case's sequence by ADR-0039.
2. Group equal sequences, and equal forms (ADR-0039) of the cases that have same-instant steps.
3. **Status:** check once per sequence whether it fits as written, and once per form whether any order fits (below).
4. **Explanation:** for each sequence that does not fit as written, search one optimal alignment. It never decides
   a status.
5. Store, for every deviating case, one row per extra or missing step, with the event it concerns.
6. Check the invariants and publish in one transaction that holds the dataset and the model against deletion.

**Invariants, checked before publishing:** the statuses add up to the dataset's cases; steps plus other events are
the dataset's events; a sequence that fits as written has no stored alignment, and no stored alignment has cost 0;
every stored alignment is valid, that is its model side is a run and its log side is the sequence; a deviating
case whose alignment was found has as many deviation rows as its cost; every extra step names an event of that
case and activity.

### Order inside one instant (TB-17)

**Recommended: keep the written order for the sequence and its alignment, and let the status depend on every
order.**

| Status | When |
| --- | --- |
| `conforming` | The sequence fits as written. It is also marked *order-sensitive* when some other order of its same-instant steps would not fit |
| `deviating` | **No** order of its same-instant steps fits |
| `undetermined` | It does not fit as written, but another order of the same events fits |
| `not_checked` | It does not fit as written, and a budget ended the check of its orders |
| `without_steps` | The case has no completed activity, so it has no sequence |

- The sequence is the one of the variant explorer, so both pages agree.
- "Deviating" never depends on the written order, also when a budget is reached: the orders are checked on the
  case's form, activity by activity in a fixed order. That is the claim of the exit criterion.
- A case that fits as written stays `conforming` when the budget ends the check of its other orders; whether it is
  order-sensitive is then *not checked*, and counted.
- Everything else about a case with same-instant steps follows the written order: its deviations and their
  number, whether it stops early, and so its part in alignment fitness. The page says so on such a case.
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
order share an instant (3 and 8 ITSM cases). The price is in the same table: with dates only, 347 of 991, 377 of
1,129 and 167 of 1,183 real changes can no longer be told from an unrecorded order. That is correct, and said.

**What the rule does not do.** Three and eight changed ITSM cases read as conforming, because the order in which
they were written happens to fit. They are order-sensitive, and counted as such. And even at full precision, 30
changed ITSM cases are undetermined: incidents created by monitoring register and categorise in the same second, so
a swap of those two steps cannot be seen. TB-17 stays open for the outputs of ADR-0018 and ADR-0029.

### What a listed deviation is, and the two fitness figures

**The cost is a fact; the steps named are a convention**, as the order inside an instant is in ADR-0014. Several
alignments can be equally short: the ITSM sequence that ends "Resolve, Resolve, Close" costs 1 in three ways (the
first Resolve is extra, the second is, or a Reopen is missing between them). And a missing step can have several
places: an onboarding case without "Prepare workplace" costs 1, and the step fits at five places (both worked
by hand in the independent review; the committed script gives the costs only). One fixed rule (ADR-0045) chooses. It decides the words on the page, the event a deviation links
to, and the counts per activity (FR-7). Every list of deviations says that another can be equally short.

**Fitness.** Both figures are over the assessed cases. Undetermined and not checked cases are in neither numerator
nor denominator; a deviating case whose alignment was not found is left out of alignment fitness only. All are
counted beside the figure. For a log, alignment fitness is a ratio of sums, not a mean of ratios. **Both figures follow the written order**: case fitness
through D6, and alignment fitness because the cost of a deviating case with same-instant steps is the cost as
written. An ITSM case with Register and Categorise at one instant and no Close costs 1 written one way (fitness
8 of 9) and 3 written the other (6 of 9). The number of such cases is shown with the figure.

### Lifecycle, unknown activities, unfinished cases

- **Steps only.** A start event is not a step (ADR-0039), so it is neither extra nor missing. It is counted.
- **An activity the model does not know** is always an extra step. The result lists these activities.
- **A case that stops early** is a deviating case whose sequence, as written, is the beginning of a run. The log
  cannot say whether it is unfinished or deviating, so it is counted apart (D7). The mark is defined on the
  sequence, not on the deviations: the shortest explanation is not always "the rest is missing" (after A, B where
  the model continues B, C, D, E or else F, it is "B extra, F missing"). It follows the written order.

### Complexity and memory

N events, C cases, V distinct sequences, L steps of one sequence, M states of the model, A activities.

| Part | Time | Bound |
| --- | --- | --- |
| Read, sort, group | O(N log N), O(N) memory | Event limit, 1,000,000 to begin with |
| Fit as written | L steps, each against the states reached | The model's limits. They do not bound it alone: an activity that begins several parallel branches multiplies the states reached. ADR-0046 gives this check a budget too (then `not_checked` also covers it) or bounds such repetition at import |
| Orders of one instant | The product of (count + 1) over its activities, times M | A budget per form; beyond it, the rule above |
| One alignment | At most (L + 1) × M search states, each with at most A + 2 moves | A budget per sequence; beyond it, deviations *not listed* |
| All checks and alignments | One per form, one per sequence that does not fit | **A total per result for each of the two**, used in a fixed order (most cases first), as ADR-0041's limit is a total |
| Stored result | C case rows, V sequence rows with their alignments, one row per deviation of a deviating case | Grows with the log |

All four budgets are part of a result's identity, and the result says which were reached. M is the product of the
sizes of parallel blocks: twenty single activities in parallel have 2²⁰ states (reasoned, not measured). That is
why a model has size limits and a search has a budget. On the three scenarios the search is small: 565, 393 and
2,457 distinct changed sequences were aligned with at most 44, 39 and 79 search states each, in 0.01, 0.01 and
0.08 s in plain Python (the instrument of this brief, one run, not the engine).

### User interface (tables and text; no drawing)

- **Models:** a list, an import form (paste or choose a JSON file), and the model as an indented outline.
  **Request and progress** from the dataset page, as for variants.
- **Result:** a summary in words (conforming, of which order-sensitive; deviating, of which stops early;
  undetermined; not checked; without steps), both fitness figures with their whole numbers, then the sequences
  that do not fit, most cases first, each with its deviations in words ("missing: Categorise, after Register
  incident"; "extra: Resolve"). Never by colour alone.
- **Activities:** extra and missing, per activity. **Cases** by status, mark, sequence or activity; a case's
  deviations link to its events.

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
measured; that two changes can pass a graph in ITSM (a second reopening follows only allowed pairs) is reasoned.

### B. Techniques

| Technique | On a block model | Needed for the exit criterion | Opens onto |
| --- | --- | --- | --- |
| **Fit check** | Is the sequence a run: exact | **Yes.** It is the flag | Cases |
| **Check of all same-instant orders** | Section 3 | **Yes**, for "exactly": ITSM has 30 such cases | Cases |
| **Alignment** | Least number of extra and missing steps: exact | Not for the flag. Yes for "deviations per case", and to explain a flag (ADR-0012, rule 4) | Extra: the event. Missing: the case and the two events between which the rule places it |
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
| **Written order for the sequence; status over all orders (recommended)** | Agrees with the variant explorer. No clean case is called deviating in any measured row. ADR-0041 does the same for a common variant that order alone could explain: it stays common and is marked unsure | A conforming case can depend on the written order; it is counted, not hidden |
| Status over all orders, and "conforming" only when every order fits | The status never follows the written order, which is what ADR-0038 decided for the completeness status of analytics | 30 of 100 clean ITSM cases would be undetermined at full precision, all 100 by the hour, and 82 of 100 order-to-cash cases by the hour (measured) |
| Replay in written order, without a word | Simplest | Calls clean cases deviating: 3 and 8 in the measured ITSM rows |
| Steps of one instant as one unordered step | Claims nothing | Disagrees with the variant explorer and the map; a new sequence definition |

The four outcomes behind the first two options are stored either way, so a later change needs no new computation.
It is still more than wording (D6): the second option takes the order-sensitive cases out of the assessed cases, so
case fitness on the clean ITSM log reads 70 of 70 with 30 left out, instead of 100 of 100 with 30 marked.

### D. Where sequences come from

| Option | For | Against |
| --- | --- | --- |
| **Conformance builds them itself, by ADR-0039 (recommended)** | No new dependency between modules; one job | A second implementation of the same rule. A test reconciles it with the stored variant grouping |
| Read the stored variant grouping, or move the rule into shared code | One implementation | The first changes "nothing depends on variants" in the accepted ADR-0040 and needs a grouping first; the second changes a working module for a second caller |

## 5. Required ADRs

Written for G1 and approved there. Nothing is implemented before that.

| Proposed | Decides |
| --- | --- |
| ADR-0044 Reference models | The block model, its JSON format and version, canonical form and identity, limits and validation, who owns it, and what is left out (graphs, Petri nets, PNML, BPMN, discovery) |
| ADR-0045 Conformance semantics | Sequence, fit, alignment, cost and the rule among optimal alignments, the statuses and the same-instant rule, cases that stop early, fitness (also when no case is assessed), what is counted but not assessed; that the check of the orders never looks at the written order |
| ADR-0046 Conformance results | Identity, versions, storage, the job, budgets and their scope, invariants, provenance of a deviation |
| ADR-0047 Precision (only with D4) | Definition, denominators, what is listed |

No accepted ADR changes. Three differences have to be said in the new records. A missing step has no event of its
own, so it is traced to its case and its neighbours (ADR-0012, rule 2). A budget states its scope instead of
refusing the whole result, as in ADR-0041 and unlike ADR-0022 and ADR-0023. And the module map's sentence about
imported models is corrected (D9). Three texts are reworded at G1, for the owner's approval there: the roadmap's
sentence for Phase 06 (D2, D3), its exit criterion, and the dataset strategy's "must flag exactly the cases in
`deviations.csv`" (both D11). The ground-truth rules go into the dataset strategy, not an ADR.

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
| | `conformance_activity` | The names behind the numbers; per activity its steps in the assessed cases, its extra and missing deviations and their cases; whether the model knows it |
| | `conformance_sequence` | Number, steps as whole numbers, cases per status, whether it fits as written; if not, its cost and **its alignment, move by move** (kind and activity), or the mark that a budget ended the search |
| | `conformance_case` | Case, its sequence, status, order-sensitive (yes, no, not checked), stops early; indexed by status and by sequence |
| | `conformance_deviation` | One row per extra or missing step of a deviating case: place, kind, activity, the event of an extra step, the neighbouring events of a missing one. Events are named by source position (ADR-0014) |
| 3, only with D4 | One table | The unused possibilities, per state reached |

Rows are immutable (triggers). Results go with their dataset. An alignment is stored once, with its sequence, for
every sequence that does not fit as written, whatever the status of its cases. Deviation rows repeat it per case
only for deviating cases, to name their events: at most one row per step of such a case plus its missing steps.
Its real size is measured in the benchmark, not known today.

### Identity and versions

- **Model ID:** a UUIDv5 of the checksum of the canonical document (sorted keys, no whitespace, UTF-8, the name left
  out). Importing the same model twice gives the same model. So a second import under another name answers 200
  with the first name; G1 may put the name into the identity instead.
- **Cache key of a result:** dataset fingerprint, model checksum, algorithm `conformance`, `ALGORITHM_VERSION`,
  `RESULT_SCHEMA_VERSION` and the normalised configuration: step rule, same-instant rule, cost rule, and every
  budget that can change an outcome. A limit that only refuses is not part of it (ADR-0040).
- **Checksum:** content only, so one log imported as CSV, JSON and XES gives one checksum. It names an event by its
  source position, as ADR-0030 does, and never by its ID: an event's ID contains its dataset's (ADR-0014), and
  ADR-0030 records that such a checksum gave three values for one log. Library versions are stored beside the result.
- A result names the model's format version and the algorithm version; an old result stays readable after either
  changes (ADR-0030).

### API (paths under `/api/v1`; generated contracts change)

| Method and path | Returns |
| --- | --- |
| `POST /reference-models` | 201 and the model, or 200 if the same content exists |
| `GET /reference-models`, `GET /reference-models/{id}` | The paged list; one model with its document and counts |
| `DELETE /reference-models/{id}` | Local mode only; refused while a result or a live job names the model |
| `POST /datasets/{id}/conformance` | 202 and a job, or 200 if the result exists |
| `GET /conformance-jobs/{id}` | Status, timings, result |
| `GET /datasets/{id}/conformance` | Results, newest first, paged |
| `GET /conformance-results/{id}` | Identity, configuration, totals, fitness, scope, what is not assessed |
| `GET /conformance-results/{id}/sequences?fits=` | Distinct sequences with cases and cost; paged |
| `GET /conformance-results/{id}/sequences/{number}` | One sequence, its cases per status and, if it does not fit as written, its stored alignment; moves are paged |
| `GET /conformance-results/{id}/activities` | Per activity: steps, extra, missing; paged |
| `GET /conformance-results/{id}/cases?status=&order_sensitive=&stops_early=&sequence=&activity=&kind=` | The cases behind any count; `kind` is `extra` or `missing` and reads the deviation rows; paged |
| `GET /conformance-results/{id}/deviations?case_id=` | The deviations of one deviating case, with their events; paged |

Errors follow ADR-0009 and never repeat a submitted value: a refused model gets the rule it broke, a count and a
position in the document, never a name. Lists use the range and surrogate checks of the variant lists (TB-18) and
run under `PULSE_PROVENANCE_TIMEOUT_MS`. Pages are bounded in rows, and lists send the first 30 steps of a
sequence, as the variant lists do; nothing here bounds a page in bytes (TB-22).

### Settings (initial values are proposals; none is measured yet)

`PULSE_CONFORMANCE_MAX_EVENTS` (1,000,000, as for variants), `PULSE_CONFORMANCE_LEASE_SECONDS`,
`PULSE_CONFORMANCE_MAX_ATTEMPTS`, `PULSE_CONFORMANCE_MAX_SEARCH_STATES` (per sequence) and
`PULSE_CONFORMANCE_MAX_ORDER_STATES` (per form), each with a second setting for the total of a result and a
ceiling, and `PULSE_REFERENCE_MODEL_MAX_BYTES`, `PULSE_REFERENCE_MODEL_MAX_BLOCKS` and `PULSE_REFERENCE_MODEL_MAX_DEPTH`.

### Imported models: a new trust boundary (a proposed entry B12 of the threat model)

The XES import needed a hardened XML parser, streaming, a staged file and a worker (B5). A model needs less:

| Threat | Control |
| --- | --- |
| A huge or deeply nested document | A byte limit below the API's request limit, enforced before parsing; limits on blocks and depth; a `RecursionError` of the JSON parser answered as a refusal, not a 500 (the lesson of TB-18) |
| A model whose states explode (wide parallel blocks, nested repetitions) | Nothing heavy at import. In the worker: budgets per form and per sequence and a total of each for the whole job, stated scope beyond them, and the lease renewed during the search, with a test (the lesson of TB-25) |
| A document that two readers understand differently, or a model without a run | A strict schema; duplicate keys refused; unknown members refused without repeating their name (TB-19); no number but the format version; a block without parts and a repetition of a block that may be empty refused; NUL and lone surrogates refused, as ADR-0014 refuses them in events |
| A model changed or deleted after or during a check | Models are immutable; a result holds the model's checksum; a deletion is refused while a result or a live job names the model, and the publishing transaction locks the model as it locks the dataset. A job that finds no model fails with a stable code |
| An error or a failed job repeats an activity name | Rules, counts and positions only; a fixed failure text |
| A deviation read as a fact where the log is silent, or where it is one of several explanations | `undetermined`, order-sensitive and stops early are counted on the page; every list of deviations says that another can be equally short |
| A wrong result from an engine defect | Invariants, the validity check of every alignment, an independent reference, hand-calculated fixtures |
| Demo visitors import models or start checks | Every `POST` and `DELETE` is a write, refused by the single write guard (ADR-0013). The demo reads prepared models and results; seeding them is Phase 10 |
| Results fill the disk | One result per dataset, model and configuration; no retention (TB-06). RB-8 gains the new paths |

A model arrives in the request body, not as a staged file, so the path and staging threats of B5 do not apply. It
holds activity names, which can say what a business does, and it stays on the local deployment. It can be deleted
only once no result names it, and a result leaves only with its dataset (TB-06); the model's page says so.

## 7. Acceptance criteria and test strategy

### Ground truth: what "exactly equal" requires

**This section interprets the roadmap.** Its criterion compares the flagged cases with "the injected-deviation
ground truth", and the dataset strategy with every case the generator changed. The proposal compares them with a
verdict on what each change left behind, in three classes. That is a narrower reading: D11 asks for it and gives
the literal alternative.

Today there is nothing to compare with (section 2). The phase adds, **before the engine and by other agents**:

1. **The three block models,** written by hand from the scenarios' code, committed as files.
2. **Deviation operators in the generator** (skip, swap, repeat, insert), with their own random stream, so that the
   committed datasets stay byte-identical (`apps/api/tests/unit/test_synthetic.py` pins them). The generator labels
   what it did: case, operator, position, activities. An operator acts on a whole execution, start event included.
3. **Three new noisy datasets,** complete cases only, beside the clean ones.
4. **A verdict per changed case, written by hand** from the model's text: deviating, still allowed, or
   undetermined. With about 100 cases a scenario, every changed case can be read.

"Exactly" then depends on four definitions. The first two are measured above:

| Question | Rule | Evidence |
| --- | --- | --- |
| A change leaves an allowed sequence | It is not a deviation. Truth is the verdict on the resulting case, not the operator | 311 of 703 swaps in onboarding, and 41 of 571 skips in ITSM, stay allowed |
| A change that an unrecorded order could explain | Undetermined, in the truth and in the result | 30 such swaps in ITSM |
| Several changes in one case | One verdict on the result; they can cancel | Reasoned |
| Rules on data or time | Not deviations in this phase; the truth does not list them | A skipped credit check is a run of the model |

The noisy logs must hold each kind at least once in every scenario where it can occur, and the ITSM log a
same-instant case that is conforming, one that is undetermined and one that is deviating.

### Functional

| # | Criterion | Evidence |
| --- | --- | --- |
| AC-1 | **The roadmap's criterion, as D11 reads it.** In each of the three noisy logs: every case with a generator label has a hand verdict; the `deviating` cases are exactly those the verdicts call deviating, and the `undetermined` cases exactly those called undetermined; every "still allowed" case and every case without a label is `conforming`; no case is `not_checked` and no deviation is left unlisted | Three literal tests, set against set |
| AC-2 | Every hand-calculated fixture agrees with the engine on statuses, costs and the listed deviations, and with the reference on statuses and costs. The reference also confirms that each listed alignment is valid and has the cost the reference found | Expected values committed before the engine |
| AC-3 | Two computations give one checksum, also from CSV, JSON and XES | Integration test |
| AC-4 | Rewriting the same-instant order of a log never changes which cases are deviating, also under a budget small enough to be reached | Fixture, and a property test against every permutation |
| AC-5 | Every displayed number of cases equals the rows of its list, and every deviation names an event of its case | Reconciliation test over all pages |
| AC-6 | A stored result opens with the same numbers after a newer algorithm version exists | Integration test |
| AC-7 | Each refusal of a model names its rule and never a submitted value; each limit and budget behaves as written, at and above it | Tests per rule |
| AC-8 | The clean logs: all 300 cases conform; the 30 ITSM cases are order-sensitive. (Under D6's alternative: 270 conform and 30 are undetermined, and AC-1's unlabelled cases split the same way) | Test on the committed datasets |

### Non-functional

**Targets to confirm in the first benchmark,** for ITSM with 1,000,000 events and injected deviations: a check in
6 s end to end, a peak of 1.0 GiB for an attempt, and 100 ms for the first page of every list. They start from the
grouping of Phase 05, which reads the same events ([benchmark](../../../benchmarks/phase-05-variants.md): 2.70 s and
631.3 MiB for that log, with 33 distinct sequences). A miss is reported to the owner, not tuned away. Nothing
measured supports a target for a log in which most cases differ, a wide parallel model or dates only.

### Accessibility and end to end

- WCAG 2.2 A and AA rules with axe on every state, at 1440, 390 and 320 CSS pixels: automated evidence, not a claim
  of conformance (RB-9). Everything works with the keyboard; tables use the shared scrolling wrapper (TB-20).
- One path: import a model, request a check, read the result, open a deviating case and its event. States: no
  model, refused model, running, undetermined, not checked, failed load, deleted dataset, a job whose model is
  gone, read-only demo. The suite runs when each interface change is merged.

### Test strategy

- **Hand-calculated fixtures:** each kind of block; an activity in two places; unknown activities; extra and
  missing steps at the start, inside and at the end; a case that stops early; lifecycle events that are not steps;
  a case without steps; same-instant steps with each of the four outcomes; a budget that is reached.
- **Independent reference:** standard library only, from the ADR text, written without seeing the engine. It lists
  the runs of a model up to a length, takes the least number of insertions and deletions as the cost, and tries
  every order of every instant. It gives statuses and costs; the rule among equal alignments is pinned by fixtures.
- **Property tests:** cost 0 exactly when the sequence is a run; the cost never exceeds the steps plus the shortest
  run; the cost to a model with one run equals the insert-and-delete distance; results do not depend on the hash
  seed or on the written order of events at different instants. In tests only, the sequences are reconciled with
  those of the stored variant grouping.
- **Regression:** a pinned checksum, and deliberate breaks for the same-instant rule in both directions, leaving a
  repetition, interleaving, the rule among optimal alignments and each budget.

## 8. Risks and dependencies

| Risk | Effect | Response |
| --- | --- | --- |
| The truth is tuned to the engine | The exit criterion proves nothing | Models, generator and verdicts come first, from other agents; the rules of section 9 keep the verdicts and the reference out of the engine's branch |
| The generator change alters committed datasets | Their pinned checksums fail, and every test built on them | A separate random stream; a test that the clean datasets are byte-identical |
| A model with many parallel blocks | Slow checks, `not_checked` | Limits at import, budgets in the worker, both shown |
| Coarse clocks, and unfinished cases in a real log | Many cases undetermined, or "stopping early" | Correct; both are counted apart and said on the page (D5, D7) |
| Declared models only | A user without a model cannot use the page | The outline and three examples. A graph or a miner as a source of models is in no roadmap phase; it would be a backlog entry (D2) |
| Memory and time at the event limit are not measured | A killed worker | Measure before fixing the limit |
| Storage without retention (TB-06); new read paths without rate limits (RB-8) or a bound in bytes (TB-22) | Growth; load and large answers in a public demo | D13; bounded pages; heavy work only in the worker |
| One gate at a time, 7 to 8 minutes (TB-27); one intermittent failure without a name (TB-28) | Agents wait; a gate may fail without a defect | Section 9. The failing test's name is recorded if it returns; no retry to make it pass |
| No CI since the billing lock (EX-1) | Only local evidence | As in Phase 05 |

**Dependencies:** none new in Python or JavaScript. No change to Event Log Management, discovery, analytics or
variants. TB-17, TB-25 and TB-29 stay open and unchanged; TB-22 stays open and gains the new lists. The framework stays frozen.

## 9. Preliminary execution plan

It becomes the plan and task specs at G1. Routes come from `scripts/agent_routing.py`, per task.

| # | Task | Role | Needs |
| --- | --- | --- | --- |
| T1 | Plan, task specs, ADR-0044 to ADR-0046 (0047 with D4) and the proposed threat-model entry B12. The texts the decisions change: the roadmap (Phase 06 sentence and exit criterion), the dataset strategy, the glossary (token-based replay and the token-based fitness formula) and the module map (the edge from conformance to discovery, and the conformance entry). **Owner gate G1** | architect | G0 |
| T2 | Hand-calculated fixtures: models, events and expected values, committed first | qa-engineer | G1 |
| T3 | The three block models; deviation operators and labels in the generator; the three noisy datasets | engineer (not the engine's author) | G1 |
| T4 | A hand verdict for every changed case of the three noisy logs | qa-engineer | T3 |
| T5 | The independent reference | qa-engineer (not the author of T4) | T2 |
| T6a | The model format: validation, canonical form, identity | engineer | T2 |
| T6b | The engine: fit and order checks, alignment, fitness, invariants | engineer | T6a |
| T7a | Migration 1 and the model import, with its refusals | engineer | T6a |
| T7b | Migration 2, the job as a fifth leased type with the parity test, results, lists, API, contracts | engineer | T6b, T7a |
| T8 | The exit test on the three scenarios, the benchmark; **limits reported to the owner** | qa-engineer | T4, T5, T7b |
| T9 | Interface: models, request, result, sequences, activities, cases, deviations; end-to-end suite | engineer, Unslop | T7b |
| T10 | Optional (D4): precision: engine, migration 3, API, page | engineer | T8 |
| T11 | Threat model B12 as built, module map, operations notes | architect | T8 |
| T12 | QA: reconciliation, deliberate breaks, accessibility | qa-engineer | T9, T10 |
| T13 | Security audit of the import and the new paths; independent review of the whole branch | security-auditor, independent-reviewer | T11, T12 |
| T14 | Fix round, acceptance report, map refresh, final gates (G2) | architect, coordinator | T13 |

- **Independence, by the existing means.** T4 and T5 live on their own branches and are merged into the phase
  branch only after T6b is delivered; the T6 specs do not list them as context. T5 and T6b never see each other's
  code. Tasks of one role are different sessions.
- **When a verdict, the reference and the engine disagree at T8,** nobody changes their own side to agree. The
  architect compares all three with the ADR text; if the text does not settle it, the owner decides.
- **Serial:** the migrations; the generated contracts (T7a, T7b, then T10); the ADR index; the codebase map.
- **One gate at a time** (TB-27), 7 to 8 minutes each, and no change to the gates is proposed. The plan has more
  to deliver than Phase 05's seventeen tasks did, so G1 may split T7b and T9 further.
- Nothing is built on a limit before T8 has measured it. T10 can be left out without changing T1 to T9. New
  datasets and fixtures are scanned for secrets before they are merged.

## 10. Decisions requiring owner approval

| # | Decision | Recommendation |
| --- | --- | --- |
| **D1** | What a reference model is | A declared block model: sequence, choice, parallel, repetition, optional. No Petri net. Alternative: the stored graph, which cannot see 444 of 791 skipped steps in onboarding |
| **D2** | "Discovered models" in the roadmap | Not in this phase: no stored graph as a reference and no new discovery algorithm. The roadmap's sentence is reworded at G1. Alternative: add the graph as a second kind of model, with its own trace definition (every event under the model's projection) |
| **D3** | Techniques | Fit checks decide a status; alignments explain it; two fitness figures; deviations per case. **Token-based replay is left out**, and the roadmap says so. Alternative: build it on a Petri net form of the model, as a second and weaker figure |
| **D4** | Precision | In the phase, delivered last (T10), and it can be dropped without touching the rest. Smaller option: postpone it |
| **D5** | Same-instant steps | The written order for the sequence and its deviations; "deviating" only when no order fits; "undetermined" when only another order fits |
| **D6** | A case that fits as written but not in every order | Conforming, counted as order-sensitive on every result, as ADR-0041 marks an unsure common variant. Alternative: undetermined. **It changes numbers, not only words:** case fitness of the clean ITSM log is 100 of 100 with 30 marked, or 70 of 70 with 30 left out, and AC-1 and AC-8 follow. Both outcomes are stored, so a later change needs no new computation |
| **D7** | A case that stops early | Deviating, marked and counted apart, because the log cannot say that it is unfinished. Alternative: a status of its own, which a skipped last step would also get |
| **D8** | Imported models | Pulse's own JSON, format version 1, in the request body, with limits on bytes, blocks and depth; local mode only. No PNML or BPMN |
| **D9** | Ownership and dependencies | Conformance owns the reference models and depends on Event Log Management only. It builds sequences itself by ADR-0039, with a test against the variant grouping. The module map's sentence is corrected. Alternative for ownership: discovery stores the models, as the module map says today; conformance then depends on discovery, and D10's rule applies to a new read |
| **D10** | TB-29, transfer objects | Decide the rule now: conformance never receives discovery's ORM rows or engine types. With D2 it reads nothing from discovery in this phase, so nothing is copied. Changing what analytics receives stays TB-29, its own task, not part of Phase 06 |
| **D11** | Ground truth, **and how the exit criterion is read** | New noisy datasets beside the clean ones; truth is a hand verdict on each changed case; changes that stay allowed and same-instant swaps are not deviations; rules on data and time are out. This narrows the roadmap's words, so its exit sentence and the dataset strategy's are reworded at G1. Alternative, literal: the generator injects only changes that leave the model, and never at a same-instant position, so its labels are the flags; "still allowed" and "undetermined" are then proven on fixtures only, and the noisy logs are less like noise |
| **D12** | Tables and limits to begin with | Seven tables in two additive migrations, one more with D4. 1,000,000 events; budgets and model limits proposed at G1 and confirmed by T8. A budget states its scope instead of refusing |
| **D13** | Demo and storage | Demo visitors read prepared models and results and cannot import or check. Results accumulate until their dataset is deleted; retention stays with TB-06 |
| **D14** | Gates | The plan and the ADRs approved together at G1. An owner check after the benchmark (T8). TB-27 is planned around, not changed |

**What the owner can leave out, for the v1.0 objective.** D10, D13 and D14 apply in every case.

1. **Needed for the exit criterion:** a model that can tell the cases apart and a way to bring it in (D1, D8, D9);
   the noisy logs and their truth (D11); the fit check and the check of all orders, with the statuses they give
   (D5, D6, D7); stored statuses per case, the job and a page (D12). Alignments are not needed for the flag.
2. **Named by the roadmap:** alignments, fitness and deviations per case, which the proposal delivers; precision
   (D4), so postponing it also departs from the roadmap's sentence; token-based replay (D3) and discovered models
   (D2), which the proposal leaves out, with the roadmap reworded.
3. **Optional, in no roadmap phase once D2 is approved:** a graph as a second kind of model, a miner, PNML or BPMN, a drawing of the
   model, deviations on the map. **Recommended:** list 1 with alignments, fitness, deviations, and precision last.

**If G0 is approved,** the next step is G1: the plan, the task specs and the proposed ADRs, for another approval.
Implementation starts only after that.
