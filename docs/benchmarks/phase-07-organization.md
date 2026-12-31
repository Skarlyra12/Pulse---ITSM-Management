# Organisational and SLA benchmarks (Phase 07)

Written by `scripts/benchmark_organization.py` from its own run. The counts of a resource are recorded steps and cases: no measure of productivity, utilisation or individual performance. Pseudonyms are not anonymity.

**Verdict of the run: MATERIAL.**

> **Added by hand on 2026-12-31; everything else in this file is the script's output, unchanged.**
> The run is the owner's full run of 2026-12-31 (exit status 2), copied from
> `organization-20261231T142829.md`; the numbers are in
> [`phase-07-organization.json`](phase-07-organization.json), a copy of the run's raw file with
> nothing taken out. The run's own two files are kept outside the repository in
> `dist/bench/organization/`, with the trial of the first sitting; their SHA-256 are
> `aaf1fc98ae2e621c7857f81a7d025624745be16c813c5757a48b1d73684e7107` (raw file) and
> `68858c9caf69f9af2481e36982cd92ab876e2b4946d012076404dffa32b1a272` (report). The commit named
> under "Environment", `e60f3a5`, differs from the fix-round code `74ea838` under `docs/` only.
> The trial, on `cbe87e6`, ended 0 and judged nothing.
>
> **Execution and correctness.** No section failed. Every analysis and evaluation gave one checksum
> over its three runs; each server showed names or codes as it was set to; every page answered 200
> and no bounded answer passed 1,048,576 bytes (the largest is 1,046,239); the nine attempts one
> over a limit ended at the first attempt with their code and text and left no row; the twenty rule
> documents were answered as expected.
>
> **One target missed, material, and one more page over it.** Both are first pages of lists older
> than Phase 07, measured on the order-to-cash log with recorded names; the table "Against the
> targets" names only the slowest first page of each mode, so the second is not in it.
>
> | Page | Target | Measured | By run | With pseudonyms, by run |
> | --- | --- | --- | --- | --- |
> | `older.transition_pairs.first`: the event pairs of a transition of a model (Phase 02) | ≤ 100 ms | 212.8 ms | 212.8, 235.7, 3.5 | 213.3, 7.1, 4.6 (7.1 ms, met) |
> | `older.elapsed_pairs.first`: the pairs of a transition of an analytics result (Phase 04) | ≤ 100 ms | 202.8 ms | 202.8, 239.7, 3.8 | 208.1, 5.3, 4.4 (5.3 ms, met) |
>
> A third older page, the events of an activity, measured 48.8 ms (48.8, 55.7, 2.0) and is within
> the target. Each figure of a run is the median of five requests, and the measured value is the
> median of the three runs. Every first page of the lists that Phase 07 adds is within the target:
> 15.7 ms at most on the logs of a million events and 25.9 ms with names of 4,096 characters.
>
> **The cause is not established.** The two pages were slow in the first run in both modes, slow in
> the second run with recorded names and fast right after it with pseudonyms, and fast in the
> third, on the same data and the same requests. That fits a query plan that changed once
> PostgreSQL's automatic analyse had refreshed its statistics of the freshly imported events: the
> script analyses only the tables of this phase before it times a page. This is a reading of the
> order of the timings; no plan of an older page was recorded, and nothing was run to confirm it.
> The [benchmark of Phase 04](phase-04-analytics.md) measured 829.1 ms for the first page of the
> pairs of the most frequent transition of an order-to-cash log of this size.
>
> **The owner's decision of 2026-12-31.** The miss is accepted as a documented exception
> ([EX-3](../engineering/exceptions-and-release-blockers.md)). The target of 100 ms stays, the miss
> stays a miss, nothing was tuned and the benchmark was not run again. The two pages and the
> unconfirmed cause are [TB-56](../engineering/technical-backlog.md), to be investigated in Phase
> 09.

## Environment

|  |  |
| --- | --- |
| runs_in | container |
| os | Linux 6.12.76-linuxkit (aarch64) |
| cpu | aarch64 |
| logical_cpus | 10 |
| memory_gib | 7.7 |
| container_memory_limit | none |
| python | 3.12.16 |
| polars | 2.2.0 |
| postgresql | 18.7 |
| shared_buffers | 128MB |
| work_mem | 4MB |
| pulse_version | 0.1.0 |
| analysis_algorithm | 1.0.0 |
| evaluation_algorithm | 1.0.0 |
| settings | organization_max_events=1000000, organization_max_resources=5000, organization_max_pairs=100000, organization_lease_seconds=600, organization_max_attempts=3, sla_rule_max_bytes=16384, provenance_timeout_ms=5000, max_field_length=4096 |
| commit | e60f3a55731022f9763d03339c15a1e9da86a740 |
| trial | False |
| runs | 3 |
| page_requests | 5 |
| load_at_start | [0.46630859375, 0.728515625, 0.6962890625] |
| started | 2026-12-31T14:28:29+00:00 |
| free_gib_at_start | 14.8 |

## Failures of execution

None.

## Against the targets

| Measure | Of | Target | Measured | Status |
| --- | --- | --- | --- | --- |
| analysis, end to end | itsm | <= 7 s (derived) | 4.65 s | met |
| analysis, peak memory | itsm | <= 1 GiB (memory) | 0.889 GiB | met |
| analysis, stored | itsm | <= 90 MB (storage) | 80.8 MB | met |
| evaluation, end to end | itsm | <= 6 s (derived) | 2.4 s | met |
| evaluation, peak memory | itsm | <= 1 GiB (memory) | 0.703 GiB | met |
| evaluation, stored | itsm | <= 50 MB (storage) | 42.2 MB | met |
| first page, recorded, slowest: cases.may_return_to.first | itsm | <= 100 ms (page) | 15.4 ms | met |
| first page, pseudonymised, slowest: cases.may_return_to.first | itsm | <= 100 ms (page) | 14.2 ms | met |
| analysis, end to end | o2c | <= 9 s (derived) | 5.81 s | met |
| analysis, peak memory | o2c | <= 1 GiB (memory) | 0.956 GiB | met |
| analysis, stored | o2c | <= 140 MB (storage) | 127 MB | met |
| evaluation, end to end | o2c | <= 6 s (derived) | 2.04 s | met |
| evaluation, peak memory | o2c | <= 1 GiB (memory) | 0.633 GiB | met |
| evaluation, stored | o2c | <= 40 MB (storage) | 36.2 MB | met |
| first page, recorded, slowest: older.transition_pairs.first | o2c | <= 100 ms (page) | 212.8 ms | material |
| first page, pseudonymised, slowest: cases.returned_to.first | o2c | <= 100 ms (page) | 11.2 ms | met |
| analysis, end to end | onboarding | <= 11 s (derived) | 8.06 s | met |
| analysis, peak memory | onboarding | <= 1 GiB (memory) | 0.913 GiB | met |
| analysis, stored | onboarding | <= 190 MB (storage) | 171.8 MB | met |
| evaluation, end to end | onboarding | <= 6 s (derived) | 2.03 s | met |
| evaluation, peak memory | onboarding | <= 1 GiB (memory) | 0.696 GiB | met |
| evaluation, stored | onboarding | <= 40 MB (storage) | 29.9 MB | met |
| first page, recorded, slowest: cases.may_return_to.first | onboarding | <= 100 ms (page) | 8.2 ms | met |
| first page, pseudonymised, slowest: cases.may_return_to.first | onboarding | <= 100 ms (page) | 9.2 ms | met |
| analysis, end to end | itsm-dates | <= 7 s (derived) | 2.57 s | met |
| analysis, peak memory | itsm-dates | <= 1 GiB (memory) | 0.745 GiB | met |
| evaluation, end to end | itsm-dates | <= 6 s (derived) | 2.46 s | met |
| evaluation, peak memory | itsm-dates | <= 1 GiB (memory) | 0.684 GiB | met |
| first page, recorded, slowest: cases.returned_to.first | itsm-dates | <= 100 ms (page) | 15 ms | met |
| first page, pseudonymised, slowest: cases.returned_to.first | itsm-dates | <= 100 ms (page) | 15.7 ms | met |
| analysis, end to end | 5000 resources, 100000 pairs | <= 11 s (chosen) | 3.36 s | met |
| analysis, peak memory | 5000 resources, 100000 pairs | <= 1 GiB (memory) | 0.857 GiB | met |
| first page, recorded, slowest: cases.may_return_to.first | 5000 resources, 100000 pairs | <= 100 ms (page) | 8.4 ms | met |
| first page, pseudonymised, slowest: cases.returned_to.first | 5000 resources, 100000 pairs | <= 100 ms (page) | 8.4 ms | met |
| refusal, peak memory | one over: resource | <= 1 GiB (memory) | 0.517 GiB | met |
| refusal, peak memory | one over: pair | <= 1 GiB (memory) | 0.776 GiB | met |
| refusal, peak memory | one over: summed | <= 1 GiB (memory) | 0.392 GiB | met |
| peak memory | long names | <= 1 GiB (memory) | 0.613 GiB | met |
| first page, recorded, slowest: cases.pair_class_handover.first | long names | <= 100 ms (page) | 15.9 ms | met |
| first page, pseudonymised, slowest: cases.returns_returns.first | long names | <= 100 ms (page) | 25.9 ms | met |
| import, slowest accepted | bytes at 16384 | <= 100 ms (chosen) | 4.9 ms | met |
| import, slowest refused | brackets at the byte limit | <= 100 ms (chosen) | 9.5 ms | met |
| another request during an import | brackets at the byte limit | <= 100 ms (other) | 47.6 ms | met |

## log:itsm

Log: {"events": 1000000, "bytes": 79876352, "sha256": "7a138ab9c63e3442d3caf83ab29476d9ef1d7dc44afbc95bffd4313c32037310"}

| Computation | Runs, ms | Median ms | Peak MiB | Stored MB | Checksums |
| --- | --- | --- | --- | --- | --- |
| analysis | 6262, 4651, 4374 | 4651.0 | 910.3 | 80.82 | 1 |
| evaluation | 2987, 2396, 2279 | 2396.0 | 719.5 | 42.23 | 1 |

| Table | Rows | Heap bytes | Index bytes | Total bytes |
| --- | --- | --- | --- | --- |
| organization_result | 1 | 8192 | 49152 | 65536 |
| organization_resource | 5 | 8192 | 16384 | 32768 |
| organization_pair | 10 | 8192 | 32768 | 40960 |
| organization_case | 176920 | 27131904 | 8814592 | 35979264 |
| organization_handover | 191734 | 14811136 | 29859840 | 44703744 |
| sla_result | 1 | 8192 | 65536 | 81920 |
| sla_case | 176920 | 20971520 | 21143552 | 42147840 |

