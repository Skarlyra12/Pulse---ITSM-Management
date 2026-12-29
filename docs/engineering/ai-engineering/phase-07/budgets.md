# Phase 07: limits, targets and the benchmark

- Status: **Approved at the design gate** (owner, 2026-12-29, [record](g1-decision.md)), part of the
  [design package](design-package.md). Every value is an initial value.
- Decisions behind the values: [ADR-0049](../../../adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md)
  and [ADR-0050](../../../adr/0050-organisation-and-sla-results-are-two-stored-computations.md), both proposed.
- Evidence: the [measurements](evidence/p07-measurements.txt) and the [timed pass](evidence/p07-replicated.txt) of
  the [script](evidence/p07_measurements.py), and the [benchmark of Phase 06](../../../benchmarks/phase-06-conformance.md),
  which measured the same read of the same logs and tables of the same shape.

**No existing target, limit or budget is changed, weakened or read differently by this document.** The targets
that it takes over are named as "existing" and keep their value: 1.0 GiB for the peak memory of an attempt, 100 ms
for the first page of a list, and 100 ms for another request during an import.

**How to read the "origin" column.**

| Origin | Meaning |
| --- | --- |
| Measured | Measured for this package on the committed logs |
| Derived | Computed from a named measurement, with the step shown |
| Existing | A value that the platform already has |
| Chosen | A value without a measurement behind it. The benchmark confirms it or reports that it must change |

No engine exists. The script is plain Python on the development machine, one run, with no other load recorded. Its
times say what order of magnitude the computation has, not what the engine will take. **Nothing here is a result of
the engine.**

## 1. What was measured

On the committed logs, at their recorded precision:

| Measure | ITSM | Order-to-cash | Onboarding |
| --- | --- | --- | --- |
| Events; steps; cases | 571; 571; 100 | 736; 636; 100 | 812; 812; 100 |
| Resources; steps without a resource | 5; 175 | 6; 130 | 5; 0 |
| Neighbouring pairs: handovers, same resource, resource not recorded, order not recorded | 110, 171, 190, 0 | 306, 0, 230, 0 | 511, 201, 0, 0 |
| The same with the clock to the hour | 66, 144, 128, 133 | 143, 0, 99, 294 | 454, 190, 0, 68 |
| The same with dates only | 2, 11, 3, 455 | 0, 0, 33, 503 | 68, 53, 0, 591 |
| Ordered pairs with a handover; pairs with a common case | 11; 10 | 5; 15 | 12; 10 |
| Cases that return to a resource; that may; that do not | 1; 0; 99 | 0; 0; 100 | 75; 0; 25 |
| Most resources in one case | 4 | 6 | 5 |
| Cases in which an attribute changes | 0 | 0 | 0 |
| An example rule: cases it applies to; met; breached | "P1 resolved within 4 hours": 6; 3; 3 | "Every order paid within 30 days": 100; 88; 12 | "Engineering hires start within 7 days": 25; 25; 0 |

The rule that needs no order was compared with every admissible order, one by one, for each case with two resource
values at one instant, at the three clocks and in all seven logs: 882 comparisons, no disagreement, and none left out
for having too many orders.

Rows that the proposed tables would hold, for each log repeated under new case names until it has a million events:

| Rows | ITSM, 1,000,392 events | Order-to-cash, 1,000,224 | Onboarding, 1,000,384 |
| --- | --- | --- | --- |
| Cases (one row per case in each result) | 175,200 | 135,900 | 123,200 |
| Handovers | 192,720 | 415,854 | 629,552 |
| Resources; pairs | 5; 10 | 6; 15 | 5; 10 |
| Plain Python: places, pairs and returns; one rule | 1.48 s; 0.27 s | 1.57 s; 0.26 s | 2.06 s; 0.26 s |

A repeated log has the cases and rows of a log of its size and the same few resources. It says nothing about a log
with many resources.

Bytes per row, from the tables of the Phase 06 benchmark (heap and each index, divided by the rows):

| Part | Measured there |
| --- | --- |
| Heap of a case row | 77 to 86 bytes |
| Primary key on result and case | 50 bytes |
| An index on result, one short column and case | 59 to 97 bytes |
| Heap of a deviation row | 77 to 83 bytes |
| Primary key on result, case and place | 49 to 51 bytes |
| An index on result, two short columns, case and place | 69 to 120 bytes |
| Writing deviation rows | 6.4 to 8.3 µs a row |

## 2. Limits

