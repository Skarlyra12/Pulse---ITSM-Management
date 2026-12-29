# ADR-0044: A reference model is a declared block model, imported as Pulse's own JSON document

- Status: Accepted (owner, G2 of Phase 06, 2026-12-28), with the amendment of 2026-12-25 on the size of one
  expression, which the owner confirmed in the same decision
- Date: 2026-12-24
- Approved by the owner at G1 (2026-12-24) as the basis of Phase 06; every point that this text puts to the owner
  at G1 was decided as recommended ([record](../engineering/ai-engineering/phase-06/g1-decision.md)). Where the
  text below says that a point is put to the owner at G2, the owner accepted it on 2026-12-28.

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

The three scenario models of the evidence script have 9, 8 and 21 states and shortest runs of 5, 3 and 8 steps
([G1 measurements](../engineering/ai-engineering/phase-06/evidence/g1-measurements.txt), section 1). Only the ITSM
one is written out in this record. The committed scenario documents are written in the phase (plan, T3) and are
checked against these numbers.

### The construction that the import's limit counts

The import has to bound the work of finding a model's states before it has found them. So this record fixes one
construction, and rule 11 below counts what *it* builds. That makes the limit a property of the document.

An **expression** is nothing (∅), the empty run (ε), an activity, a sequence *r*·*s*, a set of alternatives, a
repetition *r*\*, or a multiset of parallel parts. Whenever an expression is formed:

- in a sequence, ∅ on either side gives ∅, ε on either side is dropped, and (*r*·*s*)·*t* is written *r*·(*s*·*t*);
- alternatives are a set: nested sets are flattened, ∅ is dropped and equal alternatives count once; none left is ∅,
  and one left is that expression itself;
- parallel parts are a multiset, in no order: nested ones are flattened, a part ∅ gives ∅ and parts ε are dropped;
  none left is ε, and one left is that expression itself;
- the repetition of ∅ or of ε is ε.

A block becomes an expression: an activity is itself; a sequence, a choice and parallel blocks are the sequence, the
alternatives and the parallel parts of their blocks; `repeat` of *r* is *r*·*r*\*; `optional` *r* is the alternatives
ε and *r*. An expression **may be empty** when it is ε or a repetition, when both sides of a sequence may be, when
some alternative may be, or when every parallel part may be.

**Reading** an activity *a* from an expression gives: from ∅ and ε, ∅; from an activity, ε if it is *a* and ∅
otherwise; from *r*·*s*, (*r* after *a*)·*s*, and also *s* after *a* as an alternative when *r* may be empty; from
alternatives, the alternatives of each after *a*; from *r*\*, (*r* after *a*)·*r*\*; from parallel parts, the
alternatives, over each part, of that part after *a* in parallel with the others.

The **built states** of a model are its expression and every expression reached from it by reading activities, ∅
left out. A **transition** is a built state and an activity whose reading is not ∅. Two built states can be one
state: the ITSM document below has 10 built states and 9 states. Merging until no two have the same completions
gives the states; an engine may build them in any way that gives these counts, within the requirement below on how
a built state is read.

An expression **can begin with** an activity when reading that activity from it is not ∅. Those activities follow
from the expression without reading: an activity begins with itself; a sequence with what its first part can begin
with, and also with what the rest can begin with when the first part may be empty; alternatives, a repetition and
parallel parts with what any of their parts can begin with. An engine that reads from a built state only the
activities it can begin with makes one reading for each transition and no other.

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

The rules are checked in the order of the table. **A rule is checked over the whole document before the next one,
and the first rule that fails is the answer.** Within a rule the first failure in document order is reported: the
order in which the values begin in the submitted text. The answer never repeats a name or any other submitted value
(ADR-0009). It holds:

- the **rule**'s name;
- the **limit**, for rules 1, 6, 7, 8 and 11, and the **count** of blocks for rule 7. Rule 11 has three limits
  (two at G1; the third is the amendment below): the answer says which was passed, in a member `exceeded` with
  the value `state_size`, `built_states` or `transitions`, and its limit is that one's;