| Page | Recorded ms | Pseudonymised ms | Difference ms | Items | Bytes | Largest row | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| events.first | 2.0 | 2.2 | 0.2 | 100 | 25655 | 266 | 200 |
| events.by_case.first | 1.1 | 1.1 | 0.0 | 5 | 1318 | 265 | 200 |
| analyses.first | 1.5 |  |  | 1 | 361 | 330 | 200 |
| evaluations.first | 1.3 |  |  | 1 | 470 | 439 | 200 |
| rules.first | 1.0 |  |  | 1 | 290 | 259 | 200 |
| resources.first | 1.2 | 1.5 | 0.3 | 5 | 941 | 184 | 200 |
| resources.middle | 1.4 | 1.4 | 0.0 | 3 | 575 | 184 | 200 |
| resources.by_number.first | 1.2 | 1.3 | 0.1 | 1 | 211 | 180 | 200 |
| pairs.first | 1.7 | 1.7 | 0.0 | 10 | 1428 | 144 | 200 |
| pairs.middle | 1.7 | 1.8 | 0.1 | 5 | 731 | 144 | 200 |
| pairs.resource_most.first | 1.7 | 1.5 | -0.2 | 4 | 588 | 141 | 200 |
| pairs.resource_most.middle | 1.7 | 1.7 | 0.0 | 2 | 304 | 137 | 200 |
| pairs.with_handovers.first | 1.6 | 1.7 | 0.1 | 10 | 1428 | 144 | 200 |
| pairs.with_handovers.middle | 1.8 | 1.8 | 0.0 | 5 | 731 | 144 | 200 |
| pairs.without_handovers.first | 1.3 | 1.3 | 0.0 | 0 | 31 | 0 | 200 |
| cases.first | 3.4 | 3.6 | 0.2 | 100 | 38211 | 421 | 200 |
| cases.middle | 3.4 | 3.6 | 0.2 | 100 | 38394 | 493 | 200 |
| cases.by_id.first | 2.0 | 1.7 | -0.3 | 1 | 641 | 610 | 200 |
| cases.returns_returns.first | 5.2 | 5.0 | -0.2 | 100 | 48050 | 610 | 200 |
| cases.returns_returns.middle | 4.0 | 5.0 | 1.0 | 100 | 48224 | 579 | 200 |
| cases.returns_order_not_recorded.first | 7.1 | 7.1 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_none.first | 2.8 | 3.3 | 0.5 | 100 | 38211 | 421 | 200 |
| cases.returns_none.middle | 2.8 | 3.3 | 0.5 | 100 | 38255 | 456 | 200 |
| cases.returns_no_resource.first | 7.1 | 6.7 | -0.4 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.first | 6.9 | 6.3 | -0.6 | 0 | 31 | 0 | 200 |
| cases.resource_most.first | 2.9 | 3.3 | 0.4 | 100 | 38211 | 421 | 200 |
| cases.resource_most.middle | 2.9 | 3.3 | 0.4 | 100 | 38394 | 493 | 200 |
| cases.resource_least.first | 3.0 | 3.4 | 0.4 | 100 | 38588 | 497 | 200 |
| cases.resource_least.middle | 2.8 | 3.3 | 0.5 | 100 | 38527 | 494 | 200 |
| cases.resource_with.first | 2.8 | 3.3 | 0.5 | 100 | 38843 | 497 | 200 |
| cases.resource_with.middle | 2.8 | 3.4 | 0.6 | 100 | 38769 | 493 | 200 |
| cases.returned_to.first | 5.9 | 7.1 | 1.2 | 100 | 49193 | 616 | 200 |
| cases.returned_to.middle | 10.0 | 11.1 | 1.1 | 100 | 49917 | 616 | 200 |
| cases.may_return_to.first | 15.4 | 14.2 | -1.2 | 0 | 31 | 0 | 200 |
| cases.pair_class_handover.first | 2.8 | 3.3 | 0.5 | 100 | 38211 | 421 | 200 |
| cases.pair_class_handover.middle | 3.0 | 3.3 | 0.3 | 100 | 38394 | 493 | 200 |
| cases.pair_class_same_resource.first | 2.8 | 3.3 | 0.5 | 100 | 38442 | 497 | 200 |
| cases.pair_class_same_resource.middle | 2.8 | 3.4 | 0.6 | 100 | 38444 | 493 | 200 |
| cases.pair_class_resource_not_recorded.first | 2.8 | 3.3 | 0.5 | 100 | 38211 | 421 | 200 |
| cases.pair_class_resource_not_recorded.middle | 2.9 | 3.3 | 0.4 | 100 | 38394 | 493 | 200 |
| cases.pair_class_order_not_recorded.first | 6.4 | 6.1 | -0.3 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_True.first | 2.7 | 3.3 | 0.6 | 100 | 38211 | 421 | 200 |
| cases.unattributed_step_True.middle | 2.8 | 3.4 | 0.6 | 100 | 38394 | 493 | 200 |
| cases.other_events_True.first | 5.9 | 5.9 | 0.0 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_False.first | 10.2 | 9.7 | -0.5 | 1 | 370 | 339 | 200 |
| cases.other_events_False.first | 2.9 | 3.3 | 0.4 | 100 | 38211 | 421 | 200 |
| cases.other_events_False.middle | 2.9 | 3.3 | 0.4 | 100 | 38394 | 493 | 200 |
| handovers.of_case.first | 2.1 | 1.6 | -0.5 | 9 | 1497 | 166 | 200 |
| handovers.of_case.middle | 1.8 | 1.5 | -0.3 | 5 | 849 | 165 | 200 |
| handovers.from_most.first | 2.5 | 2.7 | 0.2 | 100 | 16307 | 162 | 200 |
| handovers.from_most.middle | 2.6 | 2.6 | 0.0 | 100 | 16199 | 160 | 200 |
| handovers.to_most.first | 1.4 | 1.3 | -0.1 | 0 | 31 | 0 | 200 |
| handovers.from_least.first | 2.2 | 2.7 | 0.5 | 100 | 16365 | 162 | 200 |
| handovers.from_least.middle | 2.3 | 2.8 | 0.5 | 100 | 15999 | 158 | 200 |
| handovers.to_least.first | 2.5 | 2.6 | 0.1 | 100 | 15886 | 160 | 200 |
| handovers.to_least.middle | 2.2 | 3.0 | 0.8 | 100 | 16404 | 164 | 200 |
| handovers.of_pair.first | 2.3 | 2.8 | 0.5 | 100 | 16304 | 162 | 200 |
| handovers.of_pair.middle | 2.7 | 2.8 | 0.1 | 100 | 16796 | 166 | 200 |
| sla_cases.first | 1.9 |  |  | 100 | 25723 | 266 | 200 |
| sla_cases.middle | 1.9 |  |  | 100 | 26085 | 280 | 200 |
| sla_cases.by_id.first | 1.4 |  |  | 1 | 284 | 253 | 200 |
| sla_cases.verdict_met.first | 2.1 |  |  | 100 | 26288 | 263 | 200 |
| sla_cases.verdict_met.middle | 2.4 |  |  | 100 | 26624 | 265 | 200 |
| sla_cases.verdict_breached.first | 2.1 |  |  | 100 | 27966 | 278 | 200 |
| sla_cases.verdict_breached.middle | 2.0 |  |  | 100 | 28194 | 280 | 200 |
| sla_cases.verdict_open.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_undetermined.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_not_applicable.first | 1.9 |  |  | 100 | 25720 | 266 | 200 |
| sla_cases.verdict_not_applicable.middle | 2.1 |  |  | 100 | 26016 | 269 | 200 |
| sla_cases.verdict_no_start.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_recorded.first | 2.9 |  |  | 100 | 27966 | 278 | 200 |
| sla_cases.detail_end_recorded.middle | 2.4 |  |  | 100 | 28194 | 280 | 200 |
| sla_cases.detail_end_not_recorded.first | 6.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.first | 6.1 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute.first | 6.0 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.first | 2.0 |  |  | 100 | 25676 | 255 | 200 |
| sla_cases.detail_other_value.middle | 2.0 |  |  | 100 | 25994 | 258 | 200 |
| sla_cases.detail_attribute_not_recorded.first | 2.0 |  |  | 100 | 26910 | 268 | 200 |
| sla_cases.detail_attribute_not_recorded.middle | 2.0 |  |  | 100 | 27094 | 269 | 200 |
| sla_cases.applies_yes.first | 2.3 |  |  | 100 | 26495 | 278 | 200 |
| sla_cases.applies_yes.middle | 2.2 |  |  | 100 | 27173 | 280 | 200 |
| sla_cases.applies_no.first | 1.9 |  |  | 100 | 25720 | 266 | 200 |
| sla_cases.applies_no.middle | 1.9 |  |  | 100 | 26016 | 269 | 200 |
| sla_cases.applies_not_recorded.first | 1.4 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.first | 6.6 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_False.first | 1.9 |  |  | 100 | 25723 | 266 | 200 |
| sla_cases.attribute_changed_False.middle | 2.1 |  |  | 100 | 26085 | 280 | 200 |

Plans of the first pages (the full text is in the raw file):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases | 0.043 | Index Scan using pk_organization_case on organization_case |
| cases.by_id | 0.016 | Index Scan using pk_organization_case on organization_case |
| cases.returns_returns | 0.902 | Index Scan using pk_organization_case on organization_case |
| cases.returns_order_not_recorded | 4.563 | Parallel Seq Scan on organization_case |
| cases.returns_none | 0.04 | Index Scan using pk_organization_case on organization_case |
| cases.returns_no_resource | 3.994 | Parallel Seq Scan on organization_case |
| cases.returns_without_steps | 3.635 | Parallel Seq Scan on organization_case |
| cases.resource_most | 0.051 | Index Scan using pk_organization_case on organization_case |
| cases.resource_least | 0.067 | Index Scan using pk_organization_case on organization_case |
| cases.resource_with | 0.07 | Index Scan using pk_organization_case on organization_case |
| cases.returned_to | 3.355 | Index Scan using pk_organization_case on organization_case |
| cases.may_return_to | 13.775 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_handover | 0.033 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_same_resource | 0.032 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_resource_not_recorded | 0.03 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_order_not_recorded | 3.78 | Parallel Seq Scan on organization_case |
| cases.unattributed_step_True | 0.031 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_True | 3.184 | Parallel Seq Scan on organization_case |
| cases.unattributed_step_False | 7.375 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_False | 0.032 | Index Scan using pk_organization_case on organization_case |
| handovers.of_case | 0.013 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_most | 0.024 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_most | 0.033 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.from_least | 0.06 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_least | 0.035 | Index Scan using pk_organization_handover on organization_handover |
| handovers.of_pair | 0.018 | Index Scan using ix_organization_handover_pair on organization_handover |
| sla_cases | 0.023 | Index Scan using pk_sla_case on sla_case |
| sla_cases.by_id | 0.008 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_met | 0.06 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_breached | 0.073 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_open | 0.01 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_undetermined | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_not_applicable | 0.02 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_no_start | 0.016 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.detail_end_recorded | 0.555 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_end_not_recorded | 4.501 | Parallel Seq Scan on sla_case |
| sla_cases.detail_order | 4.126 | Parallel Seq Scan on sla_case |
| sla_cases.detail_attribute | 3.935 | Parallel Seq Scan on sla_case |
| sla_cases.detail_other_value | 0.027 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_attribute_not_recorded | 0.124 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_yes | 0.158 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_no | 0.019 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_not_recorded | 0.009 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.attribute_changed_True | 5.283 | Seq Scan on sla_case |
| sla_cases.attribute_changed_False | 0.025 | Index Scan using pk_sla_case on sla_case |

## log:o2c

Log: {"events": 1000000, "bytes": 79457982, "sha256": "1b711476e1e7162ac03be76addd7947aebf2c5e318ad75e2207c7c8113284a13"}

| Computation | Runs, ms | Median ms | Peak MiB | Stored MB | Checksums |
| --- | --- | --- | --- | --- | --- |
| analysis | 6268, 5744, 5806 | 5806.0 | 978.7 | 126.96 | 1 |
| evaluation | 2040, 2053, 1959 | 2040.0 | 647.8 | 36.23 | 1 |

| Table | Rows | Heap bytes | Index bytes | Total bytes |
| --- | --- | --- | --- | --- |
| organization_result | 1 | 8192 | 49152 | 65536 |
| organization_resource | 6 | 8192 | 16384 | 32768 |
| organization_pair | 15 | 8192 | 32768 | 40960 |
| organization_case | 137431 | 23003136 | 6848512 | 29884416 |
| organization_handover | 417169 | 32112640 | 64790528 | 96935936 |
| sla_result | 1 | 8192 | 65536 | 81920 |
| sla_case | 137431 | 16777216 | 19341312 | 36151296 |

