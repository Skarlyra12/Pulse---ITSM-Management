# Phase 06: limits, budgets and targets

- Status: **Proposed**, part of the G1 package. Every value is an initial value.
- Date: 2026-12-24. Decisions behind the values: [ADR-0044](../../../adr/0044-reference-models-are-declared-block-models.md),
  [ADR-0045](../../../adr/0045-conformance-verdicts-over-admissible-orders.md) and
  [ADR-0046](../../../adr/0046-conformance-results-per-form-with-budgets.md), all proposed.
- Evidence: the [G1 measurements](evidence/g1-measurements.txt) of the [script](evidence/g1_measurements.py), and the
  [Phase 05 benchmark](../../../benchmarks/phase-05-variants.md), which measured the same read of the same logs.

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
| A choice of 1,000 activities | 2 states, built in 0.22 s |
| 2,886 random models of depth up to 3 | In 291 the construction reached more expressions than there are states |

Rates of the instrument: 23,848 pairs in 0.025 s on the logs and 21,760 pairs in 0.035 s on the wide instants;
131,813 alignment nodes in 0.202 s on the logs, and the 122,880 nodes above in 0.85 s.

## 2. Limits of a model (ADR-0044)

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_REFERENCE_MODEL_MAX_BYTES` | 262,144 | 1,048,576 | Chosen. The ceiling is the API's limit for a request body (threat model, B11) | Refused, `too_large`, before parsing |
| `PULSE_REFERENCE_MODEL_MAX_BLOCKS` | 1,000 | 10,000 | Chosen. Measured at the value: a choice of 1,000 activities is built in 0.22 s | Refused, `too_many_blocks` |
| `PULSE_REFERENCE_MODEL_MAX_DEPTH` | 32 | 64 | Chosen. 64 is the ceiling of the import's nesting limit for events | Refused, `too_deep` |
| `PULSE_REFERENCE_MODEL_MAX_STATES` | 10,000 | 100,000 | Derived: the scenarios have 9, 8 and 21 states; 13 single activities in parallel have 8,192 (by the doubling measured from 8 to 14) and are accepted, 14 have 16,384 and are refused; 6,144 states took 1.16 s to build | Refused, `too_many_states` |
| Expressions built before merging | 4 times the states limit | The same factor | Chosen. No measurement gives the largest ratio; on the scenarios it is 10 to 9, 9 to 8 and 21 to 21 | Refused, `too_many_states` |
| Length of an activity name | 4,096 characters | | Existing: `PULSE_MAX_FIELD_LENGTH`, the limit of an imported event | Refused, `invalid_name` |
| Length of the model's name | 200 characters | | Chosen | Refused, `invalid_name` |

**Target for the import:** a model at any of these limits is accepted or refused within 5 s, off the event loop.
Origin: chosen; the nearest measurement is 1.16 s for 6,144 states over 11 activities. A model with 10,000 states
over hundreds of activities was not measured. If the benchmark misses the target, the states limit is lowered before
release.

## 3. Limits of a check (ADR-0046)

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_CONFORMANCE_MAX_EVENTS` | 1,000,000 | | Derived: the check reads what a variant grouping reads, and that peaked at 631.3 MiB for a million ITSM events and 727.0 MiB with 64-character names (Phase 05 benchmark) | Refused at the request (`dataset-too-large`) and in the worker (`too_many_events`). Not part of a result's identity |
| `PULSE_CONFORMANCE_LEASE_SECONDS` | 600 | | Existing: the value of analytics and variants. The lease is renewed between forms | A lost lease stores nothing; the job is tried again |
| `PULSE_CONFORMANCE_MAX_ATTEMPTS` | 3 | 10 | Existing: the value and ceiling of the other jobs | The job ends as `attempts_exhausted` |

## 4. Budgets (ADR-0046)

