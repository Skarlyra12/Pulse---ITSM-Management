# Conformance benchmarks (Phase 06, T11)

Written by `scripts/benchmark_conformance.py` from its own run; the numbers are in [`phase-06-conformance.json`](phase-06-conformance.json).

**Verdict of the run: MATERIAL; execution: 0 sections failed; performance: 3 targets missed, 1 material.**

> **Added by hand on 2026-12-28; everything else in this file is the script's output, unchanged.**
> The run is the owner's full run of 2026-12-28 at commit `9251a82` (exit status 2), copied from
> `phase-06-conformance-20261228T161943.md` and its `.json`. One thing was taken out of the raw file:
> the 29 lines `"cache_key": "..."`, each the SHA-256 identity of a result (dataset, model and
> budgets), which the secret scan of the repository takes for keys. They are no secrets; no
> exception was added to the scan for them, and no figure of this report depends on them. Each
> result's `checksum`, dataset fingerprint and model checksum are still in the raw file.
> Checked on 2026-12-28: the published raw file is the run's file without exactly those 29 lines
> (34,028 lines before, 33,999 after, nothing added, and equal as data once the key is dropped), and
> this report is the run's report with this block added and nothing else changed. The run's own two
> files are kept, by the owner's decision, outside the repository in `dist/bench/conformance/`, with
> the two trials; their SHA-256 are `896297b1747f79d511f88edc8b40f96f6cab51fd88a0ab021f502ac2cb2bad9d`
> (raw file) and `9f2b8566c2834e94783ce542caf7c385aed59b09ef9fc8d8dae16138f59aa785` (report).
> Two trials came before it: the first, at
> `04906f5`, failed on a defect of the benchmark script (a `generate_series` column without a name),
> corrected in `9251a82`; the second ran every section and missed the same two import targets.
>
> **The owner's decision of 2026-12-28 on the three missed targets.** The targets stay as approved, the
> misses stay misses, and each is accepted as an exception; nothing was tuned, no limit was changed and
> the benchmark was not run again.
>
> | Missed target | Measured | Rule of the plan, section 9 | Decision |
> | --- | --- | --- | --- |
> | Another request during an import: ≤ 100 ms, judged on the single highest latency | 207.7 ms at most; over all 539 requests sent during the 108 imports the median is 54.1 ms, the 95th percentile 96.2 ms, the 99th 140.2 ms, and 24 are over 100 ms; alone, the request takes 0.7 ms at the median | Material | Accepted as a known limitation of v1.0, for local single-user use and the read-only demo. RB-8 stays open; building a model outside the API process is [TB-47](../engineering/technical-backlog.md) |
> | Import, slowest accepted document: ≤ 2 s | 2.177 s at the median of three runs (2.209, 2.177, 2.152), 8.9% over | Recorded | The rule of the budgets, "the states limit is lowered before release", is waived. The limits stay as they are |
> | Stored result, ITSM with changes: ≤ 60 MB | 65.3 MB, 8.9% over | Recorded; no rule names storage | Accepted without a change of the tables |
>
> The values in the column "Proposed by this task" below are the benchmark task's proposals. The owner
> adopted none of them. The record is in the
> [budgets](../engineering/ai-engineering/phase-06/budgets.md), section 9, and in the
> [exceptions](../engineering/exceptions-and-release-blockers.md), EX-2.

## Environment

|  |  |
| --- | --- |
| runs_in | container |
| os | Linux 6.12.76-linuxkit (aarch64) |
| cpu | aarch64 |
| logical_cpus | 10 |
| memory_gib | 7.7 |
| python | 3.12.16 |
| polars | 2.2.0 |
| postgresql | 18.7 |
| pulse | 0.1.0 |
| algorithm | conformance 1.0.0 |
| shared_buffers | 128MB |
| work_mem | 4MB |
| container_memory_limit | none |
| commit | 9251a82ac3af25bb6d2502d361c7567d5b9ddf37 |
| trial | False |
| started | 2026-12-28T16:19:44+00:00 |
| free_gib_at_start | 29.4 |
| arguments | --work /out/conformance |

| Setting | In effect | Default | Differs |
| --- | --- | --- | --- |
| reference_model_max_bytes | 262144 | 262144 |  |
| reference_model_max_blocks | 1000 | 1000 |  |
| reference_model_max_depth | 32 | 32 |  |
| reference_model_max_states | 10000 | 10000 |  |
| conformance_max_events | 1000000 | 1000000 |  |
| conformance_max_deviation_rows | 500000 | 500000 |  |
| conformance_lease_seconds | 600 | 600 |  |
| conformance_max_attempts | 3 | 3 |  |
| conformance_check_pairs_per_form | 100000 | 100000 |  |
| conformance_check_pairs_per_result | 10000000 | 10000000 |  |
| conformance_alignment_size_per_form | 1000000 | 1000000 |  |
| conformance_alignment_size_per_result | 20000000 | 20000000 |  |
| max_field_length | 4096 | 4096 |  |

## Method

Throwaway, migrated databases; the production pipeline; one cold attempt per fresh process; 3 runs, median and range (a series is repeated once if its slowest run takes over 1.5 times the median; both are in the raw report). Peak memory is the process's `VmHWM` on Linux and `ru_maxrss` on macOS. Pages: the median of five requests in each run. Nothing was optimised.

Two things differ from what the budgets document says, or are not said by it: its figures for the origin of the dates-only target come from the Phase 05 log of 12 synthetic steps, while this log is the ITSM generator's with each timestamp cut to its date; and the mix of the parallel log (one case in five lacks one step) is the script's.

## Failures of execution

The benchmark or the product did not do what was expected (a section that raised, an unexpected outcome, a count that does not reconcile); none of this is a performance result.

None.

## Performance against the approved targets

Measured values against the targets: met, missed (recorded) or material; a missed target does not mean that anything failed to run.

### Material: the work stops and the owner decides (plan, section 9)

| Measure | Log or document | Target | Measured | Status | Proposed by this task | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Another request during an import | both limits of rule 11, exactly | ≤ 100 ms (derived) | 207.7 ms | material |  |  |

### Targets

The proposed values are the proposal of this task (T11) for the owner at G2; neither the plan nor the budgets document has a rule for them. Rule: the measured value plus a quarter, rounded up to one decimal.

| Measure | Log or document | Target | Measured | Status | Proposed by this task | Note |
| --- | --- | --- | --- | --- | --- | --- |
| Check, end to end | itsm-changes | ≤ 6 s (derived) | 4.02 s | met |  |  |
| Peak memory | itsm-changes | ≤ 1 GiB (derived) | 0.723 GiB | met |  |  |
| First page of each list, slowest: cases.limit_scope_result.first | itsm-changes | ≤ 100 ms (derived) | 6.5 ms | met |  |  |
| Stored result | itsm-changes | ≤ 60 MB (derived) | 65.3 MB | recorded (no rule of section 9 names it: for the owner) | 81.7 MB |  |
| Cases undetermined for limit | itsm-changes | 0 | 0 | met |  |  |
| One checksum in every run | itsm-changes | 1 | 1 | met |  |  |
| Check, end to end | o2c-changes | ≤ 6 s (derived) | 3.18 s | met |  |  |
| Peak memory | o2c-changes | ≤ 1 GiB (derived) | 0.687 GiB | met |  |  |
| First page of each list, slowest: cases.activity_extra.first | o2c-changes | ≤ 100 ms (derived) | 3 ms | met |  |  |
| Stored result | o2c-changes | ≤ 60 MB (derived) | 50.8 MB | met |  |  |
| Cases undetermined for limit | o2c-changes | 0 | 0 | met |  |  |
| One checksum in every run | o2c-changes | 1 | 1 | met |  |  |
| Check, end to end | itsm-dates | ≤ 20 s (chosen) | 3.34 s | met |  | this log has 276 forms; the target's origin is a far more varied log, so a met here says little about a log with many forms |
| Peak memory | itsm-dates | ≤ 1 GiB (derived) | 0.685 GiB | met |  |  |
| First page of each list, slowest: cases.reason_limit.first | itsm-dates | ≤ 100 ms (not stated in the row, judged as derived) | 6.7 ms | met |  |  |
| Stored result | itsm-dates | ≤ 60 MB (derived) | 50.5 MB | met |  |  |
| Cases undetermined for limit | itsm-dates | 0 | 0 | met |  |  |
| One checksum in every run | itsm-dates | 1 | 1 | met |  |  |
| Check, end to end | onboarding-changes | ≤ 20 s (chosen) | 4.19 s | met |  |  |
| Peak memory | onboarding-changes | ≤ 1 GiB (chosen) | 0.783 GiB | met |  |  |
| First page of each list, slowest: cases.with_other_events.first | onboarding-changes | ≤ 100 ms (chosen) | 4.1 ms | met |  |  |
| Stored result | onboarding-changes | ≤ 100 MB (chosen) | 63.1 MB | met |  |  |
| Cases undetermined for limit | onboarding-changes | 0 | 0 | met |  |  |
| One checksum in every run | onboarding-changes | 1 | 1 | met |  |  |
| Check, end to end | parallel-instant | ≤ 60 s (chosen) | 0.6 s | met |  |  |
| Peak memory | parallel-instant | ≤ 1 GiB (chosen) | 0.386 GiB | met |  |  |
| First page of each list, slowest: cases.not_listed_form.first | parallel-instant | ≤ 100 ms (chosen) | 2.5 ms | met |  |  |
| Budgets reached | parallel-instant | every one is stated | forms_not_listed_form 13 | met |  |  |
| One checksum in every run | parallel-instant | 1 | 1 | met |  |  |
| Check, end to end | deviation rows, few forms | ≤ 20 s (chosen) | 5.7 s | met |  |  |
| Peak memory | deviation rows, few forms | ≤ 1 GiB (derived) | 0.747 GiB | met |  |  |
| Peak memory of the refused check | deviation rows, few forms | ≤ 1 GiB (derived) | 0.593 GiB | met |  |  |
| First page of each list, slowest: cases.with_other_events.first | deviation rows, few forms | ≤ 100 ms (derived) | 3.5 ms | met |  |  |
| One checksum in every run | deviation rows, few forms | 1 | 1 | met |  |  |
| Check, end to end | deviation rows, many forms | ≤ 20 s (chosen) | 7.01 s | met |  |  |
| Peak memory | deviation rows, many forms | ≤ 1 GiB (derived) | 0.703 GiB | met |  |  |
| Peak memory of the refused check | deviation rows, many forms | ≤ 1 GiB (derived) | 0.603 GiB | met |  |  |
| First page of each list, slowest: cases.one_form.first | deviation rows, many forms | ≤ 100 ms (not stated in the row, judged as derived) | 3.9 ms | met |  |  |
| One checksum in every run | deviation rows, many forms | 1 | 1 | met |  |  |
| Import, slowest accepted | 480 optional A, 9 optional B and a repeated choice of 18, in parallel | ≤ 2 s (derived) | 2.177 s | recorded | 2.8 s | '10 parallel, same first activity', the slowest accepted document of the budgets document's measurements, is refused since the amendment of 2026-12-25 to ADR-0044 (state_size); judged here is the slowest document that is still accepted |
| Import, slowest refused | one transition over | ≤ 2 s (derived) | 0.688 s | met |  |  |
| Another request during an import | both limits of rule 11, exactly | ≤ 100 ms (derived) | 207.7 ms | material |  |  |

Origins of the targets, from the table of section 5 of `docs/engineering/ai-engineering/phase-06/budgets.md` and, for the logs at the limit on deviation rows, from the last table of its section 8:

| Log | Line | Time | Memory | Storage | First pages |
| --- | --- | --- | --- | --- | --- |
| itsm-changes | 163 | derived | derived | derived | derived |
| o2c-changes | 164 | derived | derived | derived | derived |
| itsm-dates | 165 | chosen | derived | derived | not stated in the row, judged as derived |
| onboarding-changes | 166 | chosen | chosen | chosen | chosen |
| parallel-instant | 167 | chosen | chosen | reported, no target | chosen |
| rows, few forms | 220 | chosen | derived | reported, no target | derived |
| rows, many forms | 221 | chosen | derived | reported, no target | not stated in the row, judged as derived |

The refusals past the limit on deviation rows: the memory target (line 222); the time to the refusal is reported.

The import's 2 s and the other request's page target: derived (line 168).

## Limits and budgets

