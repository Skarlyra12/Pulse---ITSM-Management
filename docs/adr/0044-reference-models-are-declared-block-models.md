# ADR-0044: A reference model is a declared block model, imported as Pulse's own JSON document

- Status: Proposed
- Date: 2026-12-24

## Context

Conformance checking compares a log with a model that says what is allowed. Pulse stores one kind of model, the
directly-follows graph, and ADR-0018 says what it cannot tell: choice, parallel work and repetition look the same.
Measured for the G0 brief on the committed onboarding log, the scenario's graph accepts 444 of 791 single skipped
steps that leave the scenario's process ([G0 measurements](../engineering/ai-engineering/phase-06/evidence/g0-measurements.txt)).

The owner decided at G0 (2026-12-24, [record](../engineering/ai-engineering/phase-06/g0-decision.md)): a reference
model is a declared block model and no Petri net (D1); models discovered from a log stay outside Phase 06 (D2); a
model arrives as Pulse's own JSON, in local mode only (D8); the conformance module owns its models and depends on
Event Log Management only (D9).

A model is a new kind of input. Until now the only import was an event log (threat model, B5).

## Decision

### Blocks and runs

A reference model is one **block**. A block has **runs**: the sequences of activity names it allows.

| Block | Its runs |
| --- | --- |
| `activity` *a* | The one sequence that holds *a* once |
| `sequence` of blocks *b1 … bn* | A run of *b1*, then a run of *b2*, and so on to *bn* |
| `choice` of blocks | A run of exactly one of them |
| `parallel` blocks | One run of each, their steps interleaved in any way that keeps the order inside each run |
| `repeat` of a block *b* | One or more runs of *b*, one after another |
| `optional` block *b* | A run of *b*, or the empty sequence |

An activity may appear in several blocks. Names are compared exactly, as ADR-0039 compares them: no trimming, no
case folding and no Unicode normalisation.

A sequence is a **beginning** of a run when some sequence, possibly empty, completes it to a run.

### States

Two beginnings are in the same **state** when exactly the same sequences complete them to a run. The model's states
are the states of all its beginnings, the empty beginning included; a state **may end** when the empty sequence
completes it. There are finitely many. This is the textbook minimal deterministic automaton of the runs, without its
dead state. It is defined on the runs, not on a construction, so two implementations count the same states.

The **shortest run** of a model is the least number of steps of any of its runs.

The three scenarios, written as documents, have 9, 8 and 21 states and shortest runs of 5, 3 and 8 steps
([G1 measurements](../engineering/ai-engineering/phase-06/evidence/g1-measurements.txt), section 1).

### The document

```json
{"format": "pulse-process-model", "version": 1, "name": "Incident management",
 "model": {"sequence": [
   {"activity": "Register incident"}, {"activity": "Categorise"}, {"activity": "Assign to group"},
   {"optional": {"repeat": {"activity": "Reassign"}}}, {"optional": {"activity": "Escalate"}},
   {"activity": "Resolve"},
   {"optional": {"sequence": [{"activity": "Reopen"}, {"activity": "Resolve"}]}},
   {"activity": "Close"}]}}
```

- The top level is an object with exactly the members `format`, `version`, `name` and `model`.
- A block is an object with exactly one member: `activity` (a string), `sequence`, `choice` or `parallel` (an array
  of blocks), `repeat` or `optional` (a block).
- `name` is a label for people. It is not part of the model.

### What the import refuses

The checks run in this order, and the first rule that fails is the answer. The answer names the rule, the limit or a
count, and a position in the document. It never repeats a name or any other submitted value (ADR-0009).

| # | Rule | Refused when |
| --- | --- | --- |
| 1 | `too_large` | The body is longer than `PULSE_REFERENCE_MODEL_MAX_BYTES` (262,144). Checked before parsing |
| 2 | `not_json` | The body is not UTF-8, is not one JSON value, or nests so deeply that the parser gives up. That last case is a refusal, never a server error (TB-18) |
| 3 | `duplicate_member` | An object has two members of the same name |
| 4 | `wrong_shape` | The top level or a block does not have exactly the members above, or a value has another type. Numbers occur nowhere but in `version` |
| 5 | `unsupported_format` | `format` is not `pulse-process-model`, or `version` is not the whole number 1 (`1.0`, `true` and `"1"` are refused) |
| 6 | `invalid_name` | `name` has no character or more than 200; an activity has no character or more than `PULSE_MAX_FIELD_LENGTH` (4,096, the limit of an imported event); either holds a NUL or an unpaired surrogate, which ADR-0014 refuses in events |
| 7 | `too_many_blocks` | The model has more than `PULSE_REFERENCE_MODEL_MAX_BLOCKS` (1,000) blocks, activities included |
| 8 | `too_deep` | Blocks nest deeper than `PULSE_REFERENCE_MODEL_MAX_DEPTH` (32). An activity has depth 1 |
| 9 | `empty_block` | A `sequence`, `choice` or `parallel` has no block |
| 10 | `empty_repetition` | A `repeat` holds a block that has the empty run. It would repeat nothing without end. `{"optional": {"repeat": b}}` says what was meant |
| 11 | `too_many_states` | The model has more than `PULSE_REFERENCE_MODEL_MAX_STATES` (10,000) states |