| Page | Recorded ms | Pseudonymised ms | Difference ms | Items | Bytes | Largest row | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| events.first | 1.8 | 2.2 | 0.4 | 100 | 25189 | 264 | 200 |
| events.by_case.first | 1.1 | 1.5 | 0.4 | 7 | 1771 | 261 | 200 |
| analyses.first | 1.2 |  |  | 1 | 358 | 327 | 200 |
| evaluations.first | 1.3 |  |  | 1 | 482 | 451 | 200 |
| rules.first | 0.9 |  |  | 1 | 297 | 266 | 200 |
| resources.first | 1.3 | 1.4 | 0.1 | 6 | 1097 | 183 | 200 |
| resources.middle | 1.3 | 1.7 | 0.4 | 3 | 562 | 179 | 200 |
| resources.by_number.first | 1.2 | 1.3 | 0.1 | 1 | 201 | 170 | 200 |
| pairs.first | 1.6 | 2.2 | 0.6 | 15 | 1991 | 138 | 200 |
| pairs.middle | 1.7 | 1.8 | 0.1 | 8 | 1093 | 138 | 200 |
| pairs.resource_most.first | 1.6 | 1.7 | 0.1 | 5 | 660 | 130 | 200 |
| pairs.resource_most.middle | 1.7 | 1.7 | 0.0 | 3 | 403 | 130 | 200 |
| pairs.with_handovers.first | 1.5 | 1.6 | 0.1 | 5 | 686 | 134 | 200 |
| pairs.with_handovers.middle | 1.7 | 1.7 | 0.0 | 3 | 422 | 134 | 200 |
| pairs.without_handovers.first | 1.7 | 1.6 | -0.1 | 10 | 1335 | 138 | 200 |
| pairs.without_handovers.middle | 1.6 | 1.6 | 0.0 | 5 | 694 | 137 | 200 |
| cases.first | 3.4 | 5.4 | 2.0 | 100 | 47593 | 475 | 200 |
| cases.middle | 3.0 | 4.4 | 1.4 | 100 | 47859 | 512 | 200 |
| cases.by_id.first | 1.6 | 1.8 | 0.2 | 1 | 543 | 512 | 200 |
| cases.returns_returns.first | 6.3 | 6.7 | 0.4 | 0 | 31 | 0 | 200 |
| cases.returns_order_not_recorded.first | 6.2 | 7.3 | 1.1 | 0 | 31 | 0 | 200 |
| cases.returns_none.first | 2.9 | 4.4 | 1.5 | 100 | 47593 | 475 | 200 |
| cases.returns_none.middle | 3.0 | 4.3 | 1.3 | 100 | 47859 | 512 | 200 |
| cases.returns_no_resource.first | 6.3 | 6.6 | 0.3 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.first | 5.3 | 5.6 | 0.3 | 0 | 31 | 0 | 200 |
| cases.resource_most.first | 3.0 | 4.1 | 1.1 | 100 | 47593 | 475 | 200 |
| cases.resource_most.middle | 3.1 | 4.1 | 1.0 | 100 | 47859 | 512 | 200 |
| cases.resource_least.first | 3.1 | 4.4 | 1.3 | 100 | 49787 | 513 | 200 |
| cases.resource_least.middle | 3.2 | 4.5 | 1.3 | 100 | 50225 | 513 | 200 |
| cases.resource_with.first | 3.0 | 4.2 | 1.2 | 100 | 47593 | 475 | 200 |
| cases.resource_with.middle | 3.1 | 4.2 | 1.1 | 100 | 47821 | 512 | 200 |
| cases.returned_to.first | 11.9 | 11.2 | -0.7 | 0 | 31 | 0 | 200 |
| cases.may_return_to.first | 11.4 | 11.2 | -0.2 | 0 | 31 | 0 | 200 |
| cases.pair_class_handover.first | 3.2 | 4.1 | 0.9 | 100 | 47593 | 475 | 200 |
| cases.pair_class_handover.middle | 3.0 | 4.1 | 1.1 | 100 | 47859 | 512 | 200 |
| cases.pair_class_same_resource.first | 3.7 | 4.0 | 0.3 | 100 | 36792 | 366 | 200 |
| cases.pair_class_same_resource.middle | 3.8 | 4.1 | 0.3 | 100 | 36792 | 366 | 200 |
| cases.pair_class_resource_not_recorded.first | 2.9 | 4.2 | 1.3 | 100 | 47593 | 475 | 200 |
| cases.pair_class_resource_not_recorded.middle | 2.9 | 4.1 | 1.2 | 100 | 47821 | 512 | 200 |
| cases.pair_class_order_not_recorded.first | 5.2 | 5.6 | 0.4 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_True.first | 3.2 | 4.1 | 0.9 | 100 | 47593 | 475 | 200 |
| cases.unattributed_step_True.middle | 3.1 | 4.4 | 1.3 | 100 | 47821 | 512 | 200 |
| cases.other_events_True.first | 3.2 | 4.6 | 1.4 | 100 | 47593 | 475 | 200 |
| cases.other_events_True.middle | 3.0 | 4.3 | 1.3 | 100 | 47821 | 512 | 200 |
| cases.unattributed_step_False.first | 4.1 | 4.1 | 0.0 | 100 | 36792 | 366 | 200 |
| cases.unattributed_step_False.middle | 3.7 | 4.1 | 0.4 | 100 | 36792 | 366 | 200 |
| cases.other_events_False.first | 3.5 | 4.2 | 0.7 | 100 | 36792 | 366 | 200 |
| cases.other_events_False.middle | 3.7 | 4.3 | 0.6 | 100 | 36792 | 366 | 200 |
| handovers.of_case.first | 1.6 | 1.6 | 0.0 | 4 | 628 | 154 | 200 |
| handovers.of_case.middle | 1.6 | 1.5 | -0.1 | 2 | 326 | 149 | 200 |
| handovers.from_most.first | 2.2 | 2.7 | 0.5 | 100 | 14666 | 145 | 200 |
| handovers.from_most.middle | 2.3 | 2.8 | 0.5 | 100 | 15298 | 151 | 200 |
| handovers.to_most.first | 1.3 | 1.2 | -0.1 | 0 | 31 | 0 | 200 |
| handovers.from_least.first | 2.1 | 2.6 | 0.5 | 100 | 15884 | 158 | 200 |
| handovers.from_least.middle | 2.3 | 2.7 | 0.4 | 100 | 16198 | 160 | 200 |
| handovers.to_least.first | 2.3 | 2.8 | 0.5 | 100 | 15061 | 150 | 200 |
| handovers.to_least.middle | 2.5 | 3.0 | 0.5 | 100 | 15395 | 152 | 200 |
| handovers.of_pair.first | 2.2 | 2.6 | 0.4 | 100 | 15064 | 149 | 200 |
| handovers.of_pair.middle | 2.3 | 2.6 | 0.3 | 100 | 15695 | 155 | 200 |
| sla_cases.first | 1.9 |  |  | 100 | 26314 | 275 | 200 |
| sla_cases.middle | 2.1 |  |  | 100 | 26967 | 281 | 200 |
| sla_cases.by_id.first | 1.3 |  |  | 1 | 302 | 271 | 200 |
| sla_cases.verdict_met.first | 1.9 |  |  | 100 | 26135 | 260 | 200 |
| sla_cases.verdict_met.middle | 2.0 |  |  | 100 | 26768 | 266 | 200 |
| sla_cases.verdict_breached.first | 2.0 |  |  | 100 | 27854 | 277 | 200 |
| sla_cases.verdict_breached.middle | 2.1 |  |  | 100 | 28292 | 281 | 200 |
| sla_cases.verdict_open.first | 1.9 |  |  | 100 | 23914 | 238 | 200 |
| sla_cases.verdict_open.middle | 1.9 |  |  | 100 | 23992 | 238 | 200 |
| sla_cases.verdict_undetermined.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_not_applicable.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_no_start.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_recorded.first | 2.0 |  |  | 100 | 27854 | 277 | 200 |
| sla_cases.detail_end_recorded.middle | 2.0 |  |  | 100 | 28292 | 281 | 200 |
| sla_cases.detail_end_not_recorded.first | 4.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.first | 4.6 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute.first | 4.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.first | 4.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute_not_recorded.first | 4.7 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_yes.first | 2.0 |  |  | 100 | 26314 | 275 | 200 |
| sla_cases.applies_yes.middle | 2.0 |  |  | 100 | 26967 | 281 | 200 |
| sla_cases.applies_no.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_not_recorded.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.first | 5.8 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_False.first | 1.9 |  |  | 100 | 26314 | 275 | 200 |
| sla_cases.attribute_changed_False.middle | 2.2 |  |  | 100 | 26967 | 281 | 200 |
| older.activity_events.first | 48.8 | 4.4 | -44.4 | 100 | 20220 | 200 | 200 |
| older.transition_pairs.first | 212.8 | 7.1 | -205.7 | 100 | 44904 | 447 | 200 |
| older.executions.first | 2.9 | 3.5 | 0.6 | 100 | 54294 | 541 | 200 |
| older.elapsed_pairs.first | 202.8 | 5.3 | -197.5 | 100 | 42909 | 428 | 200 |

Plans of the first pages (the full text is in the raw file):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases | 0.05 | Index Scan using pk_organization_case on organization_case |
| cases.by_id | 0.011 | Index Scan using pk_organization_case on organization_case |
| cases.returns_returns | 5.954 | Seq Scan on organization_case |
| cases.returns_order_not_recorded | 4.696 | Seq Scan on organization_case |
| cases.returns_none | 0.043 | Index Scan using pk_organization_case on organization_case |
| cases.returns_no_resource | 4.609 | Seq Scan on organization_case |
| cases.returns_without_steps | 3.827 | Seq Scan on organization_case |
| cases.resource_most | 0.05 | Index Scan using pk_organization_case on organization_case |
| cases.resource_least | 0.215 | Index Scan using pk_organization_case on organization_case |
| cases.resource_with | 0.044 | Index Scan using pk_organization_case on organization_case |
| cases.returned_to | 9.808 | Index Scan using pk_organization_case on organization_case |
| cases.may_return_to | 9.538 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_handover | 0.034 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_same_resource | 0.869 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_resource_not_recorded | 0.037 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_order_not_recorded | 3.732 | Seq Scan on organization_case |
| cases.unattributed_step_True | 0.032 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_True | 0.032 | Index Scan using pk_organization_case on organization_case |
| cases.unattributed_step_False | 0.965 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_False | 0.833 | Index Scan using pk_organization_case on organization_case |
| handovers.of_case | 0.013 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_most | 0.023 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_most | 0.045 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.from_least | 0.055 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_least | 0.284 | Index Scan using pk_organization_handover on organization_handover |
| handovers.of_pair | 0.02 | Index Scan using ix_organization_handover_pair on organization_handover |
| sla_cases | 0.023 | Index Scan using pk_sla_case on sla_case |
| sla_cases.by_id | 0.007 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_met | 0.019 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_breached | 0.038 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_open | 0.093 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_undetermined | 0.008 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_not_applicable | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_no_start | 0.011 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.detail_end_recorded | 0.072 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_end_not_recorded | 3.963 | Seq Scan on sla_case |
| sla_cases.detail_order | 3.296 | Seq Scan on sla_case |
| sla_cases.detail_attribute | 3.235 | Seq Scan on sla_case |
| sla_cases.detail_other_value | 4.011 | Seq Scan on sla_case |
| sla_cases.detail_attribute_not_recorded | 3.98 | Seq Scan on sla_case |
| sla_cases.applies_yes | 0.03 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_no | 0.01 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.applies_not_recorded | 0.009 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.attribute_changed_True | 4.389 | Seq Scan on sla_case |
| sla_cases.attribute_changed_False | 0.028 | Index Scan using pk_sla_case on sla_case |