| Setting | Measured | Statement |
| --- | --- | --- |
| REFERENCE_MODEL_MAX_BYTES 262,144 | bytes: exactly the limit, 262,144 bytes: engine accepted, API 201, 98.6 ms<br>bytes: one over, 262,145 bytes: engine too_large, API 413, 0.5 ms<br>bytes: brackets only, 262,144 bytes: engine too_deep, API 422 too_deep, 1.2 ms | confirmed by these documents |
| REFERENCE_MODEL_MAX_BLOCKS 1,000 | choice of 999 activities, 21,952 bytes: engine accepted, API 201, 99.2 ms<br>choice of 1000 activities (1001 blocks), 21,974 bytes: engine too_many_blocks, API 422 too_many_blocks, 2.9 ms<br>480 optional A, 9 optional B and a repeated choice of 18, in parallel, 15,122 bytes: engine accepted, API 201, 2177 ms | not confirmed: over 2 s for 480 optional A, 9 optional B and a repeated choice of 18, in parallel |
| REFERENCE_MODEL_MAX_DEPTH 32 | depth 32 of optional, 491 bytes: engine accepted, API 201, 3.2 ms<br>depth 33 of optional, 504 bytes: engine too_deep, API 422 too_deep, 1.3 ms<br>depth 32 of choice, 491 bytes: engine accepted, API 201, 3.8 ms<br>depth 33 of choice, 504 bytes: engine too_deep, API 422 too_deep, 1.3 ms | confirmed by these documents |
| REFERENCE_MODEL_MAX_STATES 10,000 built states | 13 parallel then a sequence of 980, 19,838 bytes: engine accepted, API 201, 235.6 ms<br>13 parallel activities, 333 bytes: engine accepted, API 201, 144.2 ms<br>both limits of rule 11, exactly, 20,203 bytes: engine accepted, API 201, 839.3 ms<br>one built state over, 20,201 bytes: engine too_many_states (built_states), API 422 too_many_states, 661.9 ms<br>14 parallel activities, 352 bytes: engine too_many_states (built_states), API 422 too_many_states, 105.1 ms<br>480 optional A, 9 optional B and a repeated choice of 18, in parallel, 15,122 bytes: engine accepted, API 201, 2177 ms<br>optional repeated choice of 20, one of them, then twelve such choices, 5,238 bytes: engine accepted, API 201, 696.2 ms | not confirmed: over 2 s for 480 optional A, 9 optional B and a repeated choice of 18, in parallel |
| Transitions, 20 x the states limit: 200,000 | both limits of rule 11, exactly, 20,203 bytes: engine accepted, API 201, 839.3 ms<br>one transition over, 20,227 bytes: engine too_many_states (transitions), API 422 too_many_states, 687.6 ms<br>8 parallel choices of 120, 20,430 bytes: engine accepted, API 201, 289.4 ms<br>10 parallel choices of 98, 20,696 bytes: engine too_many_states (transitions), API 422 too_many_states, 386.4 ms<br>12 parallel choices of 80, 20,442 bytes: engine too_many_states (transitions), API 422 too_many_states, 469.6 ms<br>13 parallel choices of 75, 20,825 bytes: engine too_many_states (transitions), API 422 too_many_states, 442.2 ms<br>480 optional A, 9 optional B and a repeated choice of 18, in parallel, 15,122 bytes: engine accepted, API 201, 2177 ms<br>optional repeated choice of 20, one of them, then twelve such choices, 5,238 bytes: engine accepted, API 201, 696.2 ms | not confirmed: over 2 s for 480 optional A, 9 optional B and a repeated choice of 18, in parallel |
| Length of an activity name 4,096 | activity name of 4096, 4,183 bytes: engine accepted, API 201, 3.2 ms<br>activity name of 4097, 4,184 bytes: engine invalid_name, API 422 invalid_name, 1.3 ms | confirmed by these documents |
| Length of the model's name 200 | model name of 200, 279 bytes: engine accepted, API 201, 3 ms<br>model name of 201, 280 bytes: engine invalid_name, API 422 invalid_name, 1.4 ms | confirmed by these documents |
| CONFORMANCE_MAX_EVENTS 1,000,000 | itsm-changes: 1,000,000 events, peak 739.9 MiB; o2c-changes: 1,000,000 events, peak 703.5 MiB; itsm-dates: 1,000,000 events, peak 701.1 MiB; onboarding-changes: 1,000,000 events, peak 801.4 MiB | confirmed for these logs |
| CONFORMANCE_CHECK_PAIRS_PER_FORM 100,000 | largest used 52 of 100,000; left out: none | confirmed for these logs |
| CONFORMANCE_CHECK_PAIRS_PER_RESULT 10,000,000 | largest used 4,086 of 10,000,000; left out: none | confirmed for these logs |
| CONFORMANCE_ALIGNMENT_SIZE_PER_FORM 1,000,000 | largest used 336 of 1,000,000; left out: none | confirmed for these logs |
| CONFORMANCE_ALIGNMENT_SIZE_PER_RESULT 20,000,000 | largest used 1,200,108 of 20,000,000; left out: none | confirmed for these logs |
| CONFORMANCE_MAX_DEVIATION_ROWS 500,000 | few forms, at the limit: 500,000 rows, check 5.70 s, peak 765.2 MiB; past it: failed (too_many_deviations), 0.47 s to the failure, peak 607.5 MiB<br>many forms, at the limit: 499,500 rows, check 7.01 s, peak 720.3 MiB; past it: failed (too_many_deviations), 1.48 s to the failure, peak 617.2 MiB | confirmed for these two logs |
| CONFORMANCE_LEASE_SECONDS 600 | as built, 22 attempts: longest time between two renewals (the start and the end of an attempt count as one) 4.3 s; longest single alignment 0.4 s; each against 600 s | confirmed for these runs |
| Renewal inside one form | lease 5 s and interval 0: 10 renewals inside one alignment of 457.4 ms | the progress report renews inside one form; this says nothing about 600 s |
| CONFORMANCE_MAX_ATTEMPTS 3 | nothing | not measured: no benchmark measures it |
| Every ceiling | nothing | not measured: no run at a ceiling |

## Log: itsm-changes

1,000,000 events, seed 1000000, change rate 0.2, no planted change, dates only: False. SHA-256 `ebc2bb084b854bb795c154f78b68df46d4aacf4ff3b795ddb5fc25c261749905`. Model: itsm. Checksums: 200a3810a3fb; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 470 | 386 | 382 | 386 | 10.0 |
| model_ms | 0 | 1 | 1 | 1 | 0.0 |
| forms_ms | 250 | 209 | 277 | 250 | 6.2 |
| checks_ms | 8 | 8 | 25 | 8 | 0.2 |
| alignments_ms | 48 | 52 | 93 | 52 | 1.3 |
| verification_ms | 593 | 599 | 756 | 599 | 15.6 |
| serialization_ms | 259 | 278 | 278 | 278 | 6.4 |
| persistence_ms | 2386 | 2310 | 2527 | 2386 | 59.3 |
| end_to_end_ms | 4024 | 3852 | 4351 | 4024 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 730.2 | 127.6 | [1.28, 0.95, 0.69] | [1.25, 0.95, 0.69] |
| 2 | 739.9 | 127.5 | [1.25, 0.95, 0.69] | [1.23, 0.95, 0.69] |
| 3 | 711.0 | 127.7 | [1.37, 0.99, 0.71] | [1.42, 1.0, 0.71] |

Cases 175,393; forms 1,152 (with several orders 493); pairs 2,720 (largest form 14); conforming 99,178, deviating 32,974, undetermined for order 43,241, for limit 0.
Deviating forms 1,096; not listed 0 (form 0, result 0). Alignment size used 96,192; largest aligned 171.

**Deviation rows:** 40,079. Building the tables (`assemble`): peak at its end 659.6 MiB, at its start 658.4 MiB; of it the deviation rows 4.2 ms, peak 659.6 MiB. Writing them: 307.5 ms. Table 9.9 MB, of it indexes 6.7 MB.

| Alignment | ms | size | nodes_reached | node_visits | cost |
| --- | --- | --- | --- | --- | --- |
| most time | 0.3 | 81 | 21 | 29 | 1 |
| most nodes | 0.0 | 108 | 59 | 71 | 2 |

Nodes reached against size: median 0.256, largest 0.556.

Stored result, highest of the runs: 65.3 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 8 | 8192 | 8192 | 32768 | 49152 |
| conformance_case | 175393 | 14221312 | 32768 | 40443904 | 54697984 |
| conformance_deviation | 40079 | 3211264 | 32768 | 6684672 | 9928704 |
| conformance_form | 1152 | 491520 | 32768 | 65536 | 589824 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 16384 |
| conformance_activity | uq_conformance_activity_activity | 16384 |
| conformance_case | ix_conformance_case_form | 15089664 |
| conformance_case | ix_conformance_case_verdict | 16613376 |
| conformance_case | pk_conformance_case | 8740864 |
| conformance_deviation | ix_conformance_deviation_activity | 4669440 |
| conformance_deviation | pk_conformance_deviation | 2015232 |
| conformance_form | pk_conformance_form | 65536 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 2.1 | 1.3 | 1.2 | 1.3 | 8 | 1093 | 200 |
| activities.middle | 1.5 | 1.2 | 1.1 | 1.2 | 4 | 558 | 200 |
| activities.deviating.first | 1.8 | 1.2 | 1.1 | 1.2 | 8 | 1093 | 200 |
| activities.deviating.middle | 1.3 | 1.2 | 1.1 | 1.2 | 4 | 558 | 200 |
| activities.not_deviating.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| activities.in_model.first | 1.2 | 1.2 | 1.2 | 1.2 | 8 | 1093 | 200 |
| activities.in_model.middle | 1.1 | 1.1 | 1.1 | 1.1 | 4 | 558 | 200 |
| activities.not_in_model.first | 1.2 | 1.1 | 1.4 | 1.2 | 0 | 31 | 200 |
| activities.in_log.first | 1.2 | 1.1 | 1.5 | 1.2 | 8 | 1093 | 200 |
| activities.in_log.middle | 1.2 | 1.1 | 1.1 | 1.1 | 4 | 558 | 200 |
| activities.not_in_log.first | 1.0 | 1.0 | 1.1 | 1.0 | 0 | 31 | 200 |
| forms.first | 2.6 | 2.6 | 2.6 | 2.6 | 100 | 31125 | 200 |
| forms.middle | 2.6 | 2.5 | 2.5 | 2.5 | 100 | 33570 | 200 |
| forms.conforming.first | 1.8 | 1.8 | 1.8 | 1.8 | 30 | 10760 | 200 |
| forms.conforming.middle | 2.1 | 1.7 | 2.0 | 2.0 | 15 | 5766 | 200 |
| forms.deviating.first | 2.8 | 2.4 | 2.5 | 2.5 | 100 | 30629 | 200 |
| forms.deviating.middle | 2.4 | 2.4 | 2.4 | 2.4 | 100 | 33497 | 200 |
| forms.undetermined.first | 1.6 | 1.8 | 1.6 | 1.6 | 26 | 9177 | 200 |
| forms.undetermined.middle | 1.6 | 1.6 | 1.6 | 1.6 | 13 | 4907 | 200 |
| forms.reason_order.first | 1.7 | 1.7 | 1.6 | 1.7 | 26 | 9177 | 200 |
| forms.reason_order.middle | 1.6 | 1.6 | 1.6 | 1.6 | 13 | 4907 | 200 |
| forms.reason_limit.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.3 | 1.3 | 1.2 | 1.3 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 1.7 | 1.7 | 1.7 | 1.7 | 28 | 8772 | 200 |
| forms.may_be_incomplete.middle | 1.6 | 1.7 | 1.6 | 1.6 | 14 | 4558 | 200 |
| forms.not_listed_form.first | 1.2 | 1.3 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.not_listed_result.first | 1.3 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.order_dependent.first | 2.3 | 2.4 | 2.6 | 2.4 | 100 | 31080 | 200 |
| forms.order_dependent.middle | 2.4 | 2.3 | 2.4 | 2.4 | 100 | 33158 | 200 |
| cases.first | 2.4 | 2.4 | 3.2 | 2.4 | 100 | 32182 | 200 |
| cases.middle | 2.6 | 2.5 | 3.3 | 2.6 | 100 | 32010 | 200 |
| cases.conforming.first | 2.3 | 2.3 | 2.9 | 2.3 | 100 | 32249 | 200 |
| cases.conforming.middle | 2.3 | 2.3 | 3.8 | 2.3 | 100 | 32142 | 200 |
| cases.deviating.first | 2.8 | 2.8 | 2.9 | 2.8 | 100 | 32022 | 200 |
| cases.deviating.middle | 2.9 | 3.0 | 3.6 | 3.0 | 100 | 31557 | 200 |
| cases.undetermined.first | 2.3 | 2.3 | 2.8 | 2.3 | 100 | 32341 | 200 |
| cases.undetermined.middle | 2.2 | 2.3 | 2.8 | 2.3 | 100 | 32218 | 200 |
| cases.without_steps.first | 1.1 | 1.2 | 1.4 | 1.2 | 0 | 31 | 200 |
| cases.reason_order.first | 2.2 | 2.2 | 2.4 | 2.2 | 100 | 32341 | 200 |
| cases.reason_order.middle | 2.2 | 2.3 | 2.8 | 2.3 | 100 | 32218 | 200 |
| cases.reason_limit.first | 6.3 | 5.6 | 6.6 | 6.3 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 6.7 | 5.5 | 6.4 | 6.4 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 6.5 | 5.4 | 6.6 | 6.5 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 2.5 | 2.5 | 3.1 | 2.5 | 100 | 30249 | 200 |
| cases.may_be_incomplete.middle | 2.8 | 2.6 | 3.7 | 2.8 | 100 | 30310 | 200 |
| cases.not_listed_form.first | 1.4 | 1.5 | 1.5 | 1.5 | 0 | 31 | 200 |
| cases.not_listed_result.first | 1.3 | 1.3 | 1.4 | 1.3 | 0 | 31 | 200 |
| cases.with_other_events.first | 5.5 | 5.1 | 6.1 | 5.5 | 0 | 31 | 200 |
| cases.activity_extra.first | 3.0 | 3.0 | 3.6 | 3.0 | 100 | 32177 | 200 |
| cases.activity_extra.middle | 3.0 | 3.1 | 3.2 | 3.1 | 100 | 32232 | 200 |
| cases.activity_missing.first | 3.0 | 2.9 | 3.2 | 3.0 | 100 | 30839 | 200 |
| cases.activity_missing.middle | 3.2 | 3.0 | 3.4 | 3.2 | 100 | 30955 | 200 |
| cases.by_id.first | 1.6 | 1.6 | 1.7 | 1.6 | 1 | 342 | 200 |
| cases.one_form.first | 1.8 | 2.0 | 1.9 | 1.9 | 2 | 694 | 200 |
| cases.one_form.middle | 1.7 | 1.9 | 2.2 | 1.9 | 1 | 362 | 200 |
| form.first | 1.3 | 1.3 | 1.5 | 1.3 | 0 | 398 | 200 |
| form_steps.first | 1.4 | 1.5 | 2.5 | 1.5 | 14 | 693 | 200 |
| form_steps.middle | 1.4 | 1.4 | 1.6 | 1.4 | 7 | 353 | 200 |
| alignment.first | 1.3 | 1.3 | 1.4 | 1.3 | 14 | 981 | 200 |
| alignment.middle | 1.3 | 1.3 | 1.3 | 1.3 | 7 | 500 | 200 |
| deviations.first | 1.1 | 1.2 | 1.5 | 1.2 | 2 | 249 | 200 |
| deviations.middle | 1.1 | 1.2 | 1.3 | 1.2 | 1 | 140 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.5 | 65.3 | 65.3 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.2 | 3.7 | 3.7 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.1 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.first | 15 | 2.6 | 4.3 | 4.3 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 1.8 | 2.3 | 2.3 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 2.5 | 3.3 | 3.3 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 1.7 | 2.1 | 2.1 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 1.7 | 2.1 | 2.1 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 1.7 | 2.1 | 2.1 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 2.5 | 2.8 | 2.8 | fewer than 20 requests (15) |
| cases.first | 15 | 2.4 | 5.5 | 5.5 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 2.3 | 4.2 | 4.2 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 2.8 | 3.8 | 3.8 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 2.4 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 1.9 | 1.9 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 2.4 | 2.7 | 2.7 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 6.2 | 7.3 | 7.3 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 6.2 | 7.9 | 7.9 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 6.1 | 7.3 | 7.3 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 2.5 | 3.6 | 3.6 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 1.5 | 2.1 | 2.1 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 1.3 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 5.7 | 6.7 | 6.7 | fewer than 20 requests (15) |
| cases.activity_extra.first | 15 | 3.0 | 5.2 | 5.2 | fewer than 20 requests (15) |
| cases.activity_missing.first | 15 | 3.0 | 3.7 | 3.7 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.6 | 2.2 | 2.2 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 1.8 | 2.5 | 2.5 | fewer than 20 requests (15) |
| form.first | 15 | 1.3 | 1.7 | 1.7 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.5 | 2.9 | 2.9 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.4 | 2.2 | 2.2 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.4 | 2.1 | 2.1 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.042 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.037 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_limit | 5.867 | Parallel Seq Scan on conformance_case |
| cases.limit_scope_form | 5.689 | Parallel Seq Scan on conformance_case |
| cases.limit_scope_result | 5.737 | Parallel Seq Scan on conformance_case |
| cases.may_be_incomplete | 0.257 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.not_listed_form | 0.141 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.not_listed_result | 0.064 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.with_other_events | 4.037 | Parallel Seq Scan on conformance_case |
| cases.activity_extra | 0.422 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.activity_missing | 0.521 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.by_id | 0.008 | Index Scan using pk_conformance_case on conformance_case |
| forms | 0.379 | Seq Scan on conformance_form |
| forms.reason_order | 0.061 | Seq Scan on conformance_form |
| forms.reason_limit | 0.049 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.05 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.047 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.059 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.059 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.063 | Seq Scan on conformance_form |