- a **position**, for rules 3, 4, 5, 6, 9 and 10 and for rule 8 when a block is too deep: a JSON Pointer (RFC 6901)
  to the value that breaks the rule, **cut back to the last value that is reached through the format's own members
  only**. The format's own members are the four of the top level and, in a block, the six kinds; array indexes
  count as the format's. So for a repeated, missing or unknown member the position is the object that holds it, and
  for anything inside the value of an unknown member, a duplicate found by rule 3 included, it is the object that
  holds that unknown member. A position therefore never holds a name that was submitted.

**Made exact during implementation** (coordinator, 2026-12-24, on questions of the fixtures' author; the limits and
the rules themselves are unchanged):

- *Depth (rule 8)* is counted from the outside: the outermost block has depth 1, a block directly inside it depth
  2, and so on. "An activity has depth 1" says where the count starts: a model that is one activity has depth 1.
  The position is the first block in document order whose depth passes the limit. With a limit of 2, an optional
  block that holds a sequence of two activities is refused at the first of those activities.
- *The position of rules 9 and 10* is the block that the rule names: the `sequence`, `choice` or `parallel` block
  that has no part, not its empty list; and the `repeat` block, not the block inside it.
- *Document order within a rule* is the order in which the values **at the reported positions** begin. So a
  repeated, missing or unknown member stands where the object that holds it begins, before every failure inside
  that object. Two failures at one position give the same answer.
- *Which limit rule 11 names.* The construction is walked in one order: built states in the order in which they are
  first reached, starting with the model's expression, and at each built state the activities it can begin with in
  UTF-8 byte order of their names. After each reading the built states reached so far are compared with their
  limit first, then the transitions read so far with theirs. The import refuses at the first count that passes its
  limit, and `exceeded` names that one. When only one of the two totals passes its limit, every order names it.
- *Four readings that the hand fixtures pin,* and that the architect's comparison read the same way: the limit of
  rule 6 is that of the kind of name at the position (200 for `name`, the field length for an activity), and is
  given also for an empty name, a NUL or a surrogate; rule 8 found before parsing gives the depth limit as its
  limit, not the nesting threshold; rule 3 compares member names after their escapes are resolved (RFC 8259); an
  unpaired surrogate written as an escape passes rule 2 and is refused by rule 6.
- *Two readings from the review of the reader* (T6): a body that begins with a byte order mark is refused by rule 2,
  because the grammar of RFC 8259 has no such mark and a strict reader keeps two readers from understanding one body
  differently; and in the count of nesting before parsing, a `}` or `]` that closes nothing is not counted below
  zero, so a body of closing brackets followed by too many opening ones is rule 8.

| # | Rule | Refused when |
| --- | --- | --- |
| 1 | `too_large` | The body is longer than `PULSE_REFERENCE_MODEL_MAX_BYTES` (262,144). Checked before anything is read |
| 2 | `not_json` | The body is not UTF-8, or is not one JSON value (RFC 8259) |
| 3 | `duplicate_member` | An object has two members of the same name |
| 4 | `wrong_shape` | A matter of members and JSON types only. The top level is not an object with exactly the four members; `format` or `name` is not a string, `version` is not a number, or `model` is not an object. A block is not an object with exactly one of the six members; `activity` is not a string, a list kind is not an array, `repeat` or `optional` is not an object. So `"version": "1"` and `"version": true` are refused here |
| 5 | `unsupported_format` | A matter of values. `format` is another string than `pulse-process-model`; `version` is another number than 1, or is 1 written with a fraction or an exponent (`1.0`, `1e0`) |
| 6 | `invalid_name` | `name` has no character or more than 200; an activity has no character or more than `PULSE_MAX_FIELD_LENGTH` (4,096, the limit of an imported event); either holds a NUL or an unpaired surrogate, which ADR-0014 refuses in events |
| 7 | `too_many_blocks` | The model has more than `PULSE_REFERENCE_MODEL_MAX_BLOCKS` (1,000) blocks, activities included |
| 8 | `too_deep` | Blocks nest deeper than `PULSE_REFERENCE_MODEL_MAX_DEPTH` (32). An activity has depth 1 |
| 9 | `empty_block` | A `sequence`, `choice` or `parallel` has no block |
| 10 | `empty_repetition` | A `repeat` holds a block that has the empty run. It would repeat nothing without end. `{"optional": {"repeat": b}}` says what was meant |
| 11 | `too_many_states` | The construction above reaches more than `PULSE_REFERENCE_MODEL_MAX_STATES` (10,000) built states, or more than twenty times as many transitions (200,000), or an expression larger than twice the block limit (2,000; amendment below) |