## log:onboarding

Log: {"events": 1000000, "bytes": 91301803, "sha256": "3bcff0aa31fe4efa265b8f209d040666f062430457a75cef01055e56af387c6c"}

| Computation | Runs, ms | Median ms | Peak MiB | Stored MB | Checksums |
| --- | --- | --- | --- | --- | --- |
| analysis | 8659, 7725, 8058 | 8058.0 | 934.6 | 171.8 | 1 |
| evaluation | 2214, 2026, 1828 | 2026.0 | 713.0 | 29.95 | 1 |

| Table | Rows | Heap bytes | Index bytes | Total bytes |
| --- | --- | --- | --- | --- |
| organization_result | 1 | 8192 | 49152 | 65536 |
| organization_resource | 5 | 8192 | 16384 | 32768 |
| organization_pair | 10 | 8192 | 32768 | 40960 |
| organization_case | 122283 | 21954560 | 6103040 | 28090368 |
| organization_handover | 625751 | 48365568 | 95166464 | 143572992 |
| sla_result | 1 | 8192 | 65536 | 81920 |
| sla_case | 122283 | 14680064 | 15155200 | 29868032 |

| Page | Recorded ms | Pseudonymised ms | Difference ms | Items | Bytes | Largest row | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| events.first | 2.0 | 2.0 | 0.0 | 100 | 26933 | 281 | 200 |
| events.by_case.first | 1.1 | 1.0 | -0.1 | 8 | 2152 | 272 | 200 |
| analyses.first | 1.2 |  |  | 1 | 363 | 332 | 200 |
| evaluations.first | 1.4 |  |  | 1 | 483 | 452 | 200 |
| rules.first | 0.9 |  |  | 1 | 302 | 271 | 200 |
| resources.first | 1.2 | 1.4 | 0.2 | 5 | 929 | 189 | 200 |
| resources.middle | 1.3 | 1.2 | -0.1 | 3 | 571 | 186 | 200 |
| resources.by_number.first | 1.2 | 1.2 | 0.0 | 1 | 198 | 167 | 200 |
| pairs.first | 1.5 | 1.6 | 0.1 | 10 | 1332 | 141 | 200 |
| pairs.middle | 1.6 | 1.7 | 0.1 | 5 | 650 | 127 | 200 |
| pairs.resource_most.first | 1.6 | 1.5 | -0.1 | 4 | 573 | 141 | 200 |
| pairs.resource_most.middle | 1.7 | 1.7 | 0.0 | 2 | 291 | 132 | 200 |
| pairs.with_handovers.first | 1.6 | 1.6 | 0.0 | 9 | 1216 | 141 | 200 |
| pairs.with_handovers.middle | 1.6 | 1.8 | 0.2 | 5 | 664 | 129 | 200 |
| pairs.without_handovers.first | 1.4 | 1.4 | 0.0 | 1 | 146 | 115 | 200 |
| cases.first | 3.6 | 5.1 | 1.5 | 100 | 51256 | 545 | 200 |
| cases.middle | 3.2 | 4.6 | 1.4 | 100 | 51500 | 543 | 200 |
| cases.by_id.first | 1.7 | 1.7 | 0.0 | 1 | 576 | 545 | 200 |
| cases.returns_returns.first | 3.1 | 4.7 | 1.6 | 100 | 53040 | 545 | 200 |
| cases.returns_returns.middle | 3.1 | 4.5 | 1.4 | 100 | 52525 | 545 | 200 |
| cases.returns_order_not_recorded.first | 6.1 | 6.2 | 0.1 | 2 | 1104 | 554 | 200 |
| cases.returns_order_not_recorded.middle | 6.8 | 6.7 | -0.1 | 1 | 549 | 518 | 200 |
| cases.returns_none.first | 2.9 | 4.1 | 1.2 | 100 | 46798 | 468 | 200 |
| cases.returns_none.middle | 3.0 | 4.0 | 1.0 | 100 | 46802 | 468 | 200 |
| cases.returns_no_resource.first | 5.6 | 5.6 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.first | 5.0 | 5.1 | 0.1 | 0 | 31 | 0 | 200 |
| cases.resource_most.first | 3.1 | 4.7 | 1.6 | 100 | 51256 | 545 | 200 |
| cases.resource_most.middle | 3.4 | 4.6 | 1.2 | 100 | 51500 | 543 | 200 |
| cases.resource_least.first | 3.1 | 4.6 | 1.5 | 100 | 51256 | 545 | 200 |
| cases.resource_least.middle | 3.2 | 4.5 | 1.3 | 100 | 51500 | 543 | 200 |
| cases.resource_with.first | 3.1 | 4.5 | 1.4 | 100 | 51256 | 545 | 200 |
| cases.resource_with.middle | 3.1 | 4.7 | 1.6 | 100 | 51500 | 543 | 200 |
| cases.returned_to.first | 3.1 | 5.0 | 1.9 | 100 | 53490 | 545 | 200 |
| cases.returned_to.middle | 3.1 | 4.8 | 1.7 | 100 | 53318 | 545 | 200 |
| cases.may_return_to.first | 8.2 | 9.2 | 1.0 | 4 | 2214 | 554 | 200 |
| cases.may_return_to.middle | 7.9 | 8.3 | 0.4 | 2 | 1116 | 542 | 200 |
| cases.pair_class_handover.first | 3.0 | 5.0 | 2.0 | 100 | 51256 | 545 | 200 |
| cases.pair_class_handover.middle | 3.0 | 5.3 | 2.3 | 100 | 51500 | 543 | 200 |
| cases.pair_class_same_resource.first | 3.3 | 4.5 | 1.2 | 100 | 51256 | 545 | 200 |
| cases.pair_class_same_resource.middle | 3.0 | 4.6 | 1.6 | 100 | 51500 | 543 | 200 |
| cases.pair_class_resource_not_recorded.first | 4.7 | 5.0 | 0.3 | 0 | 31 | 0 | 200 |
| cases.pair_class_order_not_recorded.first | 5.2 | 5.5 | 0.3 | 7 | 3781 | 554 | 200 |
| cases.pair_class_order_not_recorded.middle | 6.1 | 5.6 | -0.5 | 4 | 2178 | 542 | 200 |
| cases.unattributed_step_True.first | 7.7 | 7.7 | 0.0 | 0 | 31 | 0 | 200 |
| cases.other_events_True.first | 6.2 | 4.4 | -1.8 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_False.first | 3.8 | 4.7 | 0.9 | 100 | 51256 | 545 | 200 |
| cases.unattributed_step_False.middle | 3.2 | 4.5 | 1.3 | 100 | 51500 | 543 | 200 |
| cases.other_events_False.first | 3.2 | 4.7 | 1.5 | 100 | 51256 | 545 | 200 |
| cases.other_events_False.middle | 3.1 | 4.5 | 1.4 | 100 | 51500 | 543 | 200 |
| handovers.of_case.first | 1.5 | 1.6 | 0.1 | 8 | 1293 | 160 | 200 |
| handovers.of_case.middle | 1.7 | 1.6 | -0.1 | 4 | 667 | 160 | 200 |
| handovers.from_most.first | 2.2 | 2.6 | 0.4 | 100 | 15631 | 155 | 200 |
| handovers.from_most.middle | 2.3 | 2.7 | 0.4 | 100 | 16299 | 161 | 200 |
| handovers.to_most.first | 2.3 | 2.5 | 0.2 | 100 | 15412 | 155 | 200 |
| handovers.to_most.middle | 2.4 | 2.6 | 0.2 | 100 | 16008 | 161 | 200 |
| handovers.from_least.first | 2.3 | 2.5 | 0.2 | 100 | 15577 | 155 | 200 |
| handovers.from_least.middle | 2.2 | 2.6 | 0.4 | 100 | 15799 | 156 | 200 |
| handovers.to_least.first | 2.3 | 2.5 | 0.2 | 100 | 14866 | 153 | 200 |
| handovers.to_least.middle | 2.2 | 2.7 | 0.5 | 100 | 15656 | 159 | 200 |
| handovers.of_pair.first | 2.3 | 2.5 | 0.2 | 100 | 15680 | 157 | 200 |
| handovers.of_pair.middle | 2.4 | 2.6 | 0.2 | 100 | 16296 | 161 | 200 |
| sla_cases.first | 2.0 |  |  | 100 | 25799 | 275 | 200 |
| sla_cases.middle | 2.1 |  |  | 100 | 26247 | 281 | 200 |
| sla_cases.by_id.first | 1.3 |  |  | 1 | 284 | 253 | 200 |
| sla_cases.verdict_met.first | 2.1 |  |  | 100 | 26333 | 262 | 200 |
| sla_cases.verdict_met.middle | 2.0 |  |  | 100 | 26794 | 266 | 200 |
| sla_cases.verdict_breached.first | 1.9 |  |  | 100 | 28065 | 280 | 200 |
| sla_cases.verdict_breached.middle | 1.9 |  |  | 100 | 28302 | 282 | 200 |
| sla_cases.verdict_open.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_undetermined.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_not_applicable.first | 1.9 |  |  | 100 | 25691 | 256 | 200 |
| sla_cases.verdict_not_applicable.middle | 1.9 |  |  | 100 | 25994 | 258 | 200 |
| sla_cases.verdict_no_start.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_recorded.first | 2.2 |  |  | 100 | 28065 | 280 | 200 |
| sla_cases.detail_end_recorded.middle | 2.2 |  |  | 100 | 28302 | 282 | 200 |
| sla_cases.detail_end_not_recorded.first | 5.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.first | 4.7 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute.first | 4.6 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.first | 1.9 |  |  | 100 | 25691 | 256 | 200 |
| sla_cases.detail_other_value.middle | 1.8 |  |  | 100 | 25994 | 258 | 200 |
| sla_cases.detail_attribute_not_recorded.first | 4.8 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_yes.first | 2.0 |  |  | 100 | 26404 | 277 | 200 |
| sla_cases.applies_yes.middle | 2.3 |  |  | 100 | 26976 | 282 | 200 |
| sla_cases.applies_no.first | 1.9 |  |  | 100 | 25691 | 256 | 200 |
| sla_cases.applies_no.middle | 1.9 |  |  | 100 | 25994 | 258 | 200 |
| sla_cases.applies_not_recorded.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.first | 5.8 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_False.first | 1.9 |  |  | 100 | 25799 | 275 | 200 |
| sla_cases.attribute_changed_False.middle | 2.0 |  |  | 100 | 26247 | 281 | 200 |