## Log: o2c-changes

1,000,000 events, seed 1000000, change rate 0.2, no planted change, dates only: False. SHA-256 `31273b4db5385f55dd6e30498e3ca777dae75f184ede68040a844a62585da840`. Model: o2c. Checksums: eaed77bbce95; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 409 | 349 | 336 | 349 | 11.0 |
| model_ms | 1 | 1 | 1 | 1 | 0.0 |
| forms_ms | 190 | 226 | 211 | 211 | 6.9 |
| checks_ms | 2 | 2 | 3 | 2 | 0.1 |
| alignments_ms | 32 | 28 | 32 | 32 | 0.9 |
| verification_ms | 597 | 536 | 551 | 551 | 16.9 |
| serialization_ms | 229 | 203 | 198 | 203 | 6.4 |
| persistence_ms | 2095 | 1823 | 1717 | 1823 | 57.4 |
| end_to_end_ms | 3568 | 3177 | 3057 | 3177 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 693.3 | 127.5 | [1.48, 1.05, 0.74] | [1.68, 1.1, 0.75] |
| 2 | 685.2 | 127.5 | [1.68, 1.1, 0.75] | [1.62, 1.1, 0.76] |
| 3 | 703.5 | 125.4 | [1.57, 1.1, 0.76] | [1.57, 1.1, 0.76] |

Cases 136,423; forms 452 (with several orders 0); pairs 0 (largest form 0); conforming 109,979, deviating 26,444, undetermined for order 0, for limit 0.
Deviating forms 436; not listed 0 (form 0, result 0). Alignment size used 31,840; largest aligned 112.

**Deviation rows:** 32,770. Building the tables (`assemble`): peak at its end 660.0 MiB, at its start 659.1 MiB; of it the deviation rows 3.8 ms, peak 660.0 MiB. Writing them: 271.0 ms. Table 7.9 MB, of it indexes 5.2 MB.

| Alignment | ms | size | nodes_reached | node_visits | cost |
| --- | --- | --- | --- | --- | --- |
| most time | 0.1 | 56 | 27 | 35 | 2 |
| most nodes | 0.0 | 64 | 39 | 47 | 2 |

Nodes reached against size: median 0.276, largest 0.875.

Stored result, highest of the runs: 50.8 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 9 | 8192 | 8192 | 32768 | 49152 |
| conformance_case | 136423 | 10551296 | 32768 | 31940608 | 42524672 |
| conformance_deviation | 32770 | 2686976 | 32768 | 5152768 | 7872512 |
| conformance_form | 452 | 245760 | 32768 | 40960 | 319488 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 16384 |
| conformance_activity | uq_conformance_activity_activity | 16384 |
| conformance_case | ix_conformance_case_form | 11878400 |
| conformance_case | ix_conformance_case_verdict | 13262848 |
| conformance_case | pk_conformance_case | 6799360 |
| conformance_deviation | ix_conformance_deviation_activity | 3497984 |
| conformance_deviation | pk_conformance_deviation | 1654784 |
| conformance_form | pk_conformance_form | 40960 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 1.3 | 1.3 | 1.4 | 1.3 | 9 | 1260 | 200 |
| activities.middle | 1.2 | 1.4 | 1.2 | 1.2 | 5 | 715 | 200 |
| activities.deviating.first | 1.1 | 1.3 | 1.1 | 1.1 | 9 | 1260 | 200 |
| activities.deviating.middle | 1.3 | 1.1 | 1.1 | 1.1 | 5 | 715 | 200 |
| activities.not_deviating.first | 1.1 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| activities.in_model.first | 1.1 | 1.1 | 1.1 | 1.1 | 9 | 1260 | 200 |
| activities.in_model.middle | 1.2 | 1.1 | 1.2 | 1.2 | 5 | 715 | 200 |
| activities.not_in_model.first | 1.1 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| activities.in_log.first | 1.2 | 1.1 | 1.1 | 1.1 | 9 | 1260 | 200 |
| activities.in_log.middle | 1.1 | 1.1 | 1.1 | 1.1 | 5 | 715 | 200 |
| activities.not_in_log.first | 1.1 | 1.1 | 1.2 | 1.1 | 0 | 31 | 200 |
| forms.first | 2.4 | 2.5 | 2.4 | 2.4 | 100 | 33898 | 200 |
| forms.middle | 2.4 | 2.3 | 2.4 | 2.4 | 100 | 37902 | 200 |
| forms.conforming.first | 1.6 | 1.6 | 1.7 | 1.6 | 16 | 6571 | 200 |
| forms.conforming.middle | 1.6 | 1.6 | 1.5 | 1.6 | 8 | 3763 | 200 |
| forms.deviating.first | 2.3 | 2.3 | 2.3 | 2.3 | 100 | 33792 | 200 |
| forms.deviating.middle | 2.4 | 2.4 | 2.4 | 2.4 | 100 | 37845 | 200 |
| forms.undetermined.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.reason_order.first | 1.3 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| forms.reason_limit.first | 1.1 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.3 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 1.5 | 1.5 | 1.5 | 1.5 | 10 | 3279 | 200 |
| forms.may_be_incomplete.middle | 1.6 | 1.5 | 1.5 | 1.5 | 5 | 1751 | 200 |
| forms.not_listed_form.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.not_listed_result.first | 1.3 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| forms.order_dependent.first | 1.3 | 1.6 | 1.1 | 1.3 | 0 | 31 | 200 |
| cases.first | 2.4 | 2.5 | 2.8 | 2.5 | 100 | 34316 | 200 |
| cases.middle | 2.3 | 2.6 | 2.4 | 2.4 | 100 | 34077 | 200 |
| cases.conforming.first | 2.2 | 2.3 | 2.2 | 2.2 | 100 | 34253 | 200 |
| cases.conforming.middle | 2.3 | 2.2 | 2.2 | 2.2 | 100 | 34392 | 200 |
| cases.deviating.first | 2.7 | 2.7 | 2.7 | 2.7 | 100 | 33901 | 200 |
| cases.deviating.middle | 2.7 | 2.8 | 2.7 | 2.7 | 100 | 34249 | 200 |
| cases.undetermined.first | 1.2 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.without_steps.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.reason_order.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.reason_limit.first | 1.2 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 1.2 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 2.4 | 2.5 | 2.3 | 2.4 | 100 | 31204 | 200 |
| cases.may_be_incomplete.middle | 4.0 | 3.8 | 3.5 | 3.8 | 100 | 31379 | 200 |
| cases.not_listed_form.first | 1.2 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.not_listed_result.first | 1.4 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.with_other_events.first | 2.5 | 2.5 | 2.5 | 2.5 | 100 | 34316 | 200 |
| cases.with_other_events.middle | 2.5 | 2.4 | 2.5 | 2.5 | 100 | 34176 | 200 |
| cases.activity_extra.first | 3.0 | 3.9 | 2.8 | 3.0 | 100 | 34725 | 200 |
| cases.activity_extra.middle | 2.9 | 3.2 | 3.0 | 3.0 | 100 | 34688 | 200 |
| cases.activity_missing.first | 2.7 | 2.8 | 2.7 | 2.7 | 100 | 32819 | 200 |
| cases.activity_missing.middle | 3.0 | 2.9 | 2.8 | 2.9 | 100 | 32954 | 200 |
| cases.by_id.first | 1.5 | 2.1 | 1.6 | 1.6 | 1 | 364 | 200 |
| cases.one_form.first | 2.4 | 2.3 | 2.4 | 2.4 | 100 | 32892 | 200 |
| cases.one_form.middle | 2.3 | 2.5 | 2.3 | 2.3 | 100 | 32892 | 200 |
| form.first | 1.3 | 1.3 | 1.3 | 1.3 | 0 | 553 | 200 |
| form_steps.first | 1.7 | 1.5 | 1.5 | 1.5 | 15 | 873 | 200 |
| form_steps.middle | 1.6 | 1.4 | 1.4 | 1.4 | 8 | 508 | 200 |
| alignment.first | 1.3 | 1.3 | 1.3 | 1.3 | 13 | 998 | 200 |
| alignment.middle | 1.2 | 1.3 | 1.2 | 1.2 | 7 | 575 | 200 |
| deviations.first | 1.1 | 1.1 | 1.1 | 1.1 | 3 | 365 | 200 |
| deviations.middle | 1.1 | 1.1 | 1.1 | 1.1 | 2 | 254 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.3 | 83.0 | 83.0 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.1 | 1.4 | 1.4 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.1 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.1 | 1.3 | 1.3 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.1 | 1.2 | 1.2 | fewer than 20 requests (15) |
| forms.first | 15 | 2.4 | 3.9 | 3.9 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 1.6 | 2.0 | 2.0 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 2.3 | 2.5 | 2.5 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.1 | 1.2 | 1.2 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 1.5 | 1.9 | 1.9 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 1.3 | 2.2 | 2.2 | fewer than 20 requests (15) |
| cases.first | 15 | 2.6 | 3.8 | 3.8 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 2.3 | 2.6 | 2.6 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 2.7 | 2.9 | 2.9 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 1.2 | 1.2 | 1.2 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 1.1 | 1.2 | 1.2 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 2.4 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 1.3 | 2.2 | 2.2 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 1.3 | 1.7 | 1.7 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 2.5 | 4.8 | 4.8 | fewer than 20 requests (15) |
| cases.activity_extra.first | 15 | 3.0 | 4.7 | 4.7 | fewer than 20 requests (15) |
| cases.activity_missing.first | 15 | 2.7 | 3.2 | 3.2 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.6 | 2.4 | 2.4 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 2.4 | 2.8 | 2.8 | fewer than 20 requests (15) |
| form.first | 15 | 1.3 | 1.5 | 1.5 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.6 | 2.1 | 2.1 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.3 | 1.8 | 1.8 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.1 | 1.8 | 1.8 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.04 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.013 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_limit | 0.007 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_form | 0.009 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_result | 0.008 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.may_be_incomplete | 0.299 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.not_listed_form | 0.068 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.not_listed_result | 0.036 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.with_other_events | 0.027 | Index Scan using pk_conformance_case on conformance_case |
| cases.activity_extra | 0.505 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.activity_missing | 0.607 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.by_id | 0.009 | Index Scan using pk_conformance_case on conformance_case |
| forms | 0.181 | Seq Scan on conformance_form |
| forms.reason_order | 0.029 | Seq Scan on conformance_form |
| forms.reason_limit | 0.028 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.026 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.032 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.034 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.034 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.032 | Seq Scan on conformance_form |

## Log: itsm-dates

1,000,000 events, seed 1000000, change rate None, no planted change, dates only: True. SHA-256 `4dc3383ddb83ff29dcb1270a4ecf4f0c9ae3c37b60d4568397c000fd1f239df7`. Model: itsm. Checksums: adcc22dd97a0; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 432 | 371 | 390 | 390 | 11.7 |
| model_ms | 1 | 0 | 0 | 0 | 0.0 |
| forms_ms | 235 | 289 | 233 | 235 | 7.0 |
| checks_ms | 4 | 4 | 5 | 4 | 0.1 |
| alignments_ms | 21 | 19 | 18 | 19 | 0.6 |
| verification_ms | 521 | 494 | 456 | 494 | 14.8 |
| serialization_ms | 216 | 231 | 214 | 216 | 6.5 |
| persistence_ms | 1903 | 1927 | 2019 | 1927 | 57.6 |
| end_to_end_ms | 3344 | 3343 | 3343 | 3343 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 676.4 | 125.4 | [1.88, 1.21, 0.81] | [1.88, 1.21, 0.81] |
| 2 | 701.1 | 125.4 | [1.81, 1.21, 0.81] | [1.75, 1.21, 0.81] |
| 3 | 686.9 | 125.4 | [1.75, 1.21, 0.81] | [1.69, 1.2, 0.82] |