| Setting | Initial | Ceiling | Origin | Beyond it |
| --- | --- | --- | --- | --- |
| `PULSE_ORGANIZATION_MAX_EVENTS` | 1,000,000 | | Existing: the value of analytics, variants and conformance. Both kinds of job read what a variant grouping reads, and one more column | Refused at the request (`dataset-too-large`) and in the worker (`too_many_events`) |
| `PULSE_ORGANIZATION_MAX_RESOURCES` | 5,000 | 50,000 | Chosen, by analogy: `PULSE_DISCOVERY_MAX_ACTIVITIES`, the nodes of a stored graph. The committed logs have 5 or 6 | The analysis fails with `too_many_resources`; nothing is stored |
| `PULSE_ORGANIZATION_MAX_PAIRS` | 100,000 | 1,000,000 | Chosen, by analogy: `PULSE_DISCOVERY_MAX_TRANSITIONS`. 5,000 resources can form 12,497,500 pairs | The analysis fails with `too_many_resource_pairs`; nothing is stored |
| Pairs of resources summed over the cases | 100 times the pairs limit: 10,000,000 | The same factor | Derived, with no setting of its own: the committed logs give 1.2 to 10.3 such pairs a case, so a log of a million events gives at most 1,399,770 (order-to-cash). The factor is chosen. It is checked from the number of resources of each case, before any pair is formed | The same failure |
| `PULSE_ORGANIZATION_LEASE_SECONDS`, `PULSE_ORGANIZATION_MAX_ATTEMPTS` | 600; 3 | attempts 10 | Existing: the values of the other jobs | A lost lease stores nothing; the job ends as `attempts_exhausted` |
| `PULSE_SLA_RULE_MAX_BYTES` | 16,384 | 262,144 | Chosen. The largest document that the other limits allow is 4 conditions of 50 values of 4,096 characters, which is far more; a rule of that size is refused for its bytes | Refused unread, `body-too-large` |
| Conditions of a rule; values of a condition | 4; 50 | | Chosen. Four is also the most attributes that one read of the events takes | Refused, `too_many_conditions`, `too_many_values` |
| The limit of a rule | 1 to 315,360,000 seconds | | Chosen: ten years | Refused, `invalid_limit` |
| Names in a rule | 200 characters for the rule, 255 for an attribute, `PULSE_MAX_FIELD_LENGTH` (4,096) for an activity and a value | | Existing: the limits of a model's name, of a mapped field and of an imported event | Refused, `invalid_name` |
| Bytes of one page of a list | 1,048,576 | | Existing as a number: the API's limit for a request body | The page ends before the row that would pass it |

None of these is part of a result's identity: each one refuses and never changes an outcome.

## 3. Targets for the benchmark

Three runs each, on the machine of the earlier reports, in the container, one attempt at a time in a process of its
own; median for time, the highest for memory and storage. Peak memory is read as the Phase 06 benchmark read it.

| Log | Analysis, end to end | Evaluation of one rule, end to end | Peak memory of an attempt | Stored analysis | Stored evaluation | First page of each list |
| --- | --- | --- | --- | --- | --- | --- |
| ITSM, 1,000,000 events | ≤ 7 s | ≤ 6 s | ≤ 1.0 GiB | ≤ 90 MB | ≤ 50 MB | ≤ 100 ms |
| Order-to-cash, 1,000,000 events | ≤ 9 s | ≤ 6 s | ≤ 1.0 GiB | ≤ 140 MB | ≤ 40 MB | ≤ 100 ms |
| Onboarding, 1,000,000 events | ≤ 11 s | ≤ 6 s | ≤ 1.0 GiB | ≤ 190 MB | ≤ 40 MB | ≤ 100 ms |
| ITSM with dates only, 1,000,000 events | ≤ 7 s | ≤ 6 s | ≤ 1.0 GiB | reported | reported | ≤ 100 ms |
| 5,000 resources and 100,000 pairs exactly, in a log of at most 1,000,000 events | ≤ 11 s | | ≤ 1.0 GiB | reported | | ≤ 100 ms |
| The same with one resource more, with one pair more, and with the pairs summed over the cases one above their bound | Refused at the first attempt, nothing stored; the time to the refusal is reported | | ≤ 1.0 GiB | none | | |
| Names of resources and cases of 4,096 characters, with cases of more than 10 resources, 10,000 events | reported | | ≤ 1.0 GiB | reported | | ≤ 100 ms, and no answer above 1,048,576 bytes; the largest row is reported |

Also in the full run:

| Measure | Target | Origin |
| --- | --- | --- |
| Import of a rule at each limit of section 2, accepted and refused | ≤ 100 ms | Chosen. A rule is read in one pass over at most 16,384 bytes |
| Another request to the API during such an import, the highest latency | ≤ 100 ms | Existing: the target that the import of a model missed (EX-2), unchanged and judged the same way |
| The first page of the events list and of every list with a resource, with `PULSE_RESOURCE_NAMES=pseudonymised` | ≤ 100 ms; the difference to `recorded` is reported | Existing page target. A label is one HMAC-SHA-256 of a short text, and four of the five existing operations read the dataset's ID once more (all but the events of a dataset) |
| One checksum for each log in its three runs | 1 | ADR-0012 |
| Every narrowing of the two case lists, and the handovers that the most and the least frequent resource gives and receives: first and middle page, with its query plan | ≤ 100 ms for each first page; the middle pages are reported | Existing page target. Most of these read in key order with a filter and no index of their own (TB-31), so this is where a miss is most likely |

**Origins of the table.**