Plans of the first pages (the full text is in the raw file):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases | 0.052 | Index Scan using pk_organization_case on organization_case |
| cases.by_id | 0.013 | Index Scan using pk_organization_case on organization_case |
| cases.returns_returns | 0.045 | Index Scan using pk_organization_case on organization_case |
| cases.returns_order_not_recorded | 5.685 | Seq Scan on organization_case |
| cases.returns_none | 0.062 | Index Scan using pk_organization_case on organization_case |
| cases.returns_no_resource | 4.727 | Seq Scan on organization_case |
| cases.returns_without_steps | 3.956 | Seq Scan on organization_case |
| cases.resource_most | 0.051 | Index Scan using pk_organization_case on organization_case |
| cases.resource_least | 0.051 | Index Scan using pk_organization_case on organization_case |
| cases.resource_with | 0.044 | Index Scan using pk_organization_case on organization_case |
| cases.returned_to | 0.049 | Index Scan using pk_organization_case on organization_case |
| cases.may_return_to | 6.923 | Seq Scan on organization_case |
| cases.pair_class_handover | 0.038 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_same_resource | 0.035 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_resource_not_recorded | 3.371 | Seq Scan on organization_case |
| cases.pair_class_order_not_recorded | 4.419 | Seq Scan on organization_case |
| cases.unattributed_step_True | 7.073 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_True | 3.064 | Seq Scan on organization_case |
| cases.unattributed_step_False | 0.038 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_False | 0.035 | Index Scan using pk_organization_case on organization_case |
| handovers.of_case | 0.026 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_most | 0.036 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_most | 0.032 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_least | 0.027 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_least | 0.042 | Index Scan using pk_organization_handover on organization_handover |
| handovers.of_pair | 0.025 | Index Scan using ix_organization_handover_pair on organization_handover |
| sla_cases | 0.023 | Index Scan using pk_sla_case on sla_case |
| sla_cases.by_id | 0.008 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_met | 0.041 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_breached | 0.055 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_open | 0.009 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_undetermined | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_not_applicable | 0.023 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_no_start | 0.008 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.detail_end_recorded | 0.288 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_end_not_recorded | 3.959 | Seq Scan on sla_case |
| sla_cases.detail_order | 3.475 | Seq Scan on sla_case |
| sla_cases.detail_attribute | 3.465 | Seq Scan on sla_case |
| sla_cases.detail_other_value | 0.025 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_attribute_not_recorded | 3.449 | Seq Scan on sla_case |
| sla_cases.applies_yes | 0.049 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_no | 0.022 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.applies_not_recorded | 0.009 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.attribute_changed_True | 3.965 | Seq Scan on sla_case |
| sla_cases.attribute_changed_False | 0.027 | Index Scan using pk_sla_case on sla_case |

## log:itsm-dates

Log: {"events": 1000000, "bytes": 64876352, "sha256": "4dc3383ddb83ff29dcb1270a4ecf4f0c9ae3c37b60d4568397c000fd1f239df7"}

| Computation | Runs, ms | Median ms | Peak MiB | Stored MB | Checksums |
| --- | --- | --- | --- | --- | --- |
| analysis | 2588, 2570, 2423 | 2570.0 | 762.6 | 41.69 | 1 |
| evaluation | 2457, 2669, 2276 | 2457.0 | 700.4 | 50.98 | 1 |

| Table | Rows | Heap bytes | Index bytes | Total bytes |
| --- | --- | --- | --- | --- |
| organization_result | 1 | 8192 | 49152 | 65536 |
| organization_resource | 5 | 8192 | 16384 | 32768 |
| organization_pair | 10 | 8192 | 32768 | 40960 |
| organization_case | 176920 | 31326208 | 8814592 | 40173568 |
| organization_handover | 5005 | 589824 | 753664 | 1376256 |
| sla_result | 1 | 8192 | 65536 | 81920 |
| sla_case | 176920 | 20971520 | 29892608 | 50896896 |

| Page | Recorded ms | Pseudonymised ms | Difference ms | Items | Bytes | Largest row | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| events.first | 1.9 | 2.2 | 0.3 | 100 | 25655 | 266 | 200 |
| events.by_case.first | 1.0 | 1.1 | 0.1 | 5 | 1318 | 265 | 200 |
| analyses.first | 1.2 |  |  | 1 | 361 | 330 | 200 |
| evaluations.first | 1.3 |  |  | 1 | 470 | 439 | 200 |
| rules.first | 0.9 |  |  | 1 | 290 | 259 | 200 |
| resources.first | 1.3 | 1.4 | 0.1 | 5 | 936 | 183 | 200 |
| resources.middle | 1.3 | 1.3 | 0.0 | 3 | 569 | 182 | 200 |
| resources.by_number.first | 1.2 | 1.4 | 0.2 | 1 | 214 | 183 | 200 |
| pairs.first | 1.6 | 2.0 | 0.4 | 10 | 1388 | 140 | 200 |
| pairs.middle | 1.7 | 1.7 | 0.0 | 5 | 701 | 138 | 200 |
| pairs.resource_most.first | 1.5 | 1.6 | 0.1 | 4 | 584 | 140 | 200 |
| pairs.resource_most.middle | 1.6 | 1.7 | 0.1 | 2 | 312 | 140 | 200 |
| pairs.with_handovers.first | 1.5 | 1.5 | 0.0 | 4 | 584 | 140 | 200 |
| pairs.with_handovers.middle | 1.5 | 1.6 | 0.1 | 2 | 312 | 140 | 200 |
| pairs.without_handovers.first | 1.4 | 1.5 | 0.1 | 6 | 834 | 138 | 200 |
| pairs.without_handovers.middle | 1.6 | 1.6 | 0.0 | 3 | 429 | 134 | 200 |
| cases.first | 2.8 | 3.6 | 0.8 | 100 | 43041 | 514 | 200 |
| cases.middle | 3.0 | 3.7 | 0.7 | 100 | 42943 | 586 | 200 |
| cases.by_id.first | 1.7 | 1.6 | -0.1 | 1 | 411 | 380 | 200 |
| cases.returns_returns.first | 6.7 | 7.4 | 0.7 | 0 | 31 | 0 | 200 |
| cases.returns_order_not_recorded.first | 3.1 | 3.9 | 0.8 | 100 | 45166 | 588 | 200 |
| cases.returns_order_not_recorded.middle | 3.2 | 3.9 | 0.7 | 100 | 44718 | 586 | 200 |
| cases.returns_none.first | 3.2 | 3.5 | 0.3 | 100 | 37956 | 380 | 200 |
| cases.returns_none.middle | 2.9 | 3.4 | 0.5 | 100 | 37958 | 380 | 200 |
| cases.returns_no_resource.first | 8.8 | 7.4 | -1.4 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.first | 7.1 | 6.9 | -0.2 | 0 | 31 | 0 | 200 |
| cases.resource_most.first | 2.9 | 4.0 | 1.1 | 100 | 43041 | 514 | 200 |
| cases.resource_most.middle | 2.8 | 3.7 | 0.9 | 100 | 42943 | 586 | 200 |
| cases.resource_least.first | 2.9 | 3.7 | 0.8 | 100 | 43676 | 588 | 200 |
| cases.resource_least.middle | 2.9 | 3.8 | 0.9 | 100 | 44005 | 581 | 200 |
| cases.resource_with.first | 2.9 | 3.8 | 0.9 | 100 | 43992 | 588 | 200 |
| cases.resource_with.middle | 3.0 | 3.7 | 0.7 | 100 | 43557 | 586 | 200 |
| cases.returned_to.first | 15.0 | 15.7 | 0.7 | 0 | 31 | 0 | 200 |
| cases.may_return_to.first | 3.3 | 4.3 | 1.0 | 100 | 45714 | 588 | 200 |
| cases.may_return_to.middle | 3.2 | 4.0 | 0.8 | 100 | 44797 | 586 | 200 |
| cases.pair_class_handover.first | 3.1 | 3.6 | 0.5 | 100 | 37944 | 380 | 200 |
| cases.pair_class_handover.middle | 3.1 | 3.5 | 0.4 | 100 | 37960 | 380 | 200 |
| cases.pair_class_same_resource.first | 2.9 | 3.7 | 0.8 | 100 | 38999 | 473 | 200 |
| cases.pair_class_same_resource.middle | 2.9 | 3.6 | 0.7 | 100 | 39403 | 547 | 200 |
| cases.pair_class_resource_not_recorded.first | 2.8 | 3.7 | 0.9 | 100 | 40765 | 514 | 200 |
| cases.pair_class_resource_not_recorded.middle | 2.8 | 3.7 | 0.9 | 100 | 40637 | 514 | 200 |
| cases.pair_class_order_not_recorded.first | 2.8 | 3.9 | 1.1 | 100 | 43548 | 514 | 200 |
| cases.pair_class_order_not_recorded.middle | 2.8 | 3.7 | 0.9 | 100 | 43191 | 586 | 200 |
| cases.unattributed_step_True.first | 2.7 | 3.8 | 1.1 | 100 | 43041 | 514 | 200 |
| cases.unattributed_step_True.middle | 2.9 | 3.8 | 0.9 | 100 | 42941 | 586 | 200 |
| cases.other_events_True.first | 6.3 | 6.6 | 0.3 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_False.first | 10.9 | 10.5 | -0.4 | 1 | 370 | 339 | 200 |
| cases.other_events_False.first | 3.0 | 3.9 | 0.9 | 100 | 43041 | 514 | 200 |
| cases.other_events_False.middle | 3.2 | 3.9 | 0.7 | 100 | 42943 | 586 | 200 |
| handovers.of_case.first | 1.7 | 1.6 | -0.1 | 1 | 191 | 160 | 200 |
| handovers.from_most.first | 2.3 | 2.7 | 0.4 | 100 | 16567 | 164 | 200 |
| handovers.from_most.middle | 2.4 | 2.8 | 0.4 | 100 | 16175 | 160 | 200 |
| handovers.to_most.first | 1.3 | 1.2 | -0.1 | 0 | 31 | 0 | 200 |
| handovers.from_least.first | 1.2 | 1.2 | 0.0 | 0 | 31 | 0 | 200 |
| handovers.to_least.first | 2.1 | 2.6 | 0.5 | 100 | 16172 | 160 | 200 |
| handovers.to_least.middle | 2.3 | 2.8 | 0.5 | 100 | 16396 | 162 | 200 |
| handovers.of_pair.first | 2.2 | 2.8 | 0.6 | 100 | 16172 | 160 | 200 |
| handovers.of_pair.middle | 2.3 | 2.7 | 0.4 | 100 | 16396 | 162 | 200 |
| sla_cases.first | 2.0 |  |  | 100 | 25654 | 274 | 200 |
| sla_cases.middle | 2.0 |  |  | 100 | 25914 | 280 | 200 |
| sla_cases.by_id.first | 1.3 |  |  | 1 | 283 | 252 | 200 |
| sla_cases.verdict_met.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_breached.first | 2.0 |  |  | 100 | 27962 | 278 | 200 |
| sla_cases.verdict_breached.middle | 2.0 |  |  | 100 | 28194 | 280 | 200 |
| sla_cases.verdict_open.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_undetermined.first | 1.9 |  |  | 100 | 24928 | 248 | 200 |
| sla_cases.verdict_undetermined.middle | 1.9 |  |  | 100 | 25094 | 249 | 200 |
| sla_cases.verdict_not_applicable.first | 1.9 |  |  | 100 | 25635 | 266 | 200 |
| sla_cases.verdict_not_applicable.middle | 1.9 |  |  | 100 | 25931 | 269 | 200 |
| sla_cases.verdict_no_start.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_recorded.first | 2.7 |  |  | 100 | 27962 | 278 | 200 |
| sla_cases.detail_end_recorded.middle | 2.6 |  |  | 100 | 28194 | 280 | 200 |
| sla_cases.detail_end_not_recorded.first | 5.9 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.first | 2.1 |  |  | 100 | 24928 | 248 | 200 |
| sla_cases.detail_order.middle | 2.0 |  |  | 100 | 25094 | 249 | 200 |
| sla_cases.detail_attribute.first | 5.6 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.first | 1.9 |  |  | 100 | 25591 | 255 | 200 |
| sla_cases.detail_other_value.middle | 1.9 |  |  | 100 | 25908 | 258 | 200 |
| sla_cases.detail_attribute_not_recorded.first | 1.9 |  |  | 100 | 26827 | 268 | 200 |
| sla_cases.detail_attribute_not_recorded.middle | 2.2 |  |  | 100 | 27014 | 269 | 200 |
| sla_cases.applies_yes.first | 2.2 |  |  | 100 | 25406 | 278 | 200 |
| sla_cases.applies_yes.middle | 2.0 |  |  | 100 | 25528 | 280 | 200 |
| sla_cases.applies_no.first | 1.9 |  |  | 100 | 25635 | 266 | 200 |
| sla_cases.applies_no.middle | 2.0 |  |  | 100 | 25931 | 269 | 200 |
| sla_cases.applies_not_recorded.first | 2.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.first | 7.0 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_False.first | 2.0 |  |  | 100 | 25654 | 274 | 200 |
| sla_cases.attribute_changed_False.middle | 2.1 |  |  | 100 | 25914 | 280 | 200 |