Cases 176,920; forms 276 (with several orders 276); pairs 4,086 (largest form 52); conforming 0, deviating 1, undetermined for order 176,919, for limit 0.
Deviating forms 1; not listed 0 (form 0, result 0). Alignment size used 36; largest aligned 36.

**Deviation rows:** 3. Building the tables (`assemble`): peak at its end 642.2 MiB, at its start 641.0 MiB; of it the deviation rows 2.3 ms, peak 642.2 MiB. Writing them: 2.1 ms. Table 0.0 MB, of it indexes 0.0 MB.

| Alignment | ms | size | nodes_reached | node_visits | cost |
| --- | --- | --- | --- | --- | --- |
| most time | 0.1 | 36 | 24 | 30 | 3 |
| most nodes | 0.1 | 36 | 24 | 30 | 3 |

Nodes reached against size: median 0.667, largest 0.667.

Stored result, highest of the runs: 50.5 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 8 | 8192 | 8192 | 32768 | 49152 |
| conformance_case | 176920 | 15269888 | 32768 | 34865152 | 50167808 |
| conformance_deviation | 3 | 8192 | 8192 | 32768 | 49152 |
| conformance_form | 276 | 57344 | 32768 | 32768 | 122880 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 16384 |
| conformance_activity | uq_conformance_activity_activity | 16384 |
| conformance_case | ix_conformance_case_form | 15581184 |
| conformance_case | ix_conformance_case_verdict | 10469376 |
| conformance_case | pk_conformance_case | 8814592 |
| conformance_deviation | ix_conformance_deviation_activity | 16384 |
| conformance_deviation | pk_conformance_deviation | 16384 |
| conformance_form | pk_conformance_form | 32768 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 1.4 | 1.4 | 1.6 | 1.4 | 8 | 1015 | 200 |
| activities.middle | 1.5 | 1.3 | 1.3 | 1.3 | 4 | 522 | 200 |
| activities.deviating.first | 1.5 | 1.2 | 1.2 | 1.2 | 3 | 399 | 200 |
| activities.deviating.middle | 1.3 | 1.1 | 1.2 | 1.2 | 2 | 270 | 200 |
| activities.not_deviating.first | 1.5 | 1.1 | 1.2 | 1.2 | 5 | 646 | 200 |
| activities.not_deviating.middle | 1.6 | 1.2 | 1.4 | 1.4 | 3 | 401 | 200 |
| activities.in_model.first | 1.5 | 1.2 | 1.2 | 1.2 | 8 | 1015 | 200 |
| activities.in_model.middle | 1.3 | 1.1 | 1.4 | 1.3 | 4 | 522 | 200 |
| activities.not_in_model.first | 1.2 | 1.0 | 1.3 | 1.2 | 0 | 31 | 200 |
| activities.in_log.first | 1.2 | 1.1 | 1.1 | 1.1 | 8 | 1015 | 200 |
| activities.in_log.middle | 1.4 | 1.1 | 1.1 | 1.1 | 4 | 522 | 200 |
| activities.not_in_log.first | 1.3 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.first | 2.9 | 2.4 | 2.6 | 2.6 | 100 | 32005 | 200 |
| forms.middle | 2.7 | 2.2 | 2.4 | 2.4 | 100 | 34455 | 200 |
| forms.conforming.first | 1.6 | 1.2 | 1.3 | 1.3 | 0 | 31 | 200 |
| forms.deviating.first | 1.6 | 1.4 | 1.4 | 1.4 | 1 | 274 | 200 |
| forms.undetermined.first | 2.6 | 2.2 | 2.3 | 2.3 | 100 | 32005 | 200 |
| forms.undetermined.middle | 3.4 | 2.3 | 2.4 | 2.4 | 100 | 34419 | 200 |
| forms.reason_order.first | 2.9 | 2.2 | 2.3 | 2.3 | 100 | 32005 | 200 |
| forms.reason_order.middle | 2.3 | 2.3 | 2.6 | 2.3 | 100 | 34419 | 200 |
| forms.reason_limit.first | 1.5 | 1.2 | 1.5 | 1.5 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.2 | 1.2 | 1.6 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.5 | 1.2 | 1.3 | 1.3 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 1.5 | 1.4 | 1.5 | 1.5 | 1 | 274 | 200 |
| forms.not_listed_form.first | 1.5 | 1.2 | 1.4 | 1.4 | 0 | 31 | 200 |
| forms.not_listed_result.first | 1.2 | 1.1 | 1.3 | 1.2 | 0 | 31 | 200 |
| forms.order_dependent.first | 2.3 | 2.2 | 2.3 | 2.3 | 100 | 32005 | 200 |
| forms.order_dependent.middle | 2.4 | 2.4 | 2.4 | 2.4 | 100 | 34455 | 200 |
| cases.first | 2.7 | 2.3 | 2.5 | 2.5 | 100 | 31860 | 200 |
| cases.middle | 2.7 | 2.3 | 2.4 | 2.4 | 100 | 31765 | 200 |
| cases.conforming.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.deviating.first | 2.0 | 1.6 | 1.7 | 1.7 | 1 | 290 | 200 |
| cases.undetermined.first | 2.8 | 2.2 | 2.3 | 2.3 | 100 | 31860 | 200 |
| cases.undetermined.middle | 2.7 | 2.5 | 2.4 | 2.5 | 100 | 31747 | 200 |
| cases.without_steps.first | 1.4 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| cases.reason_order.first | 2.9 | 2.4 | 2.5 | 2.5 | 100 | 31860 | 200 |
| cases.reason_order.middle | 3.1 | 2.4 | 2.4 | 2.4 | 100 | 31747 | 200 |
| cases.reason_limit.first | 7.7 | 6.6 | 6.7 | 6.7 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 7.3 | 6.2 | 6.2 | 6.2 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 7.1 | 6.0 | 5.8 | 6.0 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 1.9 | 1.8 | 1.7 | 1.8 | 1 | 290 | 200 |
| cases.not_listed_form.first | 1.5 | 1.4 | 1.3 | 1.4 | 0 | 31 | 200 |
| cases.not_listed_result.first | 1.4 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.with_other_events.first | 5.9 | 4.9 | 5.1 | 5.1 | 0 | 31 | 200 |
| cases.activity_missing.first | 2.3 | 1.9 | 2.2 | 2.2 | 1 | 290 | 200 |
| cases.by_id.first | 2.2 | 1.6 | 1.6 | 1.6 | 1 | 341 | 200 |
| cases.one_form.first | 2.1 | 1.7 | 1.9 | 1.9 | 1 | 390 | 200 |
| form.first | 2.0 | 1.2 | 1.6 | 1.6 | 0 | 390 | 200 |
| form_steps.first | 1.9 | 1.4 | 2.2 | 1.9 | 14 | 690 | 200 |
| form_steps.middle | 1.9 | 1.4 | 1.5 | 1.5 | 7 | 350 | 200 |
| alignment.first | 2.1 | 1.4 | 1.3 | 1.4 | 5 | 376 | 200 |
| alignment.middle | 1.4 | 1.3 | 1.3 | 1.3 | 3 | 231 | 200 |
| deviations.first | 1.3 | 1.2 | 1.3 | 1.3 | 3 | 360 | 200 |
| deviations.middle | 1.2 | 1.2 | 1.2 | 1.2 | 2 | 244 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.4 | 62.0 | 62.0 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.3 | 2.1 | 2.1 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.2 | 2.0 | 2.0 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.3 | 2.4 | 2.4 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.first | 15 | 2.7 | 5.0 | 5.0 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 1.3 | 2.9 | 2.9 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 1.4 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 2.3 | 3.0 | 3.0 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 2.4 | 3.8 | 3.8 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.4 | 2.5 | 2.5 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.4 | 1.8 | 1.8 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.3 | 2.5 | 2.5 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 1.5 | 2.0 | 2.0 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.4 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 2.3 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.first | 15 | 2.5 | 4.9 | 4.9 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 1.6 | 2.1 | 2.1 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 2.3 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 2.7 | 30.8 | 30.8 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 6.9 | 9.8 | 9.8 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 6.4 | 8.3 | 8.3 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 6.1 | 7.3 | 7.3 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 1.8 | 2.6 | 2.6 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 1.4 | 2.0 | 2.0 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 1.3 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 5.5 | 6.5 | 6.5 | fewer than 20 requests (15) |
| cases.activity_missing.first | 15 | 2.2 | 3.6 | 3.6 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.7 | 2.5 | 2.5 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 2.0 | 2.3 | 2.3 | fewer than 20 requests (15) |
| form.first | 15 | 1.5 | 2.5 | 2.5 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.8 | 2.7 | 2.7 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.5 | 2.6 | 2.6 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.3 | 2.0 | 2.0 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.036 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.037 | Index Scan using pk_conformance_case on conformance_case |
| cases.reason_limit | 7.637 | Parallel Seq Scan on conformance_case |
| cases.limit_scope_form | 6.637 | Parallel Seq Scan on conformance_case |
| cases.limit_scope_result | 5.379 | Parallel Seq Scan on conformance_case |
| cases.may_be_incomplete | 0.013 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.not_listed_form | 0.043 | Index Scan using ix_conformance_case_verdict on conformance_case; Seq Scan on conformance_form |
| cases.not_listed_result | 0.021 | Index Scan using ix_conformance_case_verdict on conformance_case; Seq Scan on conformance_form |
| cases.with_other_events | 4.142 | Parallel Seq Scan on conformance_case |
| cases.activity_missing | 0.048 | Seq Scan on conformance_deviation; Index Scan using pk_conformance_case on conformance_case |
| cases.by_id | 0.011 | Index Scan using pk_conformance_case on conformance_case |
| forms | 0.124 | Seq Scan on conformance_form |
| forms.reason_order | 0.111 | Seq Scan on conformance_form |
| forms.reason_limit | 0.018 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.017 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.017 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.016 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.017 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.017 | Seq Scan on conformance_form |

## Log: onboarding-changes

1,000,000 events, seed 1000000, change rate 1.0, no planted change, dates only: False. SHA-256 `3b9d316ed5ea6f4301fc783c25ecb5ef98b71c5b1c9cc15bb7db5c1e72a70692`. Model: onboarding. Checksums: 2fa7f39b6e62; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 486 | 392 | 395 | 395 | 9.5 |
| model_ms | 1 | 1 | 1 | 1 | 0.0 |
| forms_ms | 197 | 159 | 214 | 197 | 4.7 |
| checks_ms | 16 | 16 | 18 | 16 | 0.4 |
| alignments_ms | 158 | 156 | 155 | 156 | 3.7 |
| verification_ms | 764 | 705 | 651 | 705 | 16.8 |
| serialization_ms | 360 | 330 | 310 | 330 | 7.9 |
| persistence_ms | 2217 | 2422 | 2399 | 2399 | 57.8 |
| end_to_end_ms | 4210 | 4192 | 4152 | 4192 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 691.0 | 125.4 | [1.53, 1.2, 0.83] | [1.49, 1.2, 0.83] |
| 2 | 801.4 | 127.6 | [1.53, 1.21, 0.83] | [1.57, 1.23, 0.84] |
| 3 | 754.3 | 125.6 | [1.57, 1.23, 0.84] | [1.52, 1.22, 0.84] |

Cases 118,633; forms 5,656 (with several orders 8); pairs 54 (largest form 13); conforming 19,504, deviating 99,129, undetermined for order 0, for limit 0.
Deviating forms 5,352; not listed 0 (form 0, result 0). Alignment size used 1,200,108; largest aligned 336.

**Deviation rows:** 115,126. Building the tables (`assemble`): peak at its end 643.7 MiB, at its start 640.7 MiB; of it the deviation rows 5.9 ms, peak 643.7 MiB. Writing them: 928.2 ms. Table 29.0 MB, of it indexes 19.5 MB.

| Alignment | ms | size | nodes_reached | node_visits | cost |
| --- | --- | --- | --- | --- | --- |
| most time | 0.2 | 252 | 42 | 53 | 1 |
| most nodes | 0.0 | 252 | 103 | 115 | 2 |

Nodes reached against size: median 0.133, largest 0.962.