- *Analysis time:* derived. Rows to write (cases plus handovers) times 8.3 µs, the upper end measured for deviation
  rows, plus 2.5 s for everything else, which is more than the 1.3 to 1.7 s that a conformance check of the same
  logs spent outside writing; then a quarter on top, rounded up. ITSM: 367,920 rows, 3.1 s, 5.6 s, 6.9 s.
  Order-to-cash: 551,754 rows, 4.6 s, 7.1 s, 8.9 s. Onboarding: 752,752 rows, 6.2 s, 8.7 s, 10.9 s. The dates-only
  log has fewer handover rows than ITSM and takes its target. The log with many resources: chosen.
- *Evaluation time:* derived the same way for one row per case (at most 175,200 rows: 1.5 s, 4.0 s, 4.9 s), and
  equal to the target that Phase 06 had for a check of the same log. The read of attributes from JSON was not
  measured.
- *Memory:* existing, the target of every attempt since Phase 05. **It is the target most at risk.** A read of the
  same columns peaked at 631 to 801 MiB in Phases 05 and 06. The only read with the resource column that was ever
  measured also carried the event ID and the analytics engine: 944 to 1,003 MiB in Phase 04.
- *Stored analysis:* derived. A case row is estimated at 220 bytes: a measured heap of 81, about 89 for six more
  numbers and three arrays, and 50 for its one index. A handover row at 195 to 254: heap 77 to 83, key 49 to 51,
  index 69 to 120. ITSM: 38.5 MB and 37.6 to 49.0 MB. Order-to-cash: 29.9 MB and 81.1 to 105.6 MB. Onboarding:
  27.1 MB and 122.8 to 159.9 MB. The target is the upper sum, rounded up to 10 MB.
- *Stored evaluation:* derived. A case row at 224 to 262 bytes: heap about 115, key 50, the index on the verdict 59
  to 97. That is 39.2 to 45.9 MB for ITSM, and at most 35.6 MB and 32.3 MB for the other two.
- *First page:* existing.

**Bounds, by arithmetic.** An analysis stores at most one row per case and one per neighbouring pair, so at most as
many rows as the log has steps: at the event limit about 255 MB. An evaluation stores one row per case.

## 4. When a value is missed

The rules of Phase 06 ([plan](../phase-06/plan.md), section 9), unchanged, with the existing targets named so that
none of them is left without a rule.

| Result | Action |
| --- | --- |
| Every target met | Recorded. Work continues |
| A derived time over its target by at most 10%, or a miss of a target whose origin is "chosen", other than memory | Recorded with the measurement and a proposed value, and reported at G2. Work continues |
| A first page of a list or of a narrowing over the existing 100 ms by at most 10% | Recorded as missed, with its query plan, and reported at G2. Work continues. The target stays |
| **Material:** a derived time more than 10% over; a first page of a list or of a narrowing more than 10% over the existing 100 ms, in either mode of `PULSE_RESOURCE_NAMES`; peak memory above 1.0 GiB for any log; another request during an import above 100 ms; an answer above 1,048,576 bytes; a checksum that differs between runs; a refusal that stores a row; or a fix that would change a limit, a record or a table | **Stop.** The owner decides. For a narrowing without an index the choices are an index, which is a second migration, a narrowing that is not offered, or an exception with the target unchanged; the report gives the plan and the bytes that an index would cost |

A benchmark is never made to pass by changing its log, its runs or its target. A missed target is written as
missed. Nothing relies on a limit before the full run has measured it.

## 5. The benchmark: a trial in the first sitting, the full run in the second

The owner asked at the design gate that the script is trialled before the final window, and that every action of
the owner falls into the two sittings ([record](g1-decision.md); [plan](plan.md), section 6).

- **Who.** T6 writes the script beside the existing ones in `scripts/`, with an integration test that runs its
  smallest section against the test database, and **hands both over first,** before the rest of its stage B. The
  owner runs the prepared commands in a terminal of their own. No make target, stack script or permission is added.
- **The trial, in the owner's first sitting.** After `make up` has built the image and applied the migration:
  `make app-stop`, the short trial on one small log, `make app-refresh`. It shows that every section of the script
  runs in the container against a database. It measures no target.
- **Between the sittings.** A trial that failed goes back to T6 and is corrected before T6's last run. The script
  changes for nothing else after its handoff.
- **The full run, in the owner's second sitting.** After gate C, on the commit that the gate passed, with the four
  application services stopped and started again afterwards. It begins with the short trial only if the script
  changed since the first sitting. The targets of section 3 are judged on this run alone.
- **The key.** For the timings with `PULSE_RESOURCE_NAMES=pseudonymised` the script builds a key when it runs and
  keeps it in memory. Its output holds no line that the secret scan reads as a secret: no key, no `cache_key`.
- **Raw output** is committed with the report, as in Phase 06, after the secret scan has read it. The throwaway
  databases are dropped and listed.

## 6. Not measured

- Any time, memory or storage of the engine, and the read of the events with their resource or their attributes.
- A log with more than six resources, and every limit and ceiling of section 2.
- The bytes of a row of the new tables: section 3 estimates them from tables of another module.
- Two attempts at once, a job beside another kind of job, concurrent reads, several imports at once.
- A log of more than a million events.