Plans of the first pages (the full text is in the raw file):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases | 0.064 | Index Scan using pk_organization_case on organization_case |
| cases.by_id | 0.013 | Index Scan using pk_organization_case on organization_case |
| cases.returns_returns | 6.434 | Parallel Seq Scan on organization_case |
| cases.returns_order_not_recorded | 0.064 | Index Scan using pk_organization_case on organization_case |
| cases.returns_none | 0.102 | Index Scan using pk_organization_case on organization_case |
| cases.returns_no_resource | 6.566 | Parallel Seq Scan on organization_case |
| cases.returns_without_steps | 4.742 | Parallel Seq Scan on organization_case |
| cases.resource_most | 0.049 | Index Scan using pk_organization_case on organization_case |
| cases.resource_least | 0.059 | Index Scan using pk_organization_case on organization_case |
| cases.resource_with | 0.064 | Index Scan using pk_organization_case on organization_case |
| cases.returned_to | 12.656 | Index Scan using pk_organization_case on organization_case |
| cases.may_return_to | 0.048 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_handover | 0.197 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_same_resource | 0.107 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_resource_not_recorded | 0.091 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_order_not_recorded | 0.033 | Index Scan using pk_organization_case on organization_case |
| cases.unattributed_step_True | 0.04 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_True | 4.952 | Parallel Seq Scan on organization_case |
| cases.unattributed_step_False | 8.858 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_False | 0.038 | Index Scan using pk_organization_case on organization_case |
| handovers.of_case | 0.01 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_most | 0.024 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_most | 0.027 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.from_least | 0.006 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_least | 0.032 | Index Scan using pk_organization_handover on organization_handover |
| handovers.of_pair | 0.021 | Index Scan using ix_organization_handover_pair on organization_handover |
| sla_cases | 0.022 | Index Scan using pk_sla_case on sla_case |
| sla_cases.by_id | 0.008 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_met | 0.013 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_breached | 0.089 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_open | 0.019 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_undetermined | 0.041 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_not_applicable | 0.019 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_no_start | 0.009 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.detail_end_recorded | 1.017 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_end_not_recorded | 4.8 | Parallel Seq Scan on sla_case |
| sla_cases.detail_order | 0.141 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_attribute | 4.255 | Parallel Seq Scan on sla_case |
| sla_cases.detail_other_value | 0.024 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_attribute_not_recorded | 0.125 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_yes | 0.172 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_no | 0.037 | Index Scan using pk_sla_case on sla_case |
| sla_cases.applies_not_recorded | 1.924 | Bitmap Heap Scan on sla_case; Bitmap Index Scan on ix_sla_case_verdict |
| sla_cases.attribute_changed_True | 6.404 | Seq Scan on sla_case |
| sla_cases.attribute_changed_False | 0.027 | Index Scan using pk_sla_case on sla_case |

## limits

At the limits: 5000 resources, 100000 pairs.

Log: {"events": 1000000, "bytes": 51000046, "sha256": "506bbfeac4e5bf7c9aeabf74a4f8d69aa40acc584d698b8fe47b96a847934330"}

| Computation | Runs, ms | Median ms | Peak MiB | Stored MB | Checksums |
| --- | --- | --- | --- | --- | --- |
| analysis | 3535, 3361, 3323 | 3361.0 | 877.8 | 58.82 | 1 |
| evaluation | 1399, 1309, 1265 | 1309.0 | 540.7 | 18.91 | 1 |

| Table | Rows | Heap bytes | Index bytes | Total bytes |
| --- | --- | --- | --- | --- |
| organization_result | 1 | 8192 | 49152 | 65536 |
| organization_resource | 5000 | 851968 | 221184 | 1105920 |
| organization_pair | 100000 | 8585216 | 10059776 | 18669568 |
| organization_case | 100000 | 15007744 | 4997120 | 20037632 |
| organization_handover | 100000 | 7995392 | 10911744 | 18939904 |
| sla_result | 1 | 8192 | 65536 | 81920 |
| sla_case | 100000 | 7864320 | 10928128 | 18825216 |

| Page | Recorded ms | Pseudonymised ms | Difference ms | Items | Bytes | Largest row | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| events.first | 2.0 | 2.0 | 0.0 | 100 | 20926 | 208 | 200 |
| events.by_case.first | 1.1 | 1.1 | 0.0 | 10 | 2101 | 207 | 200 |
| analyses.first | 1.2 |  |  | 1 | 361 | 330 | 200 |
| evaluations.first | 1.3 |  |  | 1 | 458 | 427 | 200 |
| rules.first | 0.9 |  |  | 1 | 287 | 256 | 200 |
| resources.first | 2.1 | 2.5 | 0.4 | 100 | 16479 | 164 | 200 |
| resources.middle | 2.1 | 2.4 | 0.3 | 100 | 16688 | 165 | 200 |
| resources.by_number.first | 1.2 | 1.3 | 0.1 | 1 | 193 | 162 | 200 |
| pairs.first | 2.9 | 2.9 | 0.0 | 100 | 11650 | 116 | 200 |
| pairs.middle | 5.0 | 5.5 | 0.5 | 100 | 12095 | 119 | 200 |
| pairs.resource_most.first | 4.5 | 4.5 | 0.0 | 40 | 4662 | 116 | 200 |
| pairs.resource_most.middle | 2.7 | 2.7 | 0.0 | 20 | 2370 | 116 | 200 |
| pairs.with_handovers.first | 2.2 | 2.7 | 0.5 | 100 | 11650 | 116 | 200 |
| pairs.with_handovers.middle | 4.9 | 5.4 | 0.5 | 100 | 12095 | 119 | 200 |
| pairs.without_handovers.first | 1.3 | 1.2 | -0.1 | 0 | 31 | 0 | 200 |
| cases.first | 2.8 | 3.2 | 0.4 | 100 | 36261 | 361 | 200 |
| cases.middle | 2.8 | 3.3 | 0.5 | 100 | 36791 | 366 | 200 |
| cases.by_id.first | 1.6 | 1.7 | 0.1 | 1 | 391 | 360 | 200 |
| cases.returns_returns.first | 5.1 | 4.9 | -0.2 | 0 | 31 | 0 | 200 |
| cases.returns_order_not_recorded.first | 4.8 | 4.7 | -0.1 | 0 | 31 | 0 | 200 |
| cases.returns_none.first | 2.9 | 3.2 | 0.3 | 100 | 36261 | 361 | 200 |
| cases.returns_none.middle | 2.8 | 3.3 | 0.5 | 100 | 36791 | 366 | 200 |
| cases.returns_no_resource.first | 4.9 | 4.9 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.first | 4.3 | 4.2 | -0.1 | 0 | 31 | 0 | 200 |
| cases.resource_most.first | 6.8 | 7.0 | 0.2 | 40 | 14542 | 363 | 200 |
| cases.resource_most.middle | 6.4 | 6.7 | 0.3 | 20 | 7310 | 363 | 200 |
| cases.resource_least.first | 6.9 | 7.1 | 0.2 | 40 | 14542 | 363 | 200 |
| cases.resource_least.middle | 6.3 | 6.6 | 0.3 | 20 | 7310 | 363 | 200 |
| cases.resource_with.first | 6.3 | 6.2 | -0.1 | 1 | 391 | 360 | 200 |
| cases.returned_to.first | 7.9 | 8.4 | 0.5 | 0 | 31 | 0 | 200 |
| cases.may_return_to.first | 8.4 | 8.1 | -0.3 | 0 | 31 | 0 | 200 |
| cases.pair_class_handover.first | 2.8 | 3.3 | 0.5 | 100 | 36261 | 361 | 200 |
| cases.pair_class_handover.middle | 2.8 | 3.3 | 0.5 | 100 | 36791 | 366 | 200 |
| cases.pair_class_same_resource.first | 2.8 | 3.3 | 0.5 | 100 | 36261 | 361 | 200 |
| cases.pair_class_same_resource.middle | 2.8 | 3.2 | 0.4 | 100 | 36791 | 366 | 200 |
| cases.pair_class_resource_not_recorded.first | 4.1 | 4.1 | 0.0 | 0 | 31 | 0 | 200 |
| cases.pair_class_order_not_recorded.first | 4.5 | 4.4 | -0.1 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_True.first | 5.6 | 5.7 | 0.1 | 0 | 31 | 0 | 200 |
| cases.other_events_True.first | 3.7 | 3.8 | 0.1 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_False.first | 2.8 | 3.3 | 0.5 | 100 | 36261 | 361 | 200 |
| cases.unattributed_step_False.middle | 2.8 | 3.3 | 0.5 | 100 | 36791 | 366 | 200 |
| cases.other_events_False.first | 2.7 | 3.2 | 0.5 | 100 | 36261 | 361 | 200 |
| cases.other_events_False.middle | 2.7 | 3.3 | 0.6 | 100 | 36791 | 366 | 200 |
| handovers.of_case.first | 1.5 | 1.5 | 0.0 | 1 | 165 | 134 | 200 |
| handovers.from_most.first | 1.7 | 1.8 | 0.1 | 20 | 2800 | 139 | 200 |
| handovers.from_most.middle | 1.6 | 1.7 | 0.1 | 10 | 1430 | 139 | 200 |
| handovers.to_most.first | 4.0 | 4.2 | 0.2 | 20 | 2990 | 147 | 200 |
| handovers.to_most.middle | 1.7 | 1.7 | 0.0 | 10 | 1510 | 147 | 200 |
| handovers.from_least.first | 1.6 | 1.7 | 0.1 | 20 | 2800 | 139 | 200 |
| handovers.from_least.middle | 1.6 | 1.6 | 0.0 | 10 | 1430 | 139 | 200 |
| handovers.to_least.first | 4.6 | 4.2 | -0.4 | 20 | 2990 | 147 | 200 |
| handovers.to_least.middle | 1.7 | 1.6 | -0.1 | 10 | 1510 | 147 | 200 |
| handovers.of_pair.first | 1.5 | 1.6 | 0.1 | 1 | 165 | 134 | 200 |
| sla_cases.first | 1.9 |  |  | 100 | 22291 | 221 | 200 |
| sla_cases.middle | 1.9 |  |  | 100 | 22291 | 221 | 200 |
| sla_cases.by_id.first | 1.2 |  |  | 1 | 252 | 221 | 200 |
| sla_cases.verdict_met.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_breached.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_open.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_undetermined.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_not_applicable.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_no_start.first | 2.0 |  |  | 100 | 22291 | 221 | 200 |
| sla_cases.verdict_no_start.middle | 2.0 |  |  | 100 | 22291 | 221 | 200 |
| sla_cases.detail_end_recorded.first | 4.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_not_recorded.first | 4.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.first | 4.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute.first | 4.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.first | 4.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute_not_recorded.first | 4.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_yes.first | 2.0 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_no.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_not_recorded.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.first | 4.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_False.first | 2.1 |  |  | 100 | 22291 | 221 | 200 |
| sla_cases.attribute_changed_False.middle | 1.9 |  |  | 100 | 22291 | 221 | 200 |