Stored result, highest of the runs: 63.1 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 8 | 8192 | 8192 | 32768 | 49152 |
| conformance_case | 118633 | 9437184 | 32768 | 22110208 | 31580160 |
| conformance_deviation | 115126 | 9502720 | 32768 | 19505152 | 29040640 |
| conformance_form | 5656 | 2031616 | 32768 | 245760 | 2310144 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 16384 |
| conformance_activity | uq_conformance_activity_activity | 16384 |
| conformance_case | ix_conformance_case_form | 8232960 |
| conformance_case | ix_conformance_case_verdict | 7954432 |
| conformance_case | pk_conformance_case | 5922816 |
| conformance_deviation | ix_conformance_deviation_activity | 13762560 |
| conformance_deviation | pk_conformance_deviation | 5742592 |
| conformance_form | pk_conformance_form | 245760 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 1.4 | 1.6 | 1.2 | 1.4 | 8 | 1177 | 200 |
| activities.middle | 1.3 | 1.5 | 1.2 | 1.3 | 4 | 598 | 200 |
| activities.deviating.first | 1.2 | 1.4 | 1.1 | 1.2 | 8 | 1177 | 200 |
| activities.deviating.middle | 1.2 | 1.1 | 1.1 | 1.1 | 4 | 598 | 200 |
| activities.not_deviating.first | 1.1 | 1.2 | 1.1 | 1.1 | 0 | 31 | 200 |
| activities.in_model.first | 1.1 | 1.3 | 1.2 | 1.2 | 8 | 1177 | 200 |
| activities.in_model.middle | 1.1 | 1.2 | 1.1 | 1.1 | 4 | 598 | 200 |
| activities.not_in_model.first | 1.1 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| activities.in_log.first | 1.1 | 1.2 | 1.1 | 1.1 | 8 | 1177 | 200 |
| activities.in_log.middle | 1.1 | 1.1 | 1.1 | 1.1 | 4 | 598 | 200 |
| activities.not_in_log.first | 1.1 | 1.1 | 1.2 | 1.1 | 0 | 31 | 200 |
| forms.first | 3.4 | 3.6 | 3.5 | 3.5 | 100 | 39000 | 200 |
| forms.middle | 3.1 | 3.4 | 3.2 | 3.2 | 100 | 43176 | 200 |
| forms.conforming.first | 2.5 | 2.6 | 2.6 | 2.6 | 100 | 41535 | 200 |
| forms.conforming.middle | 3.0 | 2.5 | 2.6 | 2.6 | 100 | 46029 | 200 |
| forms.deviating.first | 3.5 | 3.4 | 3.4 | 3.4 | 100 | 38759 | 200 |
| forms.deviating.middle | 3.0 | 3.1 | 3.0 | 3.0 | 100 | 43436 | 200 |
| forms.undetermined.first | 1.5 | 1.4 | 1.4 | 1.4 | 0 | 31 | 200 |
| forms.reason_order.first | 1.4 | 1.4 | 1.5 | 1.4 | 0 | 31 | 200 |
| forms.reason_limit.first | 1.3 | 1.3 | 1.9 | 1.3 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.3 | 1.4 | 2.5 | 1.4 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.3 | 1.3 | 2.0 | 1.3 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 2.5 | 2.4 | 3.7 | 2.5 | 100 | 39083 | 200 |
| forms.may_be_incomplete.middle | 2.1 | 2.1 | 3.2 | 2.1 | 62 | 25447 | 200 |
| forms.not_listed_form.first | 1.4 | 1.4 | 2.3 | 1.4 | 0 | 31 | 200 |
| forms.not_listed_result.first | 1.4 | 1.4 | 1.9 | 1.4 | 0 | 31 | 200 |
| forms.order_dependent.first | 1.6 | 1.6 | 2.3 | 1.6 | 8 | 3270 | 200 |
| forms.order_dependent.middle | 1.7 | 1.6 | 1.9 | 1.7 | 4 | 1671 | 200 |
| cases.first | 3.1 | 3.0 | 3.3 | 3.1 | 100 | 41840 | 200 |
| cases.middle | 3.1 | 3.1 | 3.5 | 3.1 | 100 | 41386 | 200 |
| cases.conforming.first | 2.8 | 2.6 | 2.6 | 2.6 | 100 | 41855 | 200 |
| cases.conforming.middle | 2.7 | 2.9 | 2.9 | 2.9 | 100 | 41929 | 200 |
| cases.deviating.first | 3.5 | 3.3 | 3.2 | 3.3 | 100 | 41664 | 200 |
| cases.deviating.middle | 3.3 | 3.3 | 3.1 | 3.3 | 100 | 41035 | 200 |
| cases.undetermined.first | 1.2 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.without_steps.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.reason_order.first | 1.3 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.reason_limit.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 2.6 | 2.8 | 2.6 | 2.6 | 100 | 38508 | 200 |
| cases.may_be_incomplete.middle | 2.6 | 2.7 | 2.7 | 2.7 | 100 | 38464 | 200 |
| cases.not_listed_form.first | 1.5 | 1.6 | 1.5 | 1.5 | 0 | 31 | 200 |
| cases.not_listed_result.first | 1.5 | 1.5 | 1.5 | 1.5 | 0 | 31 | 200 |
| cases.with_other_events.first | 4.1 | 4.2 | 4.0 | 4.1 | 0 | 31 | 200 |
| cases.activity_extra.first | 3.2 | 3.4 | 3.4 | 3.4 | 100 | 42563 | 200 |
| cases.activity_extra.middle | 3.9 | 3.8 | 4.9 | 3.9 | 100 | 42713 | 200 |
| cases.activity_missing.first | 3.0 | 3.4 | 3.1 | 3.1 | 100 | 39733 | 200 |
| cases.activity_missing.middle | 3.4 | 3.5 | 3.4 | 3.4 | 100 | 39139 | 200 |
| cases.by_id.first | 1.8 | 1.9 | 1.6 | 1.8 | 1 | 455 | 200 |
| cases.one_form.first | 1.9 | 2.0 | 1.8 | 1.9 | 2 | 840 | 200 |
| cases.one_form.middle | 1.8 | 1.9 | 1.9 | 1.9 | 1 | 435 | 200 |
| form.first | 1.3 | 1.3 | 1.3 | 1.3 | 0 | 552 | 200 |
| form_steps.first | 1.5 | 1.5 | 1.6 | 1.5 | 15 | 874 | 200 |
| form_steps.middle | 1.4 | 1.5 | 1.4 | 1.4 | 8 | 490 | 200 |
| alignment.first | 1.4 | 1.6 | 1.3 | 1.4 | 15 | 1183 | 200 |
| alignment.middle | 1.3 | 1.1 | 1.2 | 1.2 | 8 | 658 | 200 |
| deviations.first | 1.4 | 1.2 | 1.2 | 1.2 | 6 | 733 | 200 |
| deviations.middle | 1.2 | 1.2 | 1.2 | 1.2 | 3 | 386 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.4 | 62.7 | 62.7 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.2 | 2.6 | 2.6 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.1 | 1.5 | 1.5 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.1 | 1.3 | 1.3 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.1 | 1.7 | 1.7 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.1 | 1.4 | 1.4 | fewer than 20 requests (15) |
| forms.first | 15 | 3.6 | 5.4 | 5.4 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 2.5 | 3.1 | 3.1 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 3.4 | 3.5 | 3.5 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 1.4 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 1.4 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.3 | 2.9 | 2.9 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.4 | 3.6 | 3.6 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.3 | 7.1 | 7.1 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 2.6 | 6.8 | 6.8 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.5 | 2.4 | 2.4 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.4 | 2.1 | 2.1 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 1.7 | 6.6 | 6.6 | fewer than 20 requests (15) |
| cases.first | 15 | 3.2 | 5.1 | 5.1 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 2.7 | 3.2 | 3.2 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 3.3 | 28.8 | 28.8 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 1.3 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 2.0 | 2.0 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 2.6 | 3.2 | 3.2 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 1.5 | 2.2 | 2.2 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 1.5 | 1.7 | 1.7 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 4.1 | 5.2 | 5.2 | fewer than 20 requests (15) |
| cases.activity_extra.first | 15 | 3.3 | 4.4 | 4.4 | fewer than 20 requests (15) |
| cases.activity_missing.first | 15 | 3.1 | 3.4 | 3.4 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.8 | 2.0 | 2.0 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 1.9 | 2.9 | 2.9 | fewer than 20 requests (15) |
| form.first | 15 | 1.3 | 1.5 | 1.5 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.5 | 1.9 | 1.9 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.4 | 1.8 | 1.8 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.2 | 1.9 | 1.9 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.04 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.012 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_limit | 0.008 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_form | 0.008 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_result | 0.007 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.may_be_incomplete | 0.183 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.not_listed_form | 0.449 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.not_listed_result | 0.314 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.with_other_events | 4.064 | Seq Scan on conformance_case |
| cases.activity_extra | 0.234 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.activity_missing | 0.304 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.by_id | 0.009 | Index Scan using pk_conformance_case on conformance_case |
| forms | 1.975 | Seq Scan on conformance_form |
| forms.reason_order | 0.226 | Seq Scan on conformance_form |
| forms.reason_limit | 0.221 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.243 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.24 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.269 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.297 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.286 | Seq Scan on conformance_form |

## Log: parallel-instant

100,000 events, seed 100000, change rate None, no planted change, dates only: False. SHA-256 `26a69879b998033595099d924c76602d9b8c74ee60502c284f6a2caa937ad9e6`. Model: parallel. Checksums: 15a602d30366; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 48 | 46 | 49 | 48 | 8.0 |
| model_ms | 154 | 146 | 144 | 146 | 24.7 |
| forms_ms | 34 | 32 | 43 | 34 | 5.7 |
| checks_ms | 146 | 145 | 150 | 146 | 24.5 |
| alignments_ms | 31 | 31 | 33 | 31 | 5.2 |
| verification_ms | 75 | 77 | 77 | 77 | 12.6 |
| serialization_ms | 10 | 10 | 9 | 10 | 1.7 |
| persistence_ms | 94 | 99 | 97 | 97 | 15.9 |
| end_to_end_ms | 598 | 592 | 611 | 598 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 387.9 | 125.6 | [1.56, 1.24, 0.85] | [1.6, 1.25, 0.85] |
| 2 | 391.2 | 125.4 | [1.6, 1.25, 0.85] | [1.6, 1.25, 0.85] |
| 3 | 395.1 | 125.6 | [1.55, 1.24, 0.85] | [1.55, 1.24, 0.85] |

Cases 7,817; forms 15 (with several orders 14); pairs 61,440 (largest form 8,192); conforming 6,207, deviating 1,610, undetermined for order 0, for limit 0.
Deviating forms 14; not listed 13 (form 13, result 0). Alignment size used 16,384; largest aligned 16,384.

**Deviation rows:** 12. Building the tables (`assemble`): peak at its end 345.5 MiB, at its start 344.3 MiB; of it the deviation rows 1.7 ms, peak 345.5 MiB. Writing them: 1.1 ms. Table 0.0 MB, of it indexes 0.0 MB.

| Alignment | ms | size | nodes_reached | node_visits | cost |
| --- | --- | --- | --- | --- | --- |
| most time | 9.4 | 16384 | 16382 | 16395 | 12 |
| most nodes | 9.4 | 16384 | 16382 | 16395 | 12 |

Nodes reached against size: median 1.0, largest 1.0.

Stored result, highest of the runs: 3.2 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 13 | 8192 | 8192 | 32768 | 49152 |
| conformance_case | 7817 | 1114112 | 32768 | 1835008 | 2981888 |
| conformance_deviation | 12 | 8192 | 8192 | 32768 | 49152 |
| conformance_form | 15 | 8192 | 8192 | 16384 | 32768 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 16384 |
| conformance_activity | uq_conformance_activity_activity | 16384 |
| conformance_case | ix_conformance_case_form | 671744 |
| conformance_case | ix_conformance_case_verdict | 761856 |
| conformance_case | pk_conformance_case | 401408 |
| conformance_deviation | ix_conformance_deviation_activity | 16384 |
| conformance_deviation | pk_conformance_deviation | 16384 |
| conformance_form | pk_conformance_form | 16384 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 1.4 | 2.0 | 1.3 | 1.4 | 13 | 1529 | 200 |
| activities.middle | 1.2 | 1.6 | 1.3 | 1.3 | 7 | 839 | 200 |
| activities.deviating.first | 1.3 | 1.6 | 1.2 | 1.3 | 12 | 1414 | 200 |
| activities.deviating.middle | 1.2 | 1.5 | 1.2 | 1.2 | 6 | 724 | 200 |
| activities.not_deviating.first | 1.3 | 1.4 | 1.1 | 1.3 | 1 | 145 | 200 |
| activities.in_model.first | 1.1 | 2.4 | 1.2 | 1.2 | 13 | 1529 | 200 |
| activities.in_model.middle | 1.3 | 1.3 | 1.1 | 1.3 | 7 | 839 | 200 |
| activities.not_in_model.first | 1.1 | 1.2 | 1.1 | 1.1 | 0 | 31 | 200 |
| activities.in_log.first | 1.2 | 1.2 | 1.1 | 1.2 | 13 | 1529 | 200 |
| activities.in_log.middle | 1.1 | 1.4 | 1.1 | 1.1 | 7 | 839 | 200 |
| activities.not_in_log.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.first | 1.5 | 1.9 | 1.6 | 1.6 | 15 | 4364 | 200 |
| forms.middle | 1.7 | 1.6 | 1.6 | 1.6 | 8 | 2306 | 200 |
| forms.conforming.first | 1.9 | 1.6 | 1.6 | 1.6 | 1 | 329 | 200 |
| forms.deviating.first | 1.8 | 1.6 | 1.5 | 1.6 | 14 | 4065 | 200 |
| forms.deviating.middle | 2.1 | 1.5 | 1.5 | 1.5 | 7 | 2012 | 200 |
| forms.undetermined.first | 1.4 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| forms.reason_order.first | 1.3 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.reason_limit.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.3 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 1.6 | 1.6 | 1.5 | 1.6 | 14 | 4065 | 200 |
| forms.may_be_incomplete.middle | 1.7 | 1.6 | 1.5 | 1.6 | 7 | 2012 | 200 |
| forms.not_listed_form.first | 1.5 | 1.5 | 1.5 | 1.5 | 13 | 3845 | 200 |
| forms.not_listed_form.middle | 1.7 | 1.6 | 1.5 | 1.6 | 7 | 2086 | 200 |
| forms.not_listed_result.first | 1.4 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| forms.order_dependent.first | 2.0 | 1.6 | 1.5 | 1.6 | 14 | 4144 | 200 |
| forms.order_dependent.middle | 1.5 | 1.5 | 1.5 | 1.5 | 7 | 2086 | 200 |
| cases.first | 2.3 | 2.3 | 2.3 | 2.3 | 100 | 31309 | 200 |
| cases.middle | 2.3 | 2.2 | 2.4 | 2.3 | 100 | 31294 | 200 |
| cases.conforming.first | 2.1 | 2.3 | 2.2 | 2.2 | 100 | 31395 | 200 |
| cases.conforming.middle | 2.3 | 2.4 | 2.2 | 2.3 | 100 | 31395 | 200 |
| cases.deviating.first | 2.4 | 2.3 | 2.2 | 2.3 | 100 | 30835 | 200 |
| cases.deviating.middle | 2.8 | 2.3 | 2.3 | 2.3 | 100 | 30835 | 200 |
| cases.undetermined.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.without_steps.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| cases.reason_order.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| cases.reason_limit.first | 1.2 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 1.1 | 1.1 | 1.2 | 1.1 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 2.5 | 2.4 | 2.3 | 2.4 | 100 | 30835 | 200 |
| cases.may_be_incomplete.middle | 2.3 | 2.3 | 2.3 | 2.3 | 100 | 30835 | 200 |
| cases.not_listed_form.first | 2.5 | 2.7 | 2.5 | 2.5 | 100 | 30835 | 200 |
| cases.not_listed_form.middle | 2.5 | 2.4 | 2.4 | 2.4 | 100 | 30834 | 200 |
| cases.not_listed_result.first | 1.2 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.with_other_events.first | 1.3 | 1.5 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.activity_missing.first | 2.0 | 1.9 | 2.9 | 2.0 | 1 | 263 | 200 |
| cases.by_id.first | 1.7 | 1.6 | 1.8 | 1.7 | 1 | 337 | 200 |
| cases.one_form.first | 1.8 | 1.8 | 2.1 | 1.8 | 1 | 263 | 200 |
| form.first | 1.3 | 1.3 | 1.4 | 1.3 | 0 | 298 | 200 |
| form_steps.first | 1.7 | 1.7 | 1.8 | 1.7 | 13 | 567 | 200 |
| form_steps.middle | 1.5 | 1.4 | 1.4 | 1.4 | 7 | 321 | 200 |
| alignment.first | 1.2 | 1.3 | 1.4 | 1.3 | 13 | 828 | 200 |
| alignment.middle | 1.2 | 1.2 | 1.3 | 1.2 | 7 | 461 | 200 |
| deviations.first | 1.2 | 1.2 | 1.2 | 1.2 | 12 | 1270 | 200 |
| deviations.middle | 1.3 | 1.2 | 1.2 | 1.2 | 6 | 652 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.6 | 65.3 | 65.3 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.5 | 2.3 | 2.3 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.4 | 1.9 | 1.9 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.4 | 8.0 | 8.0 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.1 | 1.5 | 1.5 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.first | 15 | 1.6 | 3.3 | 3.3 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 1.6 | 3.5 | 3.5 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 1.6 | 3.0 | 3.0 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 1.2 | 2.6 | 2.6 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.2 | 1.2 | 1.2 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.2 | 1.2 | 1.2 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 1.6 | 2.1 | 2.1 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.5 | 1.8 | 1.8 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 1.6 | 2.3 | 2.3 | fewer than 20 requests (15) |
| cases.first | 15 | 2.3 | 3.7 | 3.7 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 2.2 | 2.6 | 2.6 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 2.2 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 1.2 | 1.2 | 1.2 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 1.1 | 1.2 | 1.2 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 2.4 | 2.7 | 2.7 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 2.5 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 1.3 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 1.4 | 1.6 | 1.6 | fewer than 20 requests (15) |
| cases.activity_missing.first | 15 | 2.0 | 3.3 | 3.3 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.7 | 2.1 | 2.1 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 1.9 | 2.9 | 2.9 | fewer than 20 requests (15) |
| form.first | 15 | 1.3 | 2.3 | 2.3 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.7 | 27.5 | 27.5 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.3 | 1.9 | 1.9 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.2 | 2.0 | 2.0 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.047 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.013 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_limit | 0.008 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_form | 0.008 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_result | 0.008 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.may_be_incomplete | 0.029 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.not_listed_form | 0.077 | Index Scan using ix_conformance_case_verdict on conformance_case; Index Scan using pk_conformance_form on conformance_form |
| cases.not_listed_result | 0.036 | Seq Scan on conformance_form; Bitmap Heap Scan on conformance_case; Bitmap Index Scan on ix_conformance_case_form |
| cases.with_other_events | 0.284 | Seq Scan on conformance_case |
| cases.activity_missing | 0.039 | Seq Scan on conformance_deviation; Index Scan using pk_conformance_case on conformance_case |
| cases.by_id | 0.009 | Index Scan using pk_conformance_case on conformance_case |
| forms | 0.025 | Seq Scan on conformance_form |
| forms.reason_order | 0.009 | Seq Scan on conformance_form |
| forms.reason_limit | 0.009 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.009 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.009 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.015 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.016 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.009 | Seq Scan on conformance_form |