Rules 9 and 10 give every accepted model at least one run and no deadlock. So an alignment (ADR-0045) always
exists, without a soundness check. A model may have the empty run.

**Rule 11 and the engine's construction.** Counting states means building them. The import builds at most four
times the limit before merging equal states; a model that needs more is refused under rule 11 as well. That second
threshold belongs to the engine's construction, not to the definition of a state. It can only refuse a model. It
never changes a result.

The import runs in the API, off the event loop, as the difference of two variants does. Every limit above has a
ceiling in the settings, and the values are initial ([budgets](../engineering/ai-engineering/phase-06/budgets.md)).

### Canonical form and identity

- The **canonical document** is the JSON object `{"format": …, "model": …, "version": 1}`, with keys sorted, no
  whitespace and UTF-8 without escapes, as ADR-0019 writes canonical JSON. The name is left out. Blocks stay as they
  were written: nothing is reordered, merged or simplified.
- The **model checksum** is the SHA-256 of the canonical document.
- The **model ID** is the UUIDv5 of the checksum in a fixed namespace of its own.
- Importing the same model again answers 200 with the stored model, **under the name it was first given**. Another
  name does not make another model.
- Two documents with the same runs but another arrangement of blocks are two models. Pulse does not decide whether
  two models allow the same runs.

Stored with a model: its ID, name, format version, canonical document, checksum, the SHA-256 of the bytes that were
submitted, and its counts (blocks, distinct activities, states, shortest run). A model is immutable (trigger).

### Ownership and deletion

`pulse.modules.conformance` owns the table `reference_model`. A model belongs to no dataset, so it is not a process
model of Process Discovery, and the module map's sentence "stored through Discovery's interface" is corrected. The
module depends on `event_logs.service` only. It never receives Discovery's ORM rows or engine types (D10).

A model can be deleted in local mode, and only while no result and no live job names it. A result leaves only with
its dataset (TB-06), so a model that was ever used stays until those datasets are deleted. The page says so.

### Threats and controls

This table is the proposed entry B12 of the threat model. Every control in it is planned and none exists yet, so it
stands here until the code is built; the entry in the threat model is then written as built, with its tests.

| STRIDE | Threat | Control |
| --- | --- | --- |
| D | A huge or deeply nested document | Rules 1, 2, 7 and 8, each before any work that grows with the document |
| D | A model whose states multiply: wide parallel blocks, or an activity that begins several parallel branches | Rule 11. Measured with the instrument of this record: 14 single activities in parallel have 16,384 states and are refused; 10 parallel branches that begin with the same activity have 6,144 and took 1.16 s to build in plain Python |
| D | A model that never ends a repetition | Rule 10 |
| T | A document that two readers understand differently | Rules 3 to 6: one strict shape, no duplicate members, no number but the version, names compared exactly |
| T | A model changed after a result was computed | Models are immutable, and a result holds the model's checksum (ADR-0046) |
| T | A model deleted while a check runs | Deletion is refused while a live job names the model; publication locks the model row (ADR-0046) |
| I | An error repeats an activity name | Rule, limit, count and position only. The check of unknown members does not repeat the member's name either (TB-19) |
| I | A model says what a business does | It stays on the local deployment, like the logs. The demo holds the three synthetic scenarios only |
| E | Demo visitors import or delete models | Both are writes, refused by the single write guard (ADR-0013) |
| T | Another site makes a browser import a model | The write guard refuses a state-changing request with a foreign `Origin` |

A model arrives in the request body, not as a staged file, so the path and staging threats of B5 do not apply.

## Alternatives considered

- **The stored directly-follows graph as the reference.** Nothing to import. Rejected by the measurement in the
  context, and because a graph checked against the log it came from fits by construction. A graph as a second kind
  of model is outside this phase (D2) and in no roadmap phase.
- **Petri nets as PNML, or BPMN 2.0 XML.** Standards. Rejected for this phase (D1): an XML parser on a new boundary,
  nets that can deadlock or grow without bound, and only a part of BPMN is block-structured.
- **A model discovered by an inductive miner.** A second discovery algorithm, with its own approval (roadmap,
  Phase 02).
- **A state count read off the document** (2 for an activity, sums for sequence and choice, the product for
  parallel blocks), instead of building the states. It needs no work at import. Rejected: it is not a bound. Of 2,886
  random models, 52 had more states than that count, up to 1.39 times (G1 measurements, section 2).
- **Counting the states as the engine builds them, without merging.** Simpler. Rejected: the count would depend on the
  construction. In 291 of the 2,886 random models, and in the ITSM and order-to-cash documents, the construction
  of the instrument reached more expressions than there are states.
- **Refusing a model in which an activity can be read in two places.** It would give every step one place in the
  model. Not needed: the states already bound the work, and no result names a place.
- **The name as part of the identity.** The same model under two names would then be two models with two sets of
  results. Rejected: a name is a label.
- **Refusing a model that has the empty run.** Not needed: a case without a step is never assessed (ADR-0045).

## Consequences

- A user needs a model before the page shows anything. The three scenario documents are the examples.
- A model drawn in another tool has to be rewritten by hand in this format.
- Process Discovery is unchanged. The edge from Conformance Checking to Process Discovery leaves the module map.
- A new format version needs a new record. The format has no probabilities and no durations; Phase 08 may need them.
- The states are built at import and again by each job. The benchmark confirms the time of an import at the limits.