**One check runs out of its turn, so that no parser's own limit decides an answer.** After rule 1 and the UTF-8
part of rule 2, and before the document is parsed, the reader counts how deep `{` and `[` nest outside strings; a
string starts at a `"` and ends at the next `"` that no backslash escapes. Nesting deeper than twice the depth limit
plus one (65) is rule 8, at once and without a position. No document within the depth limit nests deeper: the top
level is one object, and each block adds an object and at most one array. A document 500 deep is therefore
`too_deep` for every implementation, and never a server error (TB-18).

**Rule 1 through the API.** An oversized body never reaches these checks: the platform's body limit refuses it
first, with its existing answer and no rule member. The reader checks the length as well, for every other caller.

Rules 9 and 10 give every accepted model at least one run and no deadlock. So an alignment (ADR-0045) always
exists, without a soundness check. A model may have the empty run.

**Rule 11 bounds the import's work, for an engine that reads only what a built state can begin with.** Merging
never adds a state, so an accepted model has at most 10,000 states. Such an engine makes at most 200,001 readings
before it accepts or refuses. An engine that tries every activity in every built state is **not** bounded by this
rule: 13 activities in parallel followed by a sequence of 980 others is accepted, with 9,172 built states and
54,228 transitions, and needs 9,107,796 readings that way, 12.34 s in the instrument, against 54,228 readings and
0.13 s when only the activities a state can begin with are read
([import bound](../engineering/ai-engineering/phase-06/evidence/g1-import-bound.txt)). So reading only those
activities is required of the engine, not left to it. Built that way, the slowest accepted document measured took
0.85 s (6,144 built states, 33,280 transitions; refused since the amendment below), and 13 parallel choices of 75 activities each, which have 8,192
built states and 3,993,600 transitions in all
([corrections](../engineering/ai-engineering/phase-06/evidence/g1-corrections.txt), section 1), are refused after
200,001 readings and 0.56 s. **This rule is new against the approved D8, which named bytes, blocks and depth: it is
put to the owner at G1.**

**Amendment of 2026-12-25: rule 11 also bounds the size of one expression.** Found during implementation: the two
counts above bound how many built states and transitions there are, not how large one of them is. A parallel block
of *n* branches that each begin with the same activity builds, after *k* readings of that activity, one expression
of C(*n*, *k*) alternatives. Measured, on the reader as built and with the architect's instrument: 12 such
branches, a document under 1 kB, were refused for their built states only after 4 to 11 s and 0.6 to 1.2 GiB, and
16 gave no answer at 1.5 to 2 GiB, where the runs were stopped. The paragraph above
says that rule 11 bounds the import's work; for this family it did not. The owner's instruction of 2026-12-25 keeps
an open proposal out of the backlog only when it is a material correctness, security or resource-exhaustion
blocker. This one is, so it is corrected here, as it was proposed to the owner on 2026-12-24, and is put to the
owner for confirmation at G2.

- The **size** of an expression is the number of activity occurrences when it is written out in full: an activity
  has size 1; ∅ and ε have size 0; a sequence, a set of alternatives and a multiset of parallel parts have the sum
  of the sizes of their parts; a repetition *r*\* has the size of *r*. It is a property of the expression, whatever
  an engine stores, and an engine has to know it without writing the expression out.