## Deviation rows at the limit

Limit on deviation rows: 500,000. Event limit: 1,000,000. Each step of both logs is completed at an instant of its own. The log with few forms: cases of 10 steps of an activity that the model does not name, each step an extra one, and cases that conform. The log with many forms: cases of two steps, the first of a sequence of 999 and one of their own, each a form of its own with 999 deviation rows, and cases that run the whole sequence.

### Log with few forms

Events 1,000,000; cases 100,000; forms 2; deviation rows 500,000. SHA-256 `5978eb71a2a1c838dacf91f44c5e34b11817006131230880a61a9f6d3c7e86cc`.

**At the limit:** completed in 3 of 3 runs of the series that counts. Checksums: c32cd35504f3; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 351 | 330 | 327 | 330 | 5.8 |
| model_ms | 0 | 0 | 0 | 0 | 0.0 |
| forms_ms | 184 | 130 | 152 | 152 | 2.7 |
| checks_ms | 1 | 1 | 1 | 1 | 0.0 |
| alignments_ms | 26 | 22 | 27 | 26 | 0.4 |
| verification_ms | 219 | 178 | 208 | 208 | 3.7 |
| serialization_ms | 764 | 722 | 750 | 750 | 13.1 |
| persistence_ms | 4261 | 4296 | 4223 | 4261 | 74.1 |
| end_to_end_ms | 5827 | 5686 | 5697 | 5697 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 765.1 | 125.5 | [1.54, 1.26, 0.87] | [1.89, 1.34, 0.9] |
| 2 | 765.2 | 125.4 | [1.82, 1.33, 0.9] | [1.76, 1.33, 0.9] |
| 3 | 748.3 | 125.5 | [1.76, 1.33, 0.9] | [1.64, 1.32, 0.9] |

**Deviation rows:** 500,000. Building the tables (`assemble`): peak at its end 645.9 MiB, at its start 602.6 MiB; of it the deviation rows 11.8 ms, peak 645.9 MiB. Writing them: 3181.2 ms. Table 97.1 MB, of it indexes 58.8 MB.

Stored result, highest of the runs: 125.5 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 2 | 8192 | 8192 | 32768 | 49152 |
| conformance_case | 100000 | 7864320 | 32768 | 20299776 | 28196864 |
| conformance_deviation | 500000 | 38338560 | 40960 | 58769408 | 97148928 |
| conformance_form | 2 | 8192 | 8192 | 16384 | 32768 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 16384 |
| conformance_activity | uq_conformance_activity_activity | 16384 |
| conformance_case | ix_conformance_case_form | 7012352 |
| conformance_case | ix_conformance_case_verdict | 8290304 |
| conformance_case | pk_conformance_case | 4997120 |
| conformance_deviation | ix_conformance_deviation_activity | 34463744 |
| conformance_deviation | pk_conformance_deviation | 24305664 |
| conformance_form | pk_conformance_form | 16384 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 1.2 | 1.4 | 1.2 | 1.2 | 2 | 283 | 200 |
| activities.middle | 1.2 | 1.3 | 1.1 | 1.2 | 1 | 164 | 200 |
| activities.deviating.first | 1.1 | 1.1 | 1.2 | 1.1 | 1 | 164 | 200 |
| activities.not_deviating.first | 1.2 | 1.1 | 1.1 | 1.1 | 1 | 149 | 200 |
| activities.in_model.first | 1.1 | 1.3 | 1.1 | 1.1 | 1 | 149 | 200 |
| activities.not_in_model.first | 1.1 | 1.2 | 1.1 | 1.1 | 1 | 164 | 200 |
| activities.in_log.first | 1.1 | 1.2 | 1.0 | 1.1 | 2 | 283 | 200 |
| activities.in_log.middle | 1.1 | 1.1 | 1.1 | 1.1 | 1 | 164 | 200 |
| activities.not_in_log.first | 1.0 | 1.1 | 1.0 | 1.0 | 0 | 31 | 200 |
| forms.first | 1.5 | 1.4 | 1.5 | 1.5 | 2 | 718 | 200 |
| forms.middle | 1.5 | 1.6 | 1.5 | 1.5 | 1 | 398 | 200 |
| forms.conforming.first | 1.4 | 1.4 | 1.4 | 1.4 | 1 | 350 | 200 |
| forms.deviating.first | 1.3 | 1.3 | 1.4 | 1.3 | 1 | 398 | 200 |
| forms.undetermined.first | 1.2 | 1.1 | 1.1 | 1.1 | 0 | 31 | 200 |
| forms.reason_order.first | 1.2 | 1.2 | 1.1 | 1.2 | 0 | 31 | 200 |
| forms.reason_limit.first | 1.1 | 1.2 | 1.1 | 1.1 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.2 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.1 | 1.4 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 1.1 | 1.3 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.not_listed_form.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.not_listed_result.first | 1.1 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.order_dependent.first | 1.1 | 1.7 | 1.1 | 1.1 | 0 | 31 | 200 |
| cases.first | 2.1 | 3.1 | 2.2 | 2.2 | 100 | 38195 | 200 |
| cases.middle | 2.2 | 2.8 | 2.1 | 2.2 | 100 | 33395 | 200 |
| cases.conforming.first | 2.2 | 3.1 | 2.2 | 2.2 | 100 | 33395 | 200 |
| cases.conforming.middle | 2.2 | 3.0 | 2.1 | 2.2 | 100 | 33395 | 200 |
| cases.deviating.first | 2.2 | 4.6 | 2.0 | 2.2 | 100 | 38195 | 200 |
| cases.deviating.middle | 2.1 | 2.4 | 2.1 | 2.1 | 100 | 38195 | 200 |
| cases.undetermined.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.without_steps.first | 1.2 | 1.2 | 1.3 | 1.2 | 0 | 31 | 200 |
| cases.reason_order.first | 1.2 | 1.3 | 1.1 | 1.2 | 0 | 31 | 200 |
| cases.reason_limit.first | 1.1 | 1.2 | 1.1 | 1.1 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 1.2 | 1.3 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 3.6 | 3.3 | 3.3 | 3.3 | 0 | 31 | 200 |
| cases.not_listed_form.first | 3.2 | 3.3 | 3.2 | 3.2 | 0 | 31 | 200 |
| cases.not_listed_result.first | 3.2 | 3.1 | 3.1 | 3.1 | 0 | 31 | 200 |
| cases.with_other_events.first | 3.6 | 3.5 | 3.4 | 3.5 | 0 | 31 | 200 |
| cases.activity_extra.first | 2.7 | 2.6 | 2.5 | 2.6 | 100 | 38195 | 200 |
| cases.activity_extra.middle | 18.4 | 18.0 | 17.8 | 18.0 | 100 | 38195 | 200 |
| cases.by_id.first | 1.7 | 1.7 | 1.6 | 1.7 | 1 | 411 | 200 |
| cases.one_form.first | 2.4 | 2.4 | 2.3 | 2.4 | 100 | 33395 | 200 |
| cases.one_form.middle | 2.3 | 2.4 | 2.2 | 2.3 | 100 | 33395 | 200 |
| form.first | 1.3 | 1.2 | 1.3 | 1.3 | 0 | 319 | 200 |
| form_steps.first | 1.4 | 1.4 | 1.4 | 1.4 | 10 | 462 | 200 |
| form_steps.middle | 1.4 | 1.4 | 1.4 | 1.4 | 5 | 247 | 200 |
| alignment.first | 1.3 | 1.2 | 1.2 | 1.2 | 10 | 662 | 200 |
| alignment.middle | 1.2 | 1.2 | 1.1 | 1.2 | 5 | 347 | 200 |
| deviations.first | 1.4 | 1.2 | 1.1 | 1.2 | 10 | 1062 | 200 |
| deviations.middle | 1.2 | 1.2 | 1.2 | 1.2 | 5 | 547 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.3 | 63.0 | 63.0 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.1 | 1.4 | 1.4 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.1 | 1.6 | 1.6 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.1 | 1.5 | 1.5 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.1 | 1.5 | 1.5 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.1 | 1.4 | 1.4 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.0 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.first | 15 | 1.5 | 2.9 | 2.9 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 1.4 | 2.2 | 2.2 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 1.3 | 1.6 | 1.6 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 1.1 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.1 | 1.2 | 1.2 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.2 | 1.9 | 1.9 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 1.2 | 2.3 | 2.3 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 1.2 | 3.0 | 3.0 | fewer than 20 requests (15) |
| cases.first | 15 | 2.3 | 5.4 | 5.4 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 2.3 | 3.4 | 3.4 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 2.2 | 9.3 | 9.3 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 1.1 | 1.2 | 1.2 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 1.2 | 1.4 | 1.4 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 3.4 | 4.5 | 4.5 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 3.2 | 4.4 | 4.4 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 3.1 | 3.2 | 3.2 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 3.5 | 3.7 | 3.7 | fewer than 20 requests (15) |
| cases.activity_extra.first | 15 | 2.6 | 4.3 | 4.3 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.6 | 2.1 | 2.1 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 2.4 | 2.9 | 2.9 | fewer than 20 requests (15) |
| form.first | 15 | 1.3 | 1.4 | 1.4 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.4 | 1.9 | 1.9 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.2 | 1.7 | 1.7 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.2 | 1.8 | 1.8 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.042 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.012 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_limit | 0.007 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_form | 0.007 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_result | 0.006 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.may_be_incomplete | 2.961 | Seq Scan on conformance_case |
| cases.not_listed_form | 7.435 | Index Scan using ix_conformance_case_verdict on conformance_case; Seq Scan on conformance_form |
| cases.not_listed_result | 6.458 | Index Scan using ix_conformance_case_verdict on conformance_case; Seq Scan on conformance_form |
| cases.with_other_events | 2.769 | Seq Scan on conformance_case |
| cases.activity_extra | 0.156 | Index Scan using pk_conformance_case on conformance_case; Index Scan using pk_conformance_deviation on conformance_deviation |
| cases.by_id | 0.007 | Index Scan using pk_conformance_case on conformance_case |
| forms | 0.016 | Seq Scan on conformance_form |
| forms.reason_order | 0.007 | Seq Scan on conformance_form |
| forms.reason_limit | 0.007 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.007 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.008 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.007 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.007 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.006 | Seq Scan on conformance_form |

**Past the limit, the same dataset against a second model**, which adds deviating steps. Time to failure: the request and the attempt, without the queue and the start of the process.

