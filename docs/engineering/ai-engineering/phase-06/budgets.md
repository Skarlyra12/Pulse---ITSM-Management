# Phase 06: limits, budgets and targets

- Status: **Approved at G1** (owner, 2026-12-24, [record](g1-decision.md)). Every value is an initial value.
- Date: 2026-12-24. Decisions behind the values: [ADR-0044](../../../adr/0044-reference-models-are-declared-block-models.md),
  [ADR-0045](../../../adr/0045-conformance-verdicts-over-admissible-orders.md) and
  [ADR-0046](../../../adr/0046-conformance-results-per-form-with-budgets.md), all proposed.
- Evidence: the [G1 measurements](evidence/g1-measurements.txt) of the [script](evidence/g1_measurements.py), the
  [corrections](evidence/g1-corrections.txt) measured after the review with their [script](evidence/g1_corrections.py),
  the [import's bound](evidence/g1-import-bound.txt) measured after the last review with its
  [script](evidence/g1_import_bound.py), and the [Phase 05 benchmark](../../../benchmarks/phase-05-variants.md),
  which measured the same read of the same logs.

**How to read the "origin" column.**

| Origin | Meaning |
| --- | --- |
| Measured | The number was measured for this package, on the committed logs or on a constructed input |
| Derived | Computed from a named measurement, with the step shown |
| Existing | A value that the platform already has, read from `apps/api/src/pulse/config.py` or from an accepted record |
| Chosen | A value without a measurement behind it. The benchmark task confirms it or reports that it must change |

No engine exists. The measurements were made with the architect's instrument: plain Python, standard library, one
run on the development machine, no other load recorded. Its times say what order of magnitude to expect, not what
the engine will take. **Nothing here is a result of the engine.**

## 1. What was measured

| Measure | ITSM | Order-to-cash | Onboarding |
| --- | --- | --- | --- |
| States of the scenario's model; shortest run | 9; 5 steps | 8; 3 steps | 21; 8 steps |
| Clean cases, to the second: forms; of them with several admissible orders | 13; 6 | 5; 0 | 36; 0 |
| The same with dates only | 19; 19 | 15; 15 | 74; 74 |
| Checks, dates only, clean cases and every single change: forms with several admissible orders; most pairs in one; pairs in all | 242; 12; 1,454 | 223; 12; 1,233 | 1,228; 22; 9,240 |
| Alignments, dates only: deviating forms; most nodes taken; largest size; sum of sizes | 223; 180; 1,305; 78,552 | 208; 162; 776; 38,208 | 1,154; 305; 2,058; 481,530 |

"Every single change" is each case with one step skipped, two neighbours swapped or one step repeated, kept when the
change leaves the model: 1,527, 1,735 and 1,883 changed cases. A *pair* and the *size* of a form are the two budget
units of ADR-0046.

Constructed inputs:

| Input | Measured |
| --- | --- |
| 8, 10, 12 and 14 single activities in parallel | 256, 1,024, 4,096 and 16,384 states; built in 0.00, 0.01, 0.08 and 0.34 s |
| All 14 at one instant, against that model | Conforming; 16,384 pairs in 0.03 s. Its size would be 268,435,456 |
| 13 of the 14 at one instant (one missing) | Cost 1; 122,880 nodes taken in 0.85 s; size 134,217,728 |
| 2, 4, 6, 8 and 10 parallel branches that begin with the same activity | 8, 48, 256, 1,280 and 6,144 states; the last built in 1.16 s |
| 2,886 random models of depth up to 3 | In 291 the construction reached more built states than there are states |

Building the states, measured for the corrections with an instrument that tries every activity in every built
state. "Built states" and "transitions" are those of ADR-0044's construction:

| Document | Blocks | Built states | Transitions | Time |
| --- | --- | --- | --- | --- |
| The three scenario models | 15, 17, 13 | 10, 9, 21 | 14, 12, 42 | under 0.001 s each |
| A choice of 999 activities | 1,000 | 2 | 999 | 0.18 s |
| 13 single activities in parallel | 14 | 8,192 | 53,248 | 0.15 s |
| 10 parallel branches that begin with the same activity | 31 | 6,144 | 33,280 | 1.15 s |
| 8 parallel choices of 120 activities each | 969 | 256 | 122,880 | 0.62 s |
| 10 parallel choices of 98 activities each | 991 | 1,024 | 501,760 | 2.05 s |
| 12 parallel choices of 80 activities each | 973 | 4,096 | 1,966,080 | 7.35 s |
| 13 parallel choices of 75 activities each | 989 | 8,192 | 3,993,600 | 15.92 s |

Corrected after G1: the order-to-cash block count read 25 and is 17 in the committed
`datasets/synthetic/reference-models/o2c.json`. The other figures of that row were not counted
again. No limit, budget or target changes.

The last three rows were built to the end, without the limits. **That table does not bound the import**, and the
last review showed why: an instrument that tries every activity of the model in every built state does work that
grows with states times activities, which rule 11 does not limit. So the import was measured again, with the two
limits applied and in both ways of reading. A "reading" is one derivative taken:

| Document | Outcome at 10,000 built states and 200,000 transitions | Built states; transitions | Every activity tried: readings, time | Only what a state can begin with: readings, time |
| --- | --- | --- | --- | --- |
| 13 single activities in parallel, then a sequence of 980 others (995 blocks) | Accepted | 9,172; 54,228 | 9,107,796; 12.34 s | 54,228; 0.13 s |
| 13 single activities in parallel | Accepted | 8,192; 53,248 | 106,496; 0.13 s | 53,248; 0.10 s |
| 10 parallel branches that begin with the same activity | Accepted when measured; refused since ADR-0044's amendment of 2026-12-25 | 6,144; 33,280 | 67,584; 0.96 s | 33,280; 0.85 s |
| A choice of 999 activities | Accepted | 2; 999 | 1,998; 0.17 s | 999; 0.17 s |
| 8 parallel choices of 120 activities each | Accepted | 256; 122,880 | 245,760; 0.44 s | 122,880; 0.38 s |
| 10 parallel choices of 98 activities each | Refused for its transitions | 491; 200,001 when stopped | 459,701; 0.76 s | 200,001; 0.53 s |
| 13 parallel choices of 75 activities each | Refused for its transitions | 654; 200,001 when stopped | 577,476; 0.85 s | 200,001; 0.56 s |
| 14 single activities in parallel | Refused for its built states | 10,001; 64,311 when stopped | 139,414; 0.17 s | 64,311; 0.13 s |

Read only what a state can begin with, and the readings equal the transitions, which rule 11 limits to 200,001
before it refuses. Try every activity, and the first document, which is accepted, takes 12.34 s. **ADR-0044
therefore requires the first way of the engine**, and the times of the right-hand column are the ones that section 2
uses. Single runs of the instrument vary: for the 10 parallel branches, with every activity tried, the earlier
table has 1.15 s and this one 0.96 s.

**The node counts above are those of a search that stops at the first end.** The search for the canonical alignment
has to visit every node up to the least cost and takes more: at most 350 nodes on the logs where the other took
305, and 294 where it took 180. For 13 of 14 parallel activities at one instant both took 122,880 nodes, the
canonical one in 1.32 s. The size, points times states, bounds both.

Rates of the instrument: 23,848 pairs in 0.025 s on the logs and 21,760 pairs in 0.035 s on the wide instants;
131,813 alignment nodes in 0.202 s on the logs, the 122,880 nodes above in 0.85 s stopping at the first end, and in
1.32 s for the canonical alignment.

## 2. Limits of a model (ADR-0044)

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_REFERENCE_MODEL_MAX_BYTES` | 262,144 | 1,048,576 | Chosen. The ceiling is the API's limit for a request body (threat model, B11) | Refused, `too_large`, before parsing |
| `PULSE_REFERENCE_MODEL_MAX_BLOCKS` | 1,000 | 10,000 | Chosen. Measured at the value: a choice of 999 activities, which has 1,000 blocks, is built in 0.18 s | Refused, `too_many_blocks` |
| `PULSE_REFERENCE_MODEL_MAX_DEPTH` | 32 | 64 | Chosen. 64 is the ceiling of the import's nesting limit for events. Nesting is refused above twice the limit plus one, before parsing | Refused, `too_deep` |
| `PULSE_REFERENCE_MODEL_MAX_STATES` | 10,000 built states | 100,000 | Derived: the scenarios have 10, 9 and 21 built states; 13 single activities in parallel have 8,192 and are accepted, 14 have 16,384 and are refused at the 10,001st; 6,144 took 0.85 s to build, the slowest accepted document measured then (10 parallel branches with one first activity, refused since the amendment of 2026-12-25 for the size of one expression) | Refused, `too_many_states`, with `exceeded` = `built_states` |
| Transitions between built states | 20 times the states limit: 200,000 | The same factor | Derived: it accepts the 122,880 transitions that took 0.38 s and refuses, after 200,001 readings and 0.53 s, the document that has 501,760. The factor itself is chosen | Refused, `too_many_states`, with `exceeded` = `transitions` |
| Length of an activity name | 4,096 characters | | Existing: `PULSE_MAX_FIELD_LENGTH`, the limit of an imported event | Refused, `invalid_name` |
| Length of the model's name | 200 characters | | Chosen | Refused, `invalid_name` |
| Size of one expression (activity occurrences written out) | Twice the block limit: 2,000 | Follows the block limit: 20,000 | Derived, with no setting of its own (ADR-0044, amendment of 2026-12-25): twice, so that with one repetition around a document of the block limit that has no repetition of its own the model's own expression stays within the limit; later readings can still pass it | Refused, `too_many_states`, with `exceeded` = `state_size` |

**Target for the import: 2 s**, for a document that is accepted and for one that is refused, at each limit, off the event
loop. The module map sends work "over a few seconds" to the worker, and an import stays in the API, so the limits have to
keep it under that. Origin: derived from the second table of section 1, read in its right-hand column: every accepted
document was built within 0.85 s, and the refused ones were stopped at the limit after 0.13 to 0.56 s. **The target holds
only for an engine that reads, at each built state, the activities that the state can begin with** (ADR-0044); with every
activity tried, one accepted document took 12.34 s. Three things are not shown by the table: the instrument's times are not
the engine's; no document was built that sits exactly at both limits; and the eight documents are chosen, not a search for
the slowest one. So the benchmark measures the import at each limit, the first document of that table among them, **and
times another request to the API while it runs**. If the 2 s are missed, the states limit is lowered before release; the import does not move into the worker in this phase.

## 3. Limits of a check (ADR-0046)

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_CONFORMANCE_MAX_EVENTS` | 1,000,000 | | Derived: the check reads what a variant grouping reads, and that peaked at 631.3 MiB for a million ITSM events and 727.0 MiB with 64-character names (Phase 05 benchmark) | Refused at the request (`dataset-too-large`) and in the worker (`too_many_events`). Not part of a result's identity |
| `PULSE_CONFORMANCE_LEASE_SECONDS` | 600 | | Existing: the value of analytics and variants. The lease is renewed between forms, and inside one check or search at least every 100,000 pairs or nodes | A lost lease stores nothing; the job is tried again |
| `PULSE_CONFORMANCE_MAX_ATTEMPTS` | 3 | 10 | Existing: the value and ceiling of the other jobs | The job ends as `attempts_exhausted` |

## 4. Budgets (ADR-0046)

All four are part of a result's identity, because they can change an outcome.

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_FORM` | 100,000 | 10,000,000 | Derived: the largest check measured on the logs needs 22 pairs; the widest parallel model that the states limit accepts needs 8,192 for one instant. The value leaves a factor of 12 over that | The form's cases are `undetermined`, reason `limit`, scope `form` |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_RESULT` | 10,000,000 | 100,000,000 | Derived: 9,240 pairs decided 1,228 forms. At the instrument's two rates the whole budget is 10 to 16 s | This form and every later one with several admissible orders: `undetermined`, reason `limit`, scope `result` |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_FORM` | 1,000,000 | 100,000,000 | Derived: the largest size measured on the logs is 2,058. With a model of 21 states the value allows 47,619 points; with one of 10,000 states, 100 points | The form stays deviating; its deviations are not listed, scope `form` |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_RESULT` | 20,000,000 | 1,000,000,000 | Derived: 481,530 was the sum for 1,154 deviating forms. A search takes at most its size in nodes; at the instrument's fastest and slowest rates 20,000,000 nodes are 31 to 215 s | Not listed, scope `result`; the next form is tried |

- The rates behind the times: 23,848 ÷ 0.025 and 21,760 ÷ 0.035 pairs a second; 131,813 ÷ 0.202 nodes a second on
  the logs and, for the canonical alignment of the wide case, 122,880 ÷ 1.32.
- **One form can outlast the lease, so the lease is renewed inside a form.** At that slowest rate, the ceiling of
  the size per form, 100,000,000, is about 1,070 s, and the lease is 600 s. Renewing only between forms would
  repeat what TB-25 records. ADR-0046 therefore renews at least every 100,000 pairs or nodes, which is about a
  second at that rate. The ceilings stay as they are.
- **The size is loose on purpose.** It is known before any work and no search can exceed it, but a search usually
  takes far less: 350 nodes for a canonical alignment where the size is 2,058, and 122,880 where it is 134,217,728.
  So a wide parallel model with many steps at one instant gets its verdict (the check counts pairs) and may get no
  list of deviations. The benchmark reports how often that happens.
- A per-form value above the per-result value has no effect; the settings refuse it.

## 5. Targets for the benchmark

The benchmark task confirms each target on the machine of the earlier reports, three runs each, as the Phase 05
benchmark did. Peak memory is read the way that benchmark read it (TB-24). The two logs "with changes" use the
change rate of the committed noisy datasets, 0.2 a case (plan, section 5), without the planted changes. **The
onboarding log is the one exception, on purpose:** every case is changed, so that it is the log with most deviation
rows. The log with dates only has no changes.

| Log | Check, end to end | Peak memory of an attempt | Stored result | First page of each list | Origin |
| --- | --- | --- | --- | --- | --- |
| ITSM, 1,000,000 events, with changes | ≤ 6 s | ≤ 1.0 GiB | ≤ 60 MB | ≤ 100 ms | Derived from the grouping of the same log: 2.70 s, 631.3 MiB, 41.6 MB with one row per case, pages of 1.6 to 2.3 ms. The four targets are Phase 05's budgets for it |
| Order-to-cash, 1,000,000 events, with changes | ≤ 6 s | ≤ 1.0 GiB | ≤ 60 MB | ≤ 100 ms | Derived: 2.10 s, 599.7 MiB, 31.4 MB |
| ITSM with dates only, 1,000,000 events | ≤ 20 s | ≤ 1.0 GiB | ≤ 60 MB | ≤ 100 ms | Time: chosen. The grouping took 2.03 s and found 14,942 distinct sequences in 107,836 cases; how many forms they make, and what their checks cost, is not measured. Memory and storage: derived, 628.2 MiB and 31.3 MB |
| Onboarding, 1,000,000 events, every case changed | ≤ 20 s | ≤ 1.0 GiB | ≤ 100 MB | ≤ 100 ms | Chosen. No onboarding log of this size has been measured. It is the log in which most forms differ and most cases have deviation rows |
| A model of 13 single activities in parallel, with a log of 100,000 events whose cases put every step at one instant | ≤ 60 s, and every budget that is reached is stated | ≤ 1.0 GiB | reported | ≤ 100 ms | Chosen. The single case measured: 16,384 pairs in 0.03 s for the check, 122,880 nodes in 0.85 s for an alignment that the size budget would not list |
| Import of a model at each limit of section 2, accepted and refused, with another request timed meanwhile. Among the documents: 13 single activities in parallel followed by a sequence of 980 others, which is accepted and is the one that an engine trying every activity builds slowly | ≤ 2 s; the other request within its own page target | reported | | | Derived, see section 2 |

A stored result has one row per case, as a grouping has, plus one row per extra or missing step of a deviating
case. How many deviation rows a noisy log makes is not measured; the benchmark reports the table's size apart.

## 6. When a value is missed

- A missed target is reported to the owner with the measurement. It is not tuned away, and no assertion is weakened.
- A limit or budget that the benchmark shows to be too high is lowered before release. One that is too low for the
  three scenarios is a defect of this document, because the exit criterion needs no case `undetermined` for the
  reason `limit` in them.
- Changing a budget names new results (ADR-0046). Changing a limit of section 2 or 3 does not.

## 7. Not measured

- Any time, memory or storage of a conformance check: there is no engine.
- A log larger than the committed 100 cases per scenario. The figures for a million events are read from the
  Phase 05 benchmark and describe the variant grouping, not a check.
- The number of forms, pairs and deviation rows of a log with injected changes at the plan's rate of 0.2 a case, or
  with every case changed.
- A document that sits at the limit of built states and of transitions at once, and the largest ratio of built
  states to states.
- The slowest document that rule 11 accepts. Eight chosen documents were timed; nothing searched for a worse one then. The audit and the review of 2026-12-25 found worse ones, the slowest 1.88 s on the bare machine (ADR-0044, amendment); the benchmark now holds them.
  What is bounded is the number of readings, 200,000 for an accepted document; the cost of one reading grows with
  the size of the expression read, which ADR-0044's amendment of 2026-12-25 bounds at twice the block limit.
- **Any ceiling.** Every ceiling in sections 2 to 4 bounds a setting and is chosen; none was run.
- A canonical alignment near its size: the largest one measured took 122,880 nodes.
- Two attempts at once in one worker, concurrent reads, and a request during an import.

## 8. The limit on deviation rows (ADR-0046, amendment of 2026-12-25)

Decided by the owner at the G2 fix round. It is a limit of a check, as those of section 3, and not a budget: it is
not part of a result's identity, and changing it names no new result.

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS` | 500,000 | 10,000,000 | Derived from a [measurement](evidence/g2-deviation-forms.txt) of two shapes, of which the worse one decides: about 500,000 rows from many forms of one case each add up to 283 MiB, which with the 727.0 MiB of section 3 gives about 1,010 MiB, under the target of 1.0 GiB; 1,000,000 rows add up to 458 MiB, which gives about 1,185 MiB, above it. The ceiling is chosen; at it the rows of one form [peaked](evidence/g2-deviation-rows.txt) at 1,321 MiB, with 11.7 s for the checksum | The check fails in the worker (`too_many_deviations`) at its first attempt, before a row is built, and stores nothing. It is not tried again. Exactly the limit is accepted |

- The rows of a result are the sum, over the deviating forms that were aligned, of the extra and missing moves of
  the alignment times the cases of the form.
- The other shape, one form with many cases, adds about 141 MiB at 500,000 rows and up to 178 MiB at 1,000,000.
- Both sums are estimates, written as upper ones and shown not to be: they leave out the invariants, with which the
  worse shape adds about 339 MiB and the sum is about 1,066 MiB. The peaks of the stages do not add, though: [one whole process](evidence/g2-deviation-attempt.txt) with a million events and about 500,000 rows in many forms peaks at 548 MiB, invariants included, and at 721 MiB with about 1,000,000 rows.
  The shapes are chosen, not a search for the worst one. The benchmark measures whole attempts of two shapes in the
  container, and confirms the value or reports that it must change.

**Targets for the benchmark's section on this limit.** They stand here and not in section 5, so that no line cited by
number moves. Each log has as many events as the event limit, so that the read of a million events and the rows at
the limit meet in one attempt, which the sums above only estimate.

| Log | Check, end to end | Peak memory of an attempt | Stored result | First page of each list | Origin |
| --- | --- | --- | --- | --- | --- |
| Few forms with many cases, 1,000,000 events, a result with exactly the limit of deviation rows | ≤ 20 s | ≤ 1.0 GiB | reported | ≤ 100 ms | Time: chosen, the value of the onboarding log of section 5. Memory: the target of every log, estimated above at about 870 MiB (727.0 plus 141). Pages: the target of every list |
| Many forms of one case each against a long sequence, filled to 1,000,000 events with conforming cases, a result with the limit of deviation rows or as few below it as the shape allows | ≤ 20 s | ≤ 1.0 GiB | reported | ≤ 100 ms | Time: chosen. Memory: the target of every log; estimated by the sum above at about 1,010 MiB, or 1,066 with the invariants, and measured at 548 MiB in one whole process on the bare machine. This is the log that decides whether the value stands. Pages: the target of every list |
| Each of the two with one deviating case more, which takes the rows past the limit | Refused: `too_many_deviations` at the first attempt, nothing stored; the time to the refusal is reported | ≤ 1.0 GiB | none | | The refusal: ADR-0046, amendment. Memory: the rows of the refused form are never built |

A peak above 1.0 GiB in any of these attempts is material in the sense of the plan's section 9: the owner decides,
and the answer that this section expects is a lower value.

## 9. Measured, and the owner's exceptions (2026-12-28)

The [benchmark](../../../benchmarks/phase-06-conformance.md) ran in the container on 2026-12-28 at commit `9251a82`,
three runs each. This section stands at the end so that no line cited by number moves. **No target, limit or budget
above was changed.** Of what section 7 lists as not measured, the run measured the time, memory and storage of a check
of a million events, the documents at the limits, an alignment at its size and a request during an import. Still not
measured: every ceiling, the attempts limit, two attempts at once, concurrent reads, several imports at once, and a
search for the slowest document that is accepted.

| Target | Measured | Result |
| --- | --- | --- |
| Check, end to end (section 5) | ITSM 4.02 s, order-to-cash 3.18 s, dates only 3.34 s, onboarding 4.19 s, the parallel model 0.60 s | Met |
| Peak memory of an attempt, ≤ 1.0 GiB | At most 801.4 MiB (onboarding); the two logs of section 8 765.2 and 720.3 MiB at the limit, 607.5 and 617.2 MiB when refused | Met |
| Stored result | ITSM **65.3 MB against 60 MB**; order-to-cash 50.8 MB, dates only 50.5 MB, onboarding 63.1 MB against 100 MB | ITSM missed, the others met |
| First page of each list, ≤ 100 ms | At most 6.7 ms at the median | Met |
| No case undetermined for `limit`; one checksum in every run | 0 cases; one checksum for each of the seven logs | Met |
| Import, ≤ 2 s | Slowest accepted document **2.177 s** (2.209, 2.177 and 2.152 s; the engine alone 2.09 to 2.17 s); slowest refused 0.69 s; the document at both limits exactly 0.84 s | Accepted documents missed, refused ones met |
| Another request during an import, within its page target of 100 ms | **207.7 ms at most.** Over all 539 requests sent during the 108 imports: median 54.1 ms, 95th percentile 96.2 ms, 99th 140.2 ms, 24 over 100 ms. Alone: median 0.7 ms, at most 57.6 ms | Missed on the highest latency, which is how the benchmark judges it |
| The limit on deviation rows (section 8) | Exactly at the limit both logs complete, in 5.70 and 7.01 s; one deviating case more is refused at the first attempt after 0.46 to 1.57 s, and no row is left | Met; the value 500,000 stands |

**The three misses are exceptions that the owner accepted on 2026-12-28. They are not relabelled as met.**

1. **Another request during an import** (material by the plan's section 9). Accepted as a known limitation of v1.0, for
   local single-user use and the read-only demo, which refuses imports. The build of a model is CPU-bound and runs in
   a thread of the one API process, so another request waits for the interpreter while it runs; that reading comes
   from the code and was not confirmed by an experiment. RB-8 stays open, and so does its note that nothing caps
   imports that run at the same time. Building a model outside the API process is TB-47 of the technical backlog.
2. **The import's 2 s** (recorded: the median is 8.9% over, and one run of three 10.4%). Section 2 says that the
   states limit is lowered before release if the 2 s are missed. **The owner waived that**: the limits of section 2
   stay as they are. A lower limit was not shown to help: the limit cannot go below 8,192 without refusing 13 single
   activities in parallel, and the time does not follow the counts (the document at both limits exactly is built in
   0.84 s).
3. **The stored result of the ITSM log** (recorded; no rule of section 9 names storage). Accepted without a change of
   the tables. Of the 65.3 MB, 54.7 MB are the table of cases, 40.4 MB of them its three indexes.

The interpreter's settings were not changed, the engine was not redesigned, no migration was added and the benchmark
was not run again, all by the same decision. The values that the benchmark task proposes in its report (2.8 s and
81.7 MB) were not adopted.