- The **limit** is twice the block limit: 2,000 with `PULSE_REFERENCE_MODEL_MAX_BLOCKS` at 1,000. There is no
  setting of its own. Twice, because `repeat` of *r* is *r*·*r*\*: with one repetition around a document of the
  block limit that has no repetition of its own, the model's own expression is still within the limit. That says
  nothing about the expressions that later readings give (corrected on 2026-12-25 after the review of the whole
  branch; the sentence first said that such a document is still accepted). A sequence of 62 optional blocks of one
  activity and then another activity, 126 blocks, is accepted; one repetition around it is refused for the size of
  the expression that the first reading gives (5,859 by the reviewer's count; the refusal was run on the reader).
- **Where it is checked.** The size of the model's own expression is compared with the limit before anything is
  read. Then, in the walk fixed above, after each reading the size of the expression that the reading gave is
  compared first, then the built states reached so far, then the transitions read so far. The import refuses at
  the first count that passes its limit, with rule `too_many_states`; `exceeded` names that count and `limit` is
  its limit, so `state_size` is named only when the size is the count that passed. "Passes" means larger than: an
  expression of exactly the limit is accepted. The size compared is that of the expression as it is formed, equal
  alternatives counted once; and the built states reached so far include the one that the reading just gave
  (the three readings of the fixtures' author, confirmed by the coordinator on 2026-12-25).
- **Only the import.** A stored model is built again from its canonical document under no limit, as before: a
  limit never makes a stored model unreadable.
- **What it refuses that was accepted.** 10 parallel branches that begin with the same activity (6,144 built
  states, the slowest accepted document of the measurements above) are now refused at the third reading of that
  activity, where the expression has 120 alternatives of size 17, which is 2,040. Nine such branches are accepted
  (largest expression 1,764). Also refused: 11 or more repetitions directly inside one another around one activity
  (2,048), and a sequence of 64 or more optional blocks of the same activity (2,016). Repetitions inside
  repetitions double the size each time, so a large sequence under two nested repetitions can pass the limit too.
  None of the fixtures that the architect's comparison covers changes its answer (27 reach rule 11, and their
  largest expression has size 41), and none of the three committed scenario models does (sizes 10, 11 and 9); the
  comparison was run again on 2026-12-25. Measured with the architect's instrument, with the limit, over 41
  documents of nine families: every document refused for its size is refused in under 0.01 s, and the slowest
  that pass the size limit, accepted or refused for their built states, took 0.4 to 0.7 s with 90 to 165 MiB.
  The instrument and its tables are working files of the coordinator, not committed evidence; the committed proof
  is the fixtures and tests of the correction and the benchmark's section on the size of one built state.
  Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md), in the container): that section
  gave the expected answer for 8, 9, 10, 11, 12, 16 and 30 such branches; 8 and 9 are accepted in 69.2 and
  219.8 ms at the median, and from 10 on each is refused for the size of one expression in at most 1.8 ms.
  **Those nine families do not hold the slowest accepted document.** The security audit and the review of the
  whole branch (2026-12-25) each named an accepted document outside them, and the coordinator ran them on the
  reader as built, on the development machine, once or twice each, again as working measurements
  ([reviews](../engineering/ai-engineering/phase-06/evidence/reviews.md), the table at its head). The audit's:
  400 optional blocks of one activity, 11 of another and a repetition of a choice of 18, all in parallel (843
  blocks, 9,624 built states, 191,654 transitions), took 1.65 s twice, with 110 MiB. The coordinator widened it
  to the block limit: 480, 9 and the same repetition (999 blocks, 9,620 built states, 191,418 transitions) took
  1.88 s with 113 MiB. The review's: an optional repetition of a choice of 20 activities, then one of them, then
  twelve such choices (277 blocks, 8,193 built states, 163,860 transitions), took 0.59 s. All are within the 2 s
  target there, the widened one narrowly. The widened one and the review's are added to the benchmark's import
  section, which judges the slowest accepted document in the container.
  Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md), three runs in the container): the
  widened one is the slowest accepted document there and took 2.177 s at the median (2.209, 2.177 and 2.152 s),
  so the 2 s target was missed; the review's took 0.70 s, and the document at both limits of rule 11 exactly
  0.84 s. The owner waived lowering the states limit on 2026-12-28, and the limits stay
  ([EX-2](../engineering/exceptions-and-release-blockers.md)); building a model outside the API process is
  [TB-47](../engineering/technical-backlog.md).
- **Still open.** Nothing caps imports that run at the same time (RB-8), and the limit follows the block limit: at
  the ceiling of that setting it is 20,000.