| Run | Outcome | Code | Attempt | Request ms | To failure ms | Peak MiB | Rows |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | failed | too_many_deviations | 1 | 13.4 | 528.4 | 593.5 | 0 |
| 2 | failed | too_many_deviations | 1 | 14.1 | 469.1 | 607.5 | 0 |
| 3 | failed | too_many_deviations | 1 | 10.0 | 462.0 | 590.9 | 0 |

### Log with many forms

Events 1,000,000; cases 1,500; forms 501; deviation rows 499,500. SHA-256 `886fd5012c9ddbdd7d3ed98f5d2d62699a2ad6cc097808bbb38a882a66cad989`.

**At the limit:** completed in 3 of 3 runs of the series that counts. Checksums: 34de2009b149; equal: True. Series: 1.

| Stage | Run 1 | Run 2 | Run 3 | Median | Share % |
| --- | --- | --- | --- | --- | --- |
| retrieval_ms | 353 | 338 | 341 | 341 | 4.9 |
| model_ms | 6 | 7 | 7 | 7 | 0.1 |
| forms_ms | 97 | 92 | 92 | 92 | 1.3 |
| checks_ms | 2 | 2 | 2 | 2 | 0.0 |
| alignments_ms | 1304 | 1240 | 1264 | 1264 | 18.0 |
| verification_ms | 1011 | 980 | 992 | 992 | 14.2 |
| serialization_ms | 667 | 704 | 659 | 667 | 9.5 |
| persistence_ms | 3558 | 3866 | 3637 | 3637 | 51.9 |
| end_to_end_ms | 7012 | 7241 | 7003 | 7012 | 100 |

| Run | Peak MiB | Before MiB | Load before | Load after |
| --- | --- | --- | --- | --- |
| 1 | 705.1 | 125.7 | [1.69, 1.36, 0.93] | [1.63, 1.35, 0.93] |
| 2 | 720.3 | 127.4 | [1.66, 1.36, 0.93] | [1.61, 1.35, 0.93] |
| 3 | 705.8 | 125.4 | [1.56, 1.35, 0.93] | [1.52, 1.34, 0.93] |

**Deviation rows:** 499,500. Building the tables (`assemble`): peak at its end 620.7 MiB, at its start 620.7 MiB; of it the deviation rows 24.1 ms, peak 620.7 MiB. Writing them: 3553.7 ms. Table 120.9 MB, of it indexes 82.6 MB.

Stored result, highest of the runs: 125.0 MB (1 MB = 1,000,000 bytes; without the job table).

| Table | Rows | Heap | Toast and maps | Indexes | Total bytes |
| --- | --- | --- | --- | --- | --- |
| conformance_activity | 1499 | 180224 | 32768 | 163840 | 376832 |
| conformance_case | 1500 | 147456 | 32768 | 376832 | 557056 |
| conformance_deviation | 499500 | 38338560 | 40960 | 82558976 | 120938496 |
| conformance_form | 501 | 131072 | 2834432 | 40960 | 3006464 |
| conformance_job |  | 8192 | 8192 | 49152 | 65536 |
| conformance_result |  | 8192 | 8192 | 65536 | 81920 |

| Table | Index | Bytes |
| --- | --- | --- |
| conformance_activity | pk_conformance_activity | 81920 |
| conformance_activity | uq_conformance_activity_activity | 81920 |
| conformance_case | ix_conformance_case_form | 131072 |
| conformance_case | ix_conformance_case_verdict | 155648 |
| conformance_case | pk_conformance_case | 90112 |
| conformance_deviation | ix_conformance_deviation_activity | 57778176 |
| conformance_deviation | pk_conformance_deviation | 24780800 |
| conformance_form | pk_conformance_form | 40960 |
| conformance_job | ix_conformance_job_dataset_created | 16384 |
| conformance_job | pk_conformance_job | 16384 |
| conformance_job | uq_conformance_job_live_cache_key | 16384 |
| conformance_result | ix_conformance_result_dataset_created | 16384 |
| conformance_result | ix_conformance_result_model | 16384 |
| conformance_result | pk_conformance_result | 16384 |
| conformance_result | uq_conformance_result_cache_key | 16384 |

Pages through the HTTP API, limit 100, five requests each:

| Page | Run 1 ms | Run 2 ms | Run 3 ms | Median ms | Items | Bytes | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| activities.first | 1.7 | 1.8 | 2.3 | 1.8 | 100 | 12170 | 200 |
| activities.middle | 1.6 | 1.7 | 2.1 | 1.7 | 100 | 12282 | 200 |
| activities.deviating.first | 1.6 | 1.7 | 1.7 | 1.7 | 100 | 12176 | 200 |
| activities.deviating.middle | 1.5 | 1.6 | 1.8 | 1.6 | 100 | 12282 | 200 |
| activities.not_deviating.first | 1.1 | 1.5 | 1.3 | 1.3 | 1 | 146 | 200 |
| activities.in_model.first | 1.7 | 2.0 | 1.6 | 1.7 | 100 | 12170 | 200 |
| activities.in_model.middle | 1.6 | 1.7 | 1.9 | 1.7 | 100 | 12282 | 200 |
| activities.not_in_model.first | 1.8 | 1.7 | 1.8 | 1.8 | 100 | 11983 | 200 |
| activities.not_in_model.middle | 1.7 | 1.6 | 1.9 | 1.7 | 100 | 11983 | 200 |
| activities.in_log.first | 1.5 | 1.6 | 1.7 | 1.6 | 100 | 12170 | 200 |
| activities.in_log.middle | 1.5 | 1.7 | 1.7 | 1.7 | 100 | 12282 | 200 |
| activities.not_in_log.first | 1.1 | 1.2 | 1.1 | 1.1 | 0 | 31 | 200 |
| forms.first | 2.8 | 2.9 | 2.8 | 2.8 | 100 | 25770 | 200 |
| forms.middle | 2.6 | 2.7 | 2.7 | 2.7 | 100 | 23684 | 200 |
| forms.conforming.first | 1.5 | 1.6 | 1.6 | 1.6 | 1 | 2458 | 200 |
| forms.deviating.first | 2.6 | 2.6 | 2.7 | 2.6 | 100 | 23578 | 200 |
| forms.deviating.middle | 2.6 | 2.9 | 2.7 | 2.7 | 100 | 23684 | 200 |
| forms.undetermined.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.reason_order.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.reason_limit.first | 1.3 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_form.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.limit_scope_result.first | 1.2 | 1.1 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.may_be_incomplete.first | 1.2 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| forms.not_listed_form.first | 1.2 | 1.3 | 1.3 | 1.3 | 0 | 31 | 200 |
| forms.not_listed_result.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| forms.order_dependent.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.first | 3.4 | 3.3 | 3.7 | 3.4 | 100 | 24889 | 200 |
| cases.middle | 3.8 | 3.7 | 3.9 | 3.8 | 100 | 244195 | 200 |
| cases.conforming.first | 3.8 | 3.8 | 3.6 | 3.8 | 100 | 244195 | 200 |
| cases.conforming.middle | 4.0 | 3.6 | 3.5 | 3.6 | 100 | 244195 | 200 |
| cases.deviating.first | 3.8 | 3.3 | 3.5 | 3.5 | 100 | 24889 | 200 |
| cases.deviating.middle | 3.5 | 3.3 | 4.0 | 3.5 | 100 | 24995 | 200 |
| cases.undetermined.first | 1.4 | 1.2 | 1.4 | 1.4 | 0 | 31 | 200 |
| cases.without_steps.first | 1.2 | 1.2 | 1.3 | 1.2 | 0 | 31 | 200 |
| cases.reason_order.first | 1.2 | 1.3 | 2.6 | 1.3 | 0 | 31 | 200 |
| cases.reason_limit.first | 1.2 | 1.5 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.limit_scope_form.first | 1.3 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.limit_scope_result.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.may_be_incomplete.first | 1.2 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.not_listed_form.first | 1.3 | 1.3 | 1.5 | 1.3 | 0 | 31 | 200 |
| cases.not_listed_result.first | 1.3 | 1.2 | 1.3 | 1.3 | 0 | 31 | 200 |
| cases.with_other_events.first | 1.4 | 1.2 | 1.2 | 1.2 | 0 | 31 | 200 |
| cases.activity_extra.first | 2.7 | 1.9 | 2.0 | 2.0 | 1 | 277 | 200 |
| cases.activity_missing.first | 4.3 | 3.5 | 3.8 | 3.8 | 100 | 24889 | 200 |
| cases.activity_missing.middle | 3.8 | 3.7 | 3.8 | 3.8 | 100 | 24995 | 200 |
| cases.by_id.first | 1.7 | 1.6 | 1.6 | 1.6 | 1 | 277 | 200 |
| cases.one_form.first | 4.3 | 3.9 | 3.8 | 3.9 | 100 | 244195 | 200 |
| cases.one_form.middle | 4.3 | 3.9 | 3.8 | 3.9 | 100 | 244195 | 200 |
| form.first | 1.4 | 2.0 | 1.5 | 1.5 | 0 | 2427 | 200 |
| form_steps.first | 1.9 | 3.0 | 1.9 | 1.9 | 100 | 4466 | 200 |
| form_steps.middle | 1.9 | 1.9 | 2.0 | 1.9 | 100 | 4682 | 200 |
| alignment.first | 1.7 | 1.8 | 1.9 | 1.8 | 100 | 6372 | 200 |
| alignment.middle | 1.8 | 1.8 | 1.8 | 1.8 | 100 | 6482 | 200 |
| deviations.first | 1.5 | 1.6 | 1.6 | 1.6 | 100 | 10076 | 200 |
| deviations.middle | 1.5 | 1.6 | 1.5 | 1.5 | 100 | 10182 | 200 |

First pages, every request of all runs of the counting series together (95th percentile by the nearest rank). The target is judged, as before, on the slowest list's median of the runs' medians:

| First page | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| activities.first | 15 | 1.9 | 66.5 | 66.5 | fewer than 20 requests (15) |
| activities.deviating.first | 15 | 1.7 | 2.3 | 2.3 | fewer than 20 requests (15) |
| activities.not_deviating.first | 15 | 1.4 | 1.9 | 1.9 | fewer than 20 requests (15) |
| activities.in_model.first | 15 | 1.7 | 2.5 | 2.5 | fewer than 20 requests (15) |
| activities.not_in_model.first | 15 | 1.8 | 2.4 | 2.4 | fewer than 20 requests (15) |
| activities.in_log.first | 15 | 1.6 | 2.0 | 2.0 | fewer than 20 requests (15) |
| activities.not_in_log.first | 15 | 1.1 | 1.4 | 1.4 | fewer than 20 requests (15) |
| forms.first | 15 | 2.8 | 4.7 | 4.7 | fewer than 20 requests (15) |
| forms.conforming.first | 15 | 1.6 | 2.2 | 2.2 | fewer than 20 requests (15) |
| forms.deviating.first | 15 | 2.6 | 2.7 | 2.7 | fewer than 20 requests (15) |
| forms.undetermined.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.reason_order.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| forms.reason_limit.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.limit_scope_form.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| forms.limit_scope_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.may_be_incomplete.first | 15 | 1.3 | 1.6 | 1.6 | fewer than 20 requests (15) |
| forms.not_listed_form.first | 15 | 1.3 | 1.7 | 1.7 | fewer than 20 requests (15) |
| forms.not_listed_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| forms.order_dependent.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.first | 15 | 3.5 | 29.4 | 29.4 | fewer than 20 requests (15) |
| cases.conforming.first | 15 | 3.8 | 3.9 | 3.9 | fewer than 20 requests (15) |
| cases.deviating.first | 15 | 3.5 | 4.3 | 4.3 | fewer than 20 requests (15) |
| cases.undetermined.first | 15 | 1.3 | 1.6 | 1.6 | fewer than 20 requests (15) |
| cases.without_steps.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.reason_order.first | 15 | 1.3 | 3.6 | 3.6 | fewer than 20 requests (15) |
| cases.reason_limit.first | 15 | 1.3 | 1.7 | 1.7 | fewer than 20 requests (15) |
| cases.limit_scope_form.first | 15 | 1.2 | 1.6 | 1.6 | fewer than 20 requests (15) |
| cases.limit_scope_result.first | 15 | 1.2 | 1.3 | 1.3 | fewer than 20 requests (15) |
| cases.may_be_incomplete.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.not_listed_form.first | 15 | 1.4 | 1.7 | 1.7 | fewer than 20 requests (15) |
| cases.not_listed_result.first | 15 | 1.3 | 1.6 | 1.6 | fewer than 20 requests (15) |
| cases.with_other_events.first | 15 | 1.2 | 1.5 | 1.5 | fewer than 20 requests (15) |
| cases.activity_extra.first | 15 | 2.1 | 3.6 | 3.6 | fewer than 20 requests (15) |
| cases.activity_missing.first | 15 | 3.7 | 4.9 | 4.9 | fewer than 20 requests (15) |
| cases.by_id.first | 15 | 1.6 | 1.9 | 1.9 | fewer than 20 requests (15) |
| cases.one_form.first | 15 | 3.9 | 4.4 | 4.4 | fewer than 20 requests (15) |
| form.first | 15 | 1.5 | 2.2 | 2.2 | fewer than 20 requests (15) |
| form_steps.first | 15 | 1.9 | 3.5 | 3.5 | fewer than 20 requests (15) |
| alignment.first | 15 | 1.8 | 2.8 | 2.8 | fewer than 20 requests (15) |
| deviations.first | 15 | 1.6 | 2.3 | 2.3 | fewer than 20 requests (15) |