Plans of the first pages (the full text is in the raw file):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases | 0.052 | Index Scan using pk_organization_case on organization_case |
| cases.by_id | 0.011 | Index Scan using pk_organization_case on organization_case |
| cases.returns_returns | 4.381 | Seq Scan on organization_case |
| cases.returns_order_not_recorded | 3.498 | Seq Scan on organization_case |
| cases.returns_none | 0.037 | Index Scan using pk_organization_case on organization_case |
| cases.returns_no_resource | 3.373 | Seq Scan on organization_case |
| cases.returns_without_steps | 2.852 | Seq Scan on organization_case |
| cases.resource_most | 5.883 | Seq Scan on organization_case |
| cases.resource_least | 5.785 | Seq Scan on organization_case |
| cases.resource_with | 5.034 | Seq Scan on organization_case |
| cases.returned_to | 7.212 | Index Scan using pk_organization_case on organization_case |
| cases.may_return_to | 6.601 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_handover | 0.033 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_same_resource | 0.032 | Index Scan using pk_organization_case on organization_case |
| cases.pair_class_resource_not_recorded | 2.98 | Seq Scan on organization_case |
| cases.pair_class_order_not_recorded | 2.681 | Seq Scan on organization_case |
| cases.unattributed_step_True | 4.157 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_True | 2.212 | Seq Scan on organization_case |
| cases.unattributed_step_False | 0.033 | Index Scan using pk_organization_case on organization_case |
| cases.other_events_False | 0.031 | Index Scan using pk_organization_case on organization_case |
| handovers.of_case | 0.018 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_most | 0.011 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_most | 2.785 | Seq Scan on organization_handover |
| handovers.from_least | 0.009 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_least | 2.351 | Seq Scan on organization_handover |
| handovers.of_pair | 0.007 | Index Scan using ix_organization_handover_pair on organization_handover |
| sla_cases | 0.023 | Index Scan using pk_sla_case on sla_case |
| sla_cases.by_id | 0.008 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_met | 0.011 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_breached | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_open | 0.008 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_undetermined | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_not_applicable | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_no_start | 0.021 | Index Scan using pk_sla_case on sla_case |
| sla_cases.detail_end_recorded | 2.409 | Seq Scan on sla_case |
| sla_cases.detail_end_not_recorded | 2.105 | Seq Scan on sla_case |
| sla_cases.detail_order | 2.107 | Seq Scan on sla_case |
| sla_cases.detail_attribute | 2.434 | Seq Scan on sla_case |
| sla_cases.detail_other_value | 2.222 | Seq Scan on sla_case |
| sla_cases.detail_attribute_not_recorded | 2.14 | Seq Scan on sla_case |
| sla_cases.applies_yes | 0.022 | Bitmap Heap Scan on sla_case; Bitmap Index Scan on ix_sla_case_verdict; Bitmap Index Scan on ix_sla_case_verdict |
| sla_cases.applies_no | 0.008 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.applies_not_recorded | 0.007 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.attribute_changed_True | 2.291 | Seq Scan on sla_case |
| sla_cases.attribute_changed_False | 0.021 | Index Scan using pk_sla_case on sla_case |

| One over | Code | Text | Attempt | To refusal ms | Peak MiB | Rows left |
| --- | --- | --- | --- | --- | --- | --- |
| resource | too_many_resources | the log has more resources than the limit of 5000 | 1 | 490.3 | 526.4 | 0 |
| resource | too_many_resources | the log has more resources than the limit of 5000 | 1 | 420.8 | 520.6 | 0 |
| resource | too_many_resources | the log has more resources than the limit of 5000 | 1 | 406.9 | 529.9 | 0 |
| pair | too_many_resource_pairs | the log has more pairs of resources, or more of them summed over its cases, than the limit of 100000 | 1 | 723.1 | 792.5 | 0 |
| pair | too_many_resource_pairs | the log has more pairs of resources, or more of them summed over its cases, than the limit of 100000 | 1 | 592.2 | 791.2 | 0 |
| pair | too_many_resource_pairs | the log has more pairs of resources, or more of them summed over its cases, than the limit of 100000 | 1 | 611.0 | 794.7 | 0 |
| summed | too_many_resource_pairs | the log has more pairs of resources, or more of them summed over its cases, than the limit of 10000000 | 1 | 195.7 | 401.1 | 0 |
| summed | too_many_resource_pairs | the log has more pairs of resources, or more of them summed over its cases, than the limit of 10000000 | 1 | 164.4 | 392.1 | 0 |
| summed | too_many_resource_pairs | the log has more pairs of resources, or more of them summed over its cases, than the limit of 10000000 | 1 | 151.6 | 396.9 | 0 |

## long-names

Log: {"events": 10000, "bytes": 82300262, "sha256": "fdb172103e564e456f08a3df5b191c93f71473adcffdb806eaa0a2f784bc0e5f"}

| Computation | Runs, ms | Median ms | Peak MiB | Stored MB | Checksums |
| --- | --- | --- | --- | --- | --- |
| analysis | 773, 870, 784 | 784.0 | 627.2 | 5.58 | 1 |
| evaluation | 163, 134, 118 | 134.0 | 398.6 | 0.28 | 1 |

| Table | Rows | Heap bytes | Index bytes | Total bytes |
| --- | --- | --- | --- | --- |
| organization_result | 1 | 8192 | 49152 | 65536 |
| organization_resource | 500 | 131072 | 40960 | 204800 |
| organization_pair | 10158 | 1245184 | 1417216 | 2686976 |
| organization_case | 228 | 131072 | 49152 | 212992 |
| organization_handover | 4778 | 1048576 | 1327104 | 2408448 |
| sla_result | 1 | 8192 | 65536 | 81920 |
| sla_case | 228 | 65536 | 98304 | 196608 |