The import runs in the API, off the event loop, as the difference of two variants does. Every limit above has a
ceiling in the settings, and the values are initial ([budgets](../engineering/ai-engineering/phase-06/budgets.md)).

### Canonical form and identity

- The **canonical document** is the JSON object `{"format": …, "model": …, "version": 1}`, with keys sorted, no
  whitespace, and UTF-8. The name is left out. Blocks stay as they were written: nothing is reordered, merged or
  simplified.
- **A string in it** stands between quotes with exactly these escapes: `\"` for the quote, `\\` for the backslash,
  `\b`, `\f`, `\n`, `\r` and `\t` for those five characters, and `\u00xx` with lowercase digits for every other
  character below U+0020. Every other character is written as itself. That is the string form of RFC 8785, and what
  the canonical JSON of ADR-0019 writes in the code today (corrections, section 3). A NUL cannot occur (rule 6).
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

This table is the import's half of the proposed entry B12 of the threat model; ADR-0046 holds the half for the
check and its results. Every control is planned and none exists yet, so both stand in the records until the code is
built; the entry in the threat model is then written as built, with its tests.

| STRIDE | Threat | Control |
| --- | --- | --- |
| D | A huge or deeply nested document | Rules 1, 7 and 8, and the count of nesting before parsing, each before any work that grows with the document |
| D | A model whose states multiply: wide parallel blocks, an activity that begins several parallel branches, or parallel choices of many activities | Rule 11, on built states, on transitions and, since the amendment of 2026-12-25, on the size of one expression, with an engine that reads only what a state can begin with. Measured with the instrument, built that way: 14 single activities in parallel are refused for their built states after 0.13 s; 10 parallel branches that begin with the same activity had 6,144 built states and took 0.85 s, and are refused for the size of one expression since the amendment; 13 parallel choices of 75 activities are refused for their transitions after 0.56 s |
| D | An import that holds the API | It runs off the event loop and is bounded by rule 11. The benchmark times it at the limits, and times another request meanwhile (budgets). Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md)): the slowest accepted document took 2.177 s at the median against the target of 2 s, and another request sent during an import up to 207.7 ms against 100 ms (54.1 ms at the median over all 539 such requests, 0.7 ms alone); both targets were missed, and the owner accepted both on 2026-12-28 as exceptions for v1.0 without lowering the states limit ([EX-2](../engineering/exceptions-and-release-blockers.md)); building a model outside the API process is [TB-47](../engineering/technical-backlog.md) |
| D | A model that never ends a repetition | Rule 10 |
| T | A document that two readers understand differently | Rules 3 to 6: one strict shape, no duplicate members, no number but the version, names compared exactly |
| T | A model changed after a result was computed | Models are immutable, and a result holds the model's checksum (ADR-0046) |
| T | A model deleted while a check runs | Deletion is refused while a live job names the model; publication locks the model row (ADR-0046) |
| I | An error repeats an activity name, or the name of a member that the format does not have | Rule, limit, count and position only. A position is cut back to the format's own members, so it holds no submitted name, also for a duplicate inside an unknown member (TB-19) |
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
- **Built states as the model's states, without merging.** Simpler. Rejected for what a result stores and a budget
  counts: the number would belong to the construction and not to the runs, and a reference that builds in another
  way could not reproduce a budget. In 291 of the 2,886 random models, and in the ITSM and order-to-cash models,
  the construction reaches more built states than there are states. Built states are kept for the import's limit
  only, where a bound is needed before anything is merged.
- **A limit on the merged states alone.** It is the cleaner definition. Rejected: whether a document is within it
  cannot be decided with bounded work, so the edge of acceptance would belong to each engine.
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
  Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md)): it did not confirm it for every
  accepted document. The slowest one took 2.177 s at the median against the target of 2 s, which is missed; every
  other document, accepted or refused, was answered within 0.84 s at the median. The owner waived lowering the states limit on
  2026-12-28 ([EX-2](../engineering/exceptions-and-release-blockers.md)), and building a model outside the API
  process is [TB-47](../engineering/technical-backlog.md).