All four are part of a result's identity, because they can change an outcome.

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_FORM` | 100,000 | 10,000,000 | Derived: the largest check measured on the logs needs 22 pairs; the widest parallel model that the states limit accepts needs 8,192 for one instant. The value leaves a factor of 12 over that | The form's cases are `undetermined`, reason `limit`, scope `form` |
| `PULSE_CONFORMANCE_CHECK_PAIRS_PER_RESULT` | 10,000,000 | 100,000,000 | Derived: 9,240 pairs decided 1,228 forms. At the instrument's two rates the whole budget is 10 to 16 s | This form and every later one with several admissible orders: `undetermined`, reason `limit`, scope `result` |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_FORM` | 1,000,000 | 100,000,000 | Derived: the largest size measured on the logs is 2,058. With a model of 21 states the value allows 47,619 points; with one of 10,000 states, 100 points | The form stays deviating; its deviations are not listed, scope `form` |
| `PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_RESULT` | 20,000,000 | 1,000,000,000 | Derived: 481,530 was the sum for 1,154 deviating forms. A search takes at most its size in nodes; at the instrument's two rates 20,000,000 nodes are 31 to 138 s | Not listed, scope `result`; the next form is tried |

- The rates behind the two times: 23,848 ÷ 0.025 and 21,760 ÷ 0.035 pairs a second; 131,813 ÷ 0.202 and
  122,880 ÷ 0.85 nodes a second.
- **The size is loose on purpose.** It is known before any work and no search can exceed it, but a search usually
  takes far less: 305 nodes where the size is 2,058, and 122,880 where it is 134,217,728. So a wide parallel model
  with many steps at one instant gets its verdict (the check counts pairs) and may get no list of deviations. The
  benchmark reports how often that happens.
- A per-form value above the per-result value has no effect; the settings refuse it.

## 5. Targets for the benchmark

The benchmark task confirms each target on the machine of the earlier reports, three runs each, as the Phase 05
benchmark did. Peak memory is read the way that benchmark read it (TB-24). The logs with deviations use the change
rate of the committed noisy datasets, which the plan fixes.

| Log | Check, end to end | Peak memory of an attempt | Stored result | First page of each list | Origin |
| --- | --- | --- | --- | --- | --- |
| ITSM, 1,000,000 events, with changes | ≤ 6 s | ≤ 1.0 GiB | ≤ 60 MB | ≤ 100 ms | Derived from the grouping of the same log: 2.70 s, 631.3 MiB, 41.6 MB with one row per case, pages of 1.6 to 2.3 ms. The four targets are Phase 05's budgets for it |
| Order-to-cash, 1,000,000 events, with changes | ≤ 6 s | ≤ 1.0 GiB | ≤ 60 MB | ≤ 100 ms | Derived: 2.10 s, 599.7 MiB, 31.4 MB |
| ITSM with dates only, 1,000,000 events | ≤ 20 s | ≤ 1.0 GiB | ≤ 60 MB | ≤ 100 ms | Time: chosen. The grouping took 2.03 s and found 14,942 distinct sequences in 107,836 cases; how many forms they make, and what their checks cost, is not measured. Memory and storage: derived, 628.2 MiB and 31.3 MB |
| Onboarding, 1,000,000 events, every case changed | ≤ 20 s | ≤ 1.0 GiB | ≤ 100 MB | ≤ 100 ms | Chosen. No onboarding log of this size has been measured. It is the log in which most forms differ and most cases have deviation rows |
| A model of 13 single activities in parallel, with a log of 100,000 events whose cases put every step at one instant | ≤ 60 s, and every budget that is reached is stated | ≤ 1.0 GiB | reported | ≤ 100 ms | Chosen. The single case measured: 16,384 pairs in 0.03 s for the check, 122,880 nodes in 0.85 s for an alignment that the size budget would not list |
| Import of a model at each limit of section 2 | ≤ 5 s | reported | | | Chosen, see section 2 |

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
- The number of forms, pairs and deviation rows of a log with injected changes at the rate the plan will fix.
- A model at the states limit with many activities, and the ratio of expressions to states in the worst case.
- Two attempts at once in one worker, and concurrent reads.