| Page | Recorded ms | Pseudonymised ms | Difference ms | Items | Bytes | Largest row | Status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| events.first | 4.2 | 3.1 | -1.1 | 100 | 844267 | 8387 | 200 |
| events.by_case.first | 1.9 | 1.9 | 0.0 | 44 | 369050 | 8387 | 200 |
| analyses.first | 1.7 |  |  | 1 | 357 | 326 | 200 |
| evaluations.first | 1.3 |  |  | 1 | 459 | 428 | 200 |
| rules.first | 0.9 |  |  | 1 | 287 | 256 | 200 |
| resources.first | 2.6 | 3.2 | 0.6 | 100 | 425294 | 4253 | 200 |
| resources.middle | 2.8 | 2.7 | -0.1 | 100 | 425399 | 4253 | 200 |
| resources.largest | 7.1 | 10.4 | 3.3 | 246 | 1046239 | 4253 | 200 |
| resources.by_number.first | 1.2 | 1.2 | 0.0 | 1 | 4282 | 4251 | 200 |
| resources.by_number.largest | 1.2 | 1.2 | 0.0 | 1 | 4282 | 4251 | 200 |
| pairs.first | 4.4 | 4.1 | -0.3 | 100 | 830027 | 8299 | 200 |
| pairs.middle | 4.0 | 3.7 | -0.3 | 100 | 829892 | 8297 | 200 |
| pairs.resource_most.first | 2.9 | 2.6 | -0.3 | 41 | 340142 | 8296 | 200 |
| pairs.resource_most.middle | 2.2 | 2.1 | -0.1 | 21 | 174235 | 8295 | 200 |
| pairs.with_handovers.first | 4.5 | 4.0 | -0.5 | 100 | 830027 | 8299 | 200 |
| pairs.with_handovers.middle | 4.9 | 4.3 | -0.6 | 100 | 829878 | 8298 | 200 |
| pairs.without_handovers.first | 3.5 | 3.6 | 0.1 | 100 | 829843 | 8298 | 200 |
| pairs.without_handovers.middle | 4.0 | 3.7 | -0.3 | 100 | 829892 | 8297 | 200 |
| cases.first | 15.4 | 21.8 | 6.4 | 8 | 1029824 | 128054 | 200 |
| cases.middle | 15.0 | 21.1 | 6.1 | 8 | 1029854 | 128054 | 200 |
| cases.largest | 28.1 | 42.4 | 14.3 | 8 | 1029824 | 128054 | 200 |
| cases.by_id.first | 2.0 | 2.1 | 0.1 | 1 | 128037 | 128006 | 200 |
| cases.by_id.largest | 1.8 | 1.9 | 0.1 | 1 | 128037 | 128006 | 200 |
| cases.returns_returns.first | 14.8 | 25.9 | 11.1 | 8 | 1029824 | 128054 | 200 |
| cases.returns_returns.middle | 15.1 | 22.3 | 7.2 | 8 | 1029854 | 128054 | 200 |
| cases.returns_returns.largest | 25.3 | 44.8 | 19.5 | 8 | 1029824 | 128054 | 200 |
| cases.returns_order_not_recorded.first | 1.5 | 1.5 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_order_not_recorded.largest | 1.4 | 1.4 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_none.first | 1.4 | 1.4 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_none.largest | 1.4 | 1.4 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_no_resource.first | 1.4 | 1.4 | 0.0 | 0 | 31 | 0 | 200 |
| cases.returns_no_resource.largest | 1.3 | 1.4 | 0.1 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.first | 1.3 | 1.4 | 0.1 | 0 | 31 | 0 | 200 |
| cases.returns_without_steps.largest | 1.3 | 1.3 | 0.0 | 0 | 31 | 0 | 200 |
| cases.resource_most.first | 3.3 | 3.6 | 0.3 | 8 | 1029698 | 128046 | 200 |
| cases.resource_most.middle | 2.8 | 3.0 | 0.2 | 6 | 689856 | 128038 | 200 |
| cases.resource_most.largest | 3.3 | 3.6 | 0.3 | 8 | 1029698 | 128046 | 200 |
| cases.resource_least.first | 3.1 | 3.4 | 0.3 | 8 | 1029822 | 128054 | 200 |
| cases.resource_least.middle | 2.7 | 2.7 | 0.0 | 5 | 561880 | 128054 | 200 |
| cases.resource_least.largest | 3.3 | 3.4 | 0.1 | 8 | 1029822 | 128054 | 200 |
| cases.resource_with.first | 3.5 | 3.5 | 0.0 | 8 | 1029698 | 128046 | 200 |
| cases.resource_with.middle | 2.8 | 3.0 | 0.2 | 6 | 689856 | 128038 | 200 |
| cases.resource_with.largest | 3.3 | 3.6 | 0.3 | 8 | 1029698 | 128046 | 200 |
| cases.returned_to.first | 2.7 | 2.8 | 0.1 | 6 | 768100 | 128018 | 200 |
| cases.returned_to.middle | 2.4 | 2.6 | 0.2 | 3 | 384064 | 128014 | 200 |
| cases.returned_to.largest | 2.7 | 2.9 | 0.2 | 6 | 768100 | 128018 | 200 |
| cases.may_return_to.first | 2.7 | 2.9 | 0.2 | 6 | 768203 | 128046 | 200 |
| cases.may_return_to.middle | 2.4 | 2.5 | 0.1 | 3 | 384109 | 128038 | 200 |
| cases.may_return_to.largest | 2.7 | 2.8 | 0.1 | 6 | 768203 | 128046 | 200 |
| cases.pair_class_handover.first | 15.9 | 22.4 | 6.5 | 8 | 1029824 | 128054 | 200 |
| cases.pair_class_handover.middle | 15.3 | 21.0 | 5.7 | 8 | 1029854 | 128054 | 200 |
| cases.pair_class_handover.largest | 25.7 | 43.2 | 17.5 | 8 | 1029824 | 128054 | 200 |
| cases.pair_class_same_resource.first | 1.5 | 1.6 | 0.1 | 0 | 31 | 0 | 200 |
| cases.pair_class_same_resource.largest | 1.3 | 1.4 | 0.1 | 0 | 31 | 0 | 200 |
| cases.pair_class_resource_not_recorded.first | 1.4 | 1.4 | 0.0 | 0 | 31 | 0 | 200 |
| cases.pair_class_resource_not_recorded.largest | 1.4 | 1.3 | -0.1 | 0 | 31 | 0 | 200 |
| cases.pair_class_order_not_recorded.first | 14.8 | 22.3 | 7.5 | 8 | 1029824 | 128054 | 200 |
| cases.pair_class_order_not_recorded.middle | 15.4 | 20.7 | 5.3 | 8 | 1029822 | 128054 | 200 |
| cases.pair_class_order_not_recorded.largest | 27.3 | 42.7 | 15.4 | 8 | 1029824 | 128054 | 200 |
| cases.unattributed_step_True.first | 1.6 | 1.5 | -0.1 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_True.largest | 1.4 | 1.4 | 0.0 | 0 | 31 | 0 | 200 |
| cases.other_events_True.first | 1.5 | 1.4 | -0.1 | 0 | 31 | 0 | 200 |
| cases.other_events_True.largest | 1.6 | 1.4 | -0.2 | 0 | 31 | 0 | 200 |
| cases.unattributed_step_False.first | 14.8 | 21.9 | 7.1 | 8 | 1029824 | 128054 | 200 |
| cases.unattributed_step_False.middle | 14.7 | 21.1 | 6.4 | 8 | 1029854 | 128054 | 200 |
| cases.unattributed_step_False.largest | 25.6 | 41.9 | 16.3 | 8 | 1029824 | 128054 | 200 |
| cases.other_events_False.first | 14.9 | 21.9 | 7.0 | 8 | 1029824 | 128054 | 200 |
| cases.other_events_False.middle | 14.9 | 21.8 | 6.9 | 8 | 1029854 | 128054 | 200 |
| cases.other_events_False.largest | 25.8 | 42.2 | 16.4 | 8 | 1029824 | 128054 | 200 |
| handovers.of_case.first | 2.1 | 2.2 | 0.1 | 21 | 260537 | 12407 | 200 |
| handovers.of_case.middle | 2.0 | 2.0 | 0.0 | 11 | 136500 | 12407 | 200 |
| handovers.of_case.largest | 2.1 | 2.0 | -0.1 | 21 | 260537 | 12407 | 200 |
| handovers.from_most.first | 1.9 | 1.8 | -0.1 | 10 | 124117 | 12411 | 200 |
| handovers.from_most.middle | 1.8 | 1.8 | 0.0 | 5 | 62080 | 12411 | 200 |
| handovers.from_most.largest | 1.6 | 1.7 | 0.1 | 10 | 124117 | 12411 | 200 |
| handovers.to_most.first | 1.8 | 1.9 | 0.1 | 10 | 124141 | 12411 | 200 |
| handovers.to_most.middle | 1.9 | 1.9 | 0.0 | 5 | 62087 | 12411 | 200 |
| handovers.to_most.largest | 1.8 | 1.8 | 0.0 | 10 | 124141 | 12411 | 200 |
| handovers.from_least.first | 1.6 | 1.6 | 0.0 | 9 | 111752 | 12413 | 200 |
| handovers.from_least.middle | 1.8 | 1.7 | -0.1 | 5 | 62097 | 12413 | 200 |
| handovers.from_least.largest | 1.6 | 1.7 | 0.1 | 9 | 111752 | 12413 | 200 |
| handovers.to_least.first | 1.9 | 1.8 | -0.1 | 9 | 111751 | 12413 | 200 |
| handovers.to_least.middle | 1.9 | 1.9 | 0.0 | 5 | 62097 | 12413 | 200 |
| handovers.to_least.largest | 2.0 | 1.8 | -0.2 | 9 | 111751 | 12413 | 200 |
| handovers.of_pair.first | 1.7 | 1.7 | 0.0 | 10 | 124115 | 12409 | 200 |
| handovers.of_pair.middle | 1.9 | 1.8 | -0.1 | 5 | 62078 | 12409 | 200 |
| handovers.of_pair.largest | 1.7 | 1.7 | 0.0 | 10 | 124115 | 12409 | 200 |
| sla_cases.first | 4.2 |  |  | 100 | 439990 | 4344 | 200 |
| sla_cases.middle | 3.2 |  |  | 100 | 440042 | 4344 | 200 |
| sla_cases.largest | 6.1 |  |  | 228 | 990617 | 4344 | 200 |
| sla_cases.by_id.first | 1.6 |  |  | 1 | 4370 | 4339 | 200 |
| sla_cases.by_id.largest | 1.3 |  |  | 1 | 4370 | 4339 | 200 |
| sla_cases.verdict_met.first | 4.3 |  |  | 100 | 439990 | 4344 | 200 |
| sla_cases.verdict_met.middle | 3.3 |  |  | 100 | 440042 | 4344 | 200 |
| sla_cases.verdict_met.largest | 6.4 |  |  | 227 | 986293 | 4344 | 200 |
| sla_cases.verdict_breached.first | 1.6 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_breached.largest | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_open.first | 1.3 |  |  | 1 | 4354 | 4323 | 200 |
| sla_cases.verdict_open.largest | 1.3 |  |  | 1 | 4354 | 4323 | 200 |
| sla_cases.verdict_undetermined.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_undetermined.largest | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_not_applicable.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_not_applicable.largest | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_no_start.first | 1.4 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.verdict_no_start.largest | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_recorded.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_recorded.largest | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_not_recorded.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_end_not_recorded.largest | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_order.largest | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute.first | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute.largest | 1.4 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_other_value.largest | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute_not_recorded.first | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.detail_attribute_not_recorded.largest | 1.2 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_yes.first | 3.9 |  |  | 100 | 439990 | 4344 | 200 |
| sla_cases.applies_yes.middle | 3.4 |  |  | 100 | 440042 | 4344 | 200 |
| sla_cases.applies_yes.largest | 4.6 |  |  | 228 | 990617 | 4344 | 200 |
| sla_cases.applies_no.first | 1.4 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_no.largest | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_not_recorded.first | 1.5 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.applies_not_recorded.largest | 1.3 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.first | 1.6 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_True.largest | 1.4 |  |  | 0 | 31 | 0 | 200 |
| sla_cases.attribute_changed_False.first | 4.0 |  |  | 100 | 439990 | 4344 | 200 |
| sla_cases.attribute_changed_False.middle | 3.0 |  |  | 100 | 440042 | 4344 | 200 |
| sla_cases.attribute_changed_False.largest | 5.4 |  |  | 228 | 990617 | 4344 | 200 |

Plans of the first pages (the full text is in the raw file):

| List | Execution ms | Scans |
| --- | --- | --- |
| cases | 0.965 | Seq Scan on organization_case |
| cases.by_id | 0.016 | Index Scan using pk_organization_case on organization_case |
| cases.returns_returns | 0.972 | Seq Scan on organization_case |
| cases.returns_order_not_recorded | 0.022 | Seq Scan on organization_case |
| cases.returns_none | 0.017 | Seq Scan on organization_case |
| cases.returns_no_resource | 0.016 | Seq Scan on organization_case |
| cases.returns_without_steps | 0.015 | Seq Scan on organization_case |
| cases.resource_most | 0.052 | Seq Scan on organization_case |
| cases.resource_least | 0.04 | Seq Scan on organization_case |
| cases.resource_with | 0.041 | Seq Scan on organization_case |
| cases.returned_to | 0.033 | Seq Scan on organization_case |
| cases.may_return_to | 0.034 | Seq Scan on organization_case |
| cases.pair_class_handover | 0.984 | Seq Scan on organization_case |
| cases.pair_class_same_resource | 0.021 | Seq Scan on organization_case |
| cases.pair_class_resource_not_recorded | 0.018 | Seq Scan on organization_case |
| cases.pair_class_order_not_recorded | 0.919 | Seq Scan on organization_case |
| cases.unattributed_step_True | 0.015 | Seq Scan on organization_case |
| cases.other_events_True | 0.016 | Seq Scan on organization_case |
| cases.unattributed_step_False | 1.009 | Seq Scan on organization_case |
| cases.other_events_False | 0.932 | Seq Scan on organization_case |
| handovers.of_case | 0.048 | Index Scan using pk_organization_handover on organization_handover |
| handovers.from_most | 0.017 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_most | 0.179 | Seq Scan on organization_handover |
| handovers.from_least | 0.026 | Index Scan using ix_organization_handover_pair on organization_handover |
| handovers.to_least | 0.133 | Seq Scan on organization_handover |
| handovers.of_pair | 0.009 | Index Scan using ix_organization_handover_pair on organization_handover |
| sla_cases | 0.832 | Seq Scan on sla_case |
| sla_cases.by_id | 0.014 | Index Scan using pk_sla_case on sla_case |
| sla_cases.verdict_met | 0.824 | Seq Scan on sla_case |
| sla_cases.verdict_breached | 0.008 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_open | 0.007 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_undetermined | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_not_applicable | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.verdict_no_start | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.detail_end_recorded | 0.012 | Seq Scan on sla_case |
| sla_cases.detail_end_not_recorded | 0.011 | Seq Scan on sla_case |
| sla_cases.detail_order | 0.011 | Seq Scan on sla_case |
| sla_cases.detail_attribute | 0.011 | Seq Scan on sla_case |
| sla_cases.detail_other_value | 0.014 | Seq Scan on sla_case |
| sla_cases.detail_attribute_not_recorded | 0.013 | Seq Scan on sla_case |
| sla_cases.applies_yes | 0.848 | Seq Scan on sla_case |
| sla_cases.applies_no | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.applies_not_recorded | 0.006 | Index Scan using ix_sla_case_verdict on sla_case |
| sla_cases.attribute_changed_True | 0.014 | Seq Scan on sla_case |
| sla_cases.attribute_changed_False | 0.835 | Seq Scan on sla_case |

## import

The other request with no import running: median 0.8 ms, highest 95.2 ms.

| Document | Bytes | Status | Rule or code | ms | Other request, highest ms |
| --- | --- | --- | --- | --- | --- |
| bytes at 16384 | 16384 | 201 |  | 4.9 | 2.7 |
| 4 conditions | 281 | 201 |  | 3.8 | 1.7 |
| 50 values | 421 | 201 |  | 3.1 | 1.8 |
| name of 200 | 333 | 201 |  | 3.0 | 1.7 |
| attribute of 255 | 428 | 201 |  | 3.4 | 1.4 |
| activity of 4096 | 4237 | 201 |  | 3.1 | 1.7 |
| value of 4096 | 4269 | 201 |  | 3.3 | 1.7 |
| within 315360000 | 149 | 201 |  | 3.7 | 1.5 |
| within 1 | 141 | 201 |  | 3.0 | 1.8 |
| 4 conditions of 50 values | 9059 | 201 |  | 3.7 | 2.0 |
| 5 conditions | 316 | 422 | too_many_conditions | 1.2 | 2.2 |
| 51 values | 426 | 422 | too_many_values | 1.2 | 1.4 |
| name of 201 | 334 | 422 | invalid_name | 1.1 | 1.2 |
| attribute of 256 | 429 | 422 | invalid_name | 0.8 | 1.4 |
| activity of 4097 | 4238 | 422 | invalid_name | 1.2 | 1.3 |
| value of 4097 | 4270 | 422 | invalid_name | 1.0 | 1.2 |
| within 315360001 | 149 | 422 | invalid_limit | 1.1 | 1.3 |
| within 0 | 141 | 422 | invalid_limit | 1.1 | 1.2 |
| brackets at the byte limit | 16384 | 422 | not_json | 9.5 | 47.6 |
| bytes: one over | 16385 | 413 | body-too-large | 0.3 | 1.2 |