Plans, first page (the full text is in the raw report):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases.deviating | 0.049 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_order | 0.011 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.reason_limit | 0.01 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_form | 0.012 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.limit_scope_result | 0.014 | Index Scan using ix_conformance_case_verdict on conformance_case |
| cases.may_be_incomplete | 0.092 | Seq Scan on conformance_case |
| cases.not_listed_form | 0.139 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.not_listed_result | 0.041 | Seq Scan on conformance_form; Index Scan using ix_conformance_case_form on conformance_case |
| cases.with_other_events | 0.065 | Seq Scan on conformance_case |
| cases.activity_extra | 0.112 | Index Only Scan using ix_conformance_deviation_activity on conformance_deviation; Index Scan using pk_conformance_case on conformance_case |
| cases.activity_missing | 0.451 | Index Scan using pk_conformance_case on conformance_case; Index Only Scan using ix_conformance_deviation_activity on conformance_deviation |
| cases.by_id | 0.01 | Index Scan using pk_conformance_case on conformance_case |
| forms | 0.356 | Seq Scan on conformance_form |
| forms.reason_order | 0.039 | Seq Scan on conformance_form |
| forms.reason_limit | 0.042 | Seq Scan on conformance_form |
| forms.limit_scope_form | 0.029 | Seq Scan on conformance_form |
| forms.limit_scope_result | 0.04 | Seq Scan on conformance_form |
| forms.may_be_incomplete | 0.035 | Seq Scan on conformance_form |
| forms.not_listed_form | 0.103 | Seq Scan on conformance_form |
| forms.not_listed_result | 0.105 | Seq Scan on conformance_form |

**Past the limit, the same dataset against a second model**, which adds deviating steps. Time to failure: the request and the attempt, without the queue and the start of the process.

| Run | Outcome | Code | Attempt | Request ms | To failure ms | Peak MiB | Rows |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | failed | too_many_deviations | 1 | 23.0 | 1570.0 | 617.2 | 0 |
| 2 | failed | too_many_deviations | 1 | 10.6 | 1478.6 | 614.9 | 0 |
| 3 | failed | too_many_deviations | 1 | 13.2 | 1445.2 | 610.6 | 0 |

## Import of models

The other request (a list of one model) alone: median 0.7 ms, at most 57.6 ms.

| Document | Bytes | Outcome | Built states | Transitions | States | Engine ms | Engine peak MiB | API ms | Other request max ms | Other requests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scenario model: itsm | 436 | accepted | 10 | 14 | 9 | 0.2 | 67.7 | 4.7 | 12.1 | 7 |
| scenario model: o2c | 548 | accepted | 9 | 12 | 8 | 0.2 | 67.7 | 3.2 | 2.5 | 7 |
| scenario model: onboarding | 470 | accepted | 21 | 42 | 21 | 0.3 | 67.7 | 3.9 | 3.7 | 8 |
| 13 parallel then a sequence of 980 | 19838 | accepted | 9172 | 54228 | 9172 | 210.8 | 101.2 | 235.6 | 107.0 | 21 |
| choice of 999 activities | 21952 | accepted | 2 | 999 | 2 | 85.6 | 69.0 | 99.2 | 80.9 | 11 |
| choice of 1000 activities (1001 blocks) | 21974 | too_many_blocks |  |  |  | 2.0 | 68.1 | 2.9 | 6.0 | 3 |
| bytes: exactly the limit | 262144 | accepted | 2 | 999 | 2 | 88.8 | 70.0 | 98.6 | 77.4 | 15 |
| bytes: one over | 262145 | too_large |  |  |  | 0.0 | 68.0 | 0.5 | 2.6 | 3 |
| bytes: brackets only | 262144 | too_deep |  |  |  | 0.0 | 68.2 | 1.2 | 2.4 | 3 |
| depth 32 of optional | 491 | accepted | 2 | 1 | 2 | 0.2 | 67.7 | 3.2 | 2.6 | 6 |
| depth 33 of optional | 504 | too_deep |  |  |  | 0.1 | 67.7 | 1.3 | 2.2 | 4 |
| depth 32 of choice | 491 | accepted | 2 | 1 | 2 | 0.2 | 67.7 | 3.8 | 2.9 | 8 |
| depth 33 of choice | 504 | too_deep |  |  |  | 0.0 | 67.7 | 1.3 | 2.4 | 3 |
| activity name of 4096 | 4183 | accepted | 2 | 1 | 2 | 0.1 | 67.7 | 3.2 | 2.4 | 9 |
| activity name of 4097 | 4184 | invalid_name |  |  |  | 0.1 | 67.7 | 1.3 | 2.3 | 4 |
| model name of 200 | 279 | accepted | 2 | 1 | 2 | 0.1 | 67.7 | 3.0 | 2.2 | 8 |
| model name of 201 | 280 | invalid_name |  |  |  | 0.0 | 67.7 | 1.4 | 1.8 | 4 |
| both limits of rule 11, exactly | 20203 | accepted | 10000 | 200000 | 10000 | 735.1 | 155.6 | 839.3 | 207.7 | 52 |
| one transition over | 20227 | too_many_states (transitions) |  |  |  | 656.2 | 139.2 | 687.6 | 171.0 | 31 |
| one built state over | 20201 | too_many_states (built_states) |  |  |  | 666.8 | 139.2 | 661.9 | 184.1 | 31 |
| 14 parallel activities | 352 | too_many_states (built_states) |  |  |  | 108.8 | 82.1 | 105.1 | 72.7 | 8 |
| 8 parallel activities | 238 | accepted | 256 | 1024 | 256 | 2.1 | 68.0 | 5.2 | 4.5 | 9 |
| 10 parallel activities | 276 | accepted | 1024 | 5120 | 1024 | 10.8 | 69.8 | 14.0 | 13.6 | 12 |
| 12 parallel activities | 314 | accepted | 4096 | 24576 | 4096 | 53.8 | 78.4 | 57.1 | 79.8 | 10 |
| 13 parallel activities | 333 | accepted | 8192 | 53248 | 8192 | 118.7 | 91.0 | 144.2 | 112.1 | 12 |
| 2 parallel, same first activity | 188 | accepted | 8 | 10 | 8 | 0.2 | 67.7 | 3.2 | 2.3 | 8 |
| 4 parallel, same first activity | 290 | accepted | 48 | 112 | 48 | 0.7 | 67.7 | 3.7 | 2.8 | 7 |
| 6 parallel, same first activity | 392 | accepted | 256 | 864 | 256 | 6.1 | 68.5 | 9.0 | 8.4 | 7 |
| 8 parallel, same first activity | 494 | accepted | 1280 | 5632 | 1280 | 69.8 | 77.1 | 68.7 | 64.1 | 10 |
| 10 parallel, same first activity | 596 | too_many_states (state_size) |  |  |  | 0.8 | 67.8 | 1.9 | 2.9 | 3 |
| 8 parallel choices of 120 | 20430 | accepted | 256 | 122880 | 256 | 271.2 | 102.4 | 289.4 | 80.3 | 22 |
| 480 optional A, 9 optional B and a repeated choice of 18, in parallel | 15122 | accepted | 9620 | 191418 | 9620 | 2148.0 | 143.9 | 2177.0 | 122.9 | 97 |
| optional repeated choice of 20, one of them, then twelve such choices | 5238 | accepted | 8193 | 163860 | 8192 | 654.1 | 120.1 | 696.2 | 127.2 | 34 |
| 10 parallel choices of 98 | 20696 | too_many_states (transitions) |  |  |  | 379.8 | 110.2 | 386.4 | 92.0 | 19 |
| 12 parallel choices of 80 | 20442 | too_many_states (transitions) |  |  |  | 409.0 | 110.3 | 469.6 | 140.1 | 22 |
| 13 parallel choices of 75 | 20825 | too_many_states (transitions) |  |  |  | 432.5 | 110.4 | 442.2 | 87.8 | 21 |

Latency of the other request over all runs of a document together; the baseline is the same request 200 times with no import running. 95th percentile by the nearest rank. The target is judged, as before, on one figure: the single highest latency of all runs of all documents.

| Document | Requests | Median ms | p95 ms | Max ms | Note |
| --- | --- | --- | --- | --- | --- |
| baseline, no import running | 200 | 0.7 | 1.1 | 57.6 |  |
| scenario model: itsm | 7 | 1.4 | 12.1 | 12.1 | fewer than 20 requests (7) |
| scenario model: o2c | 7 | 1.6 | 2.5 | 2.5 | fewer than 20 requests (7) |
| scenario model: onboarding | 8 | 1.6 | 3.7 | 3.7 | fewer than 20 requests (8) |
| 13 parallel then a sequence of 980 | 21 | 31.4 | 79.1 | 107.0 |  |
| choice of 999 activities | 11 | 15.0 | 80.9 | 80.9 | fewer than 20 requests (11) |
| choice of 1000 activities (1001 blocks) | 3 | 3.6 | 6.0 | 6.0 | fewer than 20 requests (3) |
| bytes: exactly the limit | 15 | 3.0 | 77.4 | 77.4 | fewer than 20 requests (15) |
| bytes: one over | 3 | 1.4 | 2.6 | 2.6 | fewer than 20 requests (3) |
| bytes: brackets only | 3 | 1.6 | 2.4 | 2.4 | fewer than 20 requests (3) |
| depth 32 of optional | 6 | 1.7 | 2.6 | 2.6 | fewer than 20 requests (6) |
| depth 33 of optional | 4 | 1.3 | 2.2 | 2.2 | fewer than 20 requests (4) |
| depth 32 of choice | 8 | 1.4 | 2.9 | 2.9 | fewer than 20 requests (8) |
| depth 33 of choice | 3 | 1.4 | 2.4 | 2.4 | fewer than 20 requests (3) |
| activity name of 4096 | 9 | 1.4 | 2.4 | 2.4 | fewer than 20 requests (9) |
| activity name of 4097 | 4 | 1.2 | 2.3 | 2.3 | fewer than 20 requests (4) |
| model name of 200 | 8 | 1.4 | 2.2 | 2.2 | fewer than 20 requests (8) |
| model name of 201 | 4 | 1.4 | 1.8 | 1.8 | fewer than 20 requests (4) |
| both limits of rule 11, exactly | 52 | 62.6 | 141.1 | 207.7 |  |
| one transition over | 31 | 66.9 | 94.6 | 171.0 |  |
| one built state over | 31 | 65.4 | 103.0 | 184.1 |  |
| 14 parallel activities | 8 | 39.5 | 72.7 | 72.7 | fewer than 20 requests (8) |
| 8 parallel activities | 9 | 1.6 | 4.5 | 4.5 | fewer than 20 requests (9) |
| 10 parallel activities | 12 | 1.4 | 13.6 | 13.6 | fewer than 20 requests (12) |
| 12 parallel activities | 10 | 1.9 | 79.8 | 79.8 | fewer than 20 requests (10) |
| 13 parallel activities | 12 | 22.0 | 112.1 | 112.1 | fewer than 20 requests (12) |
| 2 parallel, same first activity | 8 | 1.5 | 2.3 | 2.3 | fewer than 20 requests (8) |
| 4 parallel, same first activity | 7 | 1.6 | 2.8 | 2.8 | fewer than 20 requests (7) |
| 6 parallel, same first activity | 7 | 1.8 | 8.4 | 8.4 | fewer than 20 requests (7) |
| 8 parallel, same first activity | 10 | 4.1 | 64.1 | 64.1 | fewer than 20 requests (10) |
| 10 parallel, same first activity | 3 | 2.0 | 2.9 | 2.9 | fewer than 20 requests (3) |
| 8 parallel choices of 120 | 22 | 53.1 | 79.5 | 80.3 |  |
| 480 optional A, 9 optional B and a repeated choice of 18, in parallel | 97 | 70.2 | 96.2 | 122.9 |  |
| optional repeated choice of 20, one of them, then twelve such choices | 34 | 68.5 | 120.2 | 127.2 |  |
| 10 parallel choices of 98 | 19 | 71.0 | 92.0 | 92.0 | fewer than 20 requests (19) |
| 12 parallel choices of 80 | 22 | 69.9 | 98.6 | 140.1 |  |
| 13 parallel choices of 75 | 21 | 70.4 | 87.2 | 87.8 |  |

All documents: 12 of 108 imports had a maximum over 100 ms; worst median of a document 71.0 ms, worst 95th percentile 141.1 ms, worst maximum 207.7 ms.

13 single activities in parallel followed by 980 others: 235.6 ms through the API, within the 2 s.

Largest ratio of built states to states: 1.1 (scenario model: o2c).

## Size of one built state

n parallel branches that each begin with the same activity, default limits, each run in its own process with a limit of 120 s and of 1024 MiB of memory. Expected, from the amendment of 2026-12-25 to ADR-0044: accepted below n = 10, refused for the size of one expression from it. Run: n = 8, 9, 10, 11, 12, 16, 30.

| n | Expected | Measured | Limit | Built states | Median ms | Highest peak MiB |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | accepted | accepted |  | 1280 | 69.2 | 78.8 |
| 9 | accepted | accepted |  | 2816 | 219.8 | 96.2 |
| 10 | too_many_states (state_size) | too_many_states (state_size) | 2000 |  | 0.8 | 67.9 |
| 11 | too_many_states (state_size) | too_many_states (state_size) | 2000 |  | 1.0 | 69.8 |
| 12 | too_many_states (state_size) | too_many_states (state_size) | 2000 |  | 1.2 | 68.0 |
| 16 | too_many_states (state_size) | too_many_states (state_size) | 2000 |  | 0.5 | 67.9 |
| 30 | too_many_states (state_size) | too_many_states (state_size) | 2000 |  | 1.8 | 69.9 |

## One long alignment

A sequence of 999 activities (1,000 states) and two cases in reverse order: 999 steps (size 1,000,000, the default budget of one form) and 1,000 steps (size 1,001,000).

| Steps | Cost | Not listed |
| --- | --- | --- |
| 999 | 1996 | None |
| 1000 | None | form |

| Alignment | ms | size | nodes_reached | node_visits | cost |
| --- | --- | --- | --- | --- | --- |
| most time | 445.6 | 1000000 | 1000000 | 1001997 | 1996 |
| most nodes | 445.6 | 1000000 | 1000000 | 1001997 | 1996 |

Nodes reached against size: median 1.0, largest 1.0.

As built: attempt 597 ms, peak 331.2 MiB, renewals 9 (inside the long alignment 0), longest time without a renewal 444.0 ms, longest single alignment 439.3 ms.

With the renewal interval set to 0 by the benchmark and a lease of 5 s, so that every progress report renews: the long alignment took 457.4 ms and the lease was renewed 10 times inside it; the attempt ended completed. This shows only that the progress report renews inside one form.
