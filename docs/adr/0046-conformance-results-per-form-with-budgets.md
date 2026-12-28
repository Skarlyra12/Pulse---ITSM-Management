# ADR-0046: A conformance result is stored per form, and its budgets are part of its identity

- Status: Accepted (owner, G2 of Phase 06, 2026-12-28), with the amendment of 2026-12-25 on the limit of deviation
  rows and the two departures recorded under "Made exact during implementation", which the owner accepted in the
  same decision
- Date: 2026-12-24
- Approved by the owner at G1 (2026-12-24) as the basis of Phase 06; every point that this text puts to the owner
  at G1 was decided as recommended ([record](../engineering/ai-engineering/phase-06/g1-decision.md)). Where the
  text below says that a point is put to the owner at G2, the owner accepted it on 2026-12-28.

## Context

ADR-0045 defines a verdict over every admissible order of a case's steps, and an alignment of least cost for a
deviating case. Both are functions of the case's form, and both take work that grows with the model and with the
steps that share an instant. ADR-0012 asks that a result is deterministic, traceable and reproducible; ADR-0030 and
ADR-0040 give the pattern for stored, versioned results. The owner decided at G0 that a computational limit gives
"undetermined" with its reason, never a verdict (D12), and that results are read, not computed, in the demo (D13).

Measured with the instrument of the G1 package
([G1 measurements](../engineering/ai-engineering/phase-06/evidence/g1-measurements.txt), sections 3 and 5):

- On the three committed logs, with every single change added and at three clocks, the check of one form needs at
  most 22 reachable pairs, and all checks of one log at most 9,240 pairs for 1,228 forms.
- A model of 14 activities in parallel against a case with all 14 at one instant needs 16,384 pairs. The same case
  measured as points times states would count 268,435,456.
- The search for the canonical alignment, which has to visit every node up to the least cost, took at most 350
  nodes on those logs, where points times states gives at most 2,058; a search that stops at the first end took 305.
  Against the 14 parallel activities, 13 steps at one instant took 122,880 nodes either way, in 1.32 s for the
  canonical alignment ([corrections](../engineering/ai-engineering/phase-06/evidence/g1-corrections.txt), section 2).

## Decision

### Ownership and execution

`pulse.modules.conformance` owns everything below. It reads events through `event_logs.service.read_trace_events`,
which gives the case, activity, lifecycle, timestamp and source position of every event; it needs no event ID in the
worker. It uses the dataset's identity and the lock against deletion, and nothing of Discovery, Analytics or
Variants. Its `engine/` package is pure computation. Import-linter contracts enforce all of it.

A check is a leased job, the fifth type on `pulse.leasing.LeasedPipeline` (ADR-0043): idempotent requests, one live
job per cache key, fencing, a `REPEATABLE READ` snapshot, one publishing transaction, a reconciler. Its log events,
failure texts and stage names are added to the parity tests with its first commit. **The lease is renewed while the
checks and the alignments run: between forms, and inside one check or one search at least once every 100,000 pairs
or nodes.** One form can outlast a lease: at the ceiling of the alignment budget and the instrument's slower rate
it would take about 1,070 s against a lease of 600 s. A test shows that a computation longer than its lease
completes, also inside one form, and that a lost lease stores nothing (TB-25 records what happens without it).

**A failed job stores a fixed text for its code.** The text never repeats an activity name, a case ID, a value of
the model or any other value of a log.

One attempt:

1. Read the dataset's identity, the model and the events in one snapshot. Build the model's states (ADR-0044).
2. Build each case's form (ADR-0039) and group equal forms. Number the activities and the forms (below).
3. Find the verdict of every form: at once for a form with one admissible order, within the check budget for the
   others.
4. Compute the canonical alignment of every deviating form, within the alignment budget.
5. Write one row per deviation of every deviating case, with the events it names.
6. Check the invariants, compute the checksum, and publish in one transaction that renews the lease, holds the
   dataset and the model row against deletion (`FOR KEY SHARE`), stores every row and completes the job.

### Numbers and order

- **Activity numbers:** the activity names of the log's steps and of the model, together, in UTF-8 byte order, from 1.
- **Form order:** write each instant as the list of its activity names in byte order, repetitions kept. Two
  instants compare as those lists, name by name in byte order, a list that is the beginning of the other first. Two
  forms compare instant by instant in the same way, a form that is the beginning of the other first.
- **Form numbers:** the place of each form of the result in form order, from 1.
- **Budget order:** forms by their number of cases, most first, then in form order.

None of these looks at the order in which the source wrote the events.

### Budgets

Two computations are bounded, each for one form and for the whole result. The four values are settings with
ceilings; the initial values and their origin are in the
[budgets](../engineering/ai-engineering/phase-06/budgets.md).

**The check of the orders.** A form with one admissible order is decided by one walk over its steps and has no
budget. For the other forms the unit is the **reachable pair** of ADR-0045, with *F* pairs allowed for one form and
*R* for the result. The forms are taken in budget order, with *r* = *R* at the start. For a form with *p* pairs:

| Case | Outcome |
| --- | --- |
| *p* ≤ *F* and *p* ≤ *r* | The form is decided, and *r* becomes *r* − *p* |
| *p* > *F* and *F* ≤ *r* | `undetermined`, reason `limit`, scope `form`. *r* becomes *r* − *F* |
| otherwise (*r* is smaller than *F* and than *p*) | `undetermined`, reason `limit`, scope `result`, for this form **and for every later form with more than one admissible order**. The check stops |

The number *p* is a property of the form and the model, so the outcome is the same whatever way an engine walks.
An engine needs at most the smaller of *F* and *r*, plus one, pairs to know which line applies.

**The alignments.** The unit is the **size** of a form: its points (ADR-0045) times the states of the model. It is
known before any work, and no search can take more nodes. With *G* allowed for one form and *H* for the result, the
deviating forms are taken in budget order, with *h* = *H* at the start. A form of size *s* is aligned when *s* ≤ *G*
and *s* ≤ *h*, and *h* becomes *h* − *s*. Otherwise its deviations are **not listed**, with the scope `form` when
*s* > *G* and `result` otherwise, and the next form is tried. The form stays deviating, with its mark: an alignment
explains a verdict and never decides one.

The result states, for each of the two computations and each scope, how many forms and cases a budget left out. A
budget states its scope instead of refusing the whole result, as ADR-0041's does and unlike ADR-0022 and ADR-0023:
every verdict that was reached is complete without the others.

### Identity and versions

- **Cache key:** the SHA-256 of the canonical JSON of: the dataset's fingerprint, the model's checksum, the
  algorithm `conformance`, `ALGORITHM_VERSION` (`1.0.0`), `RESULT_SCHEMA_VERSION` (1), and the normalised
  configuration: the step rule (`completed_activities`), the order rule (`all_admissible_orders`), the cost rule
  (`unit`), the rule among equal alignments (`synchronous_extra_missing_then_bytes`) and the four budgets.
- **Result ID:** the UUIDv5 of the key in a namespace of its own, as in ADR-0019, ADR-0030 and ADR-0040.
- **A limit that can change an outcome is part of the identity**: the four budgets. A limit that only refuses, the
  event limit, is not.
- **Checksum:** the SHA-256 of the canonical JSON of the result's content: the model's checksum, the configuration,
  the versions, every total, and a digest of each table by the method of ADR-0040, rows in primary-key order. An
  event is named in it **by its source position**, as ADR-0030 does, never by its ID: an event's ID contains its
  dataset's (ADR-0014), and ADR-0030 records that a checksum with event IDs gave three values for one log in three
  formats. Left out: the IDs of the result, its dataset and its model, the cache key, the fingerprint, the time of
  creation and the library versions.
- So one log imported as CSV, JSON and XES gives one checksum: the three files hold the same records in the same
  order.
- **A log written with another order of its same-instant events is another source file, and can give another
  checksum.** Everything that the forms decide is equal: every total, and the tables of activities, forms and cases,
  row for row. So are the case, place, kind and activity of every deviation row. Only the event positions in the
  deviation rows can differ, because a position belongs to the file (ADR-0045, "Events"). The checksum keeps them:
  it is the guard that a stored result still names the events it named, and a result whose deviations pointed at
  other events would otherwise pass as unchanged. The equality under another order is asserted on the tables.
- The versions of Pulse, Python and Polars are stored beside each result (ADR-0012, rule 3).
- A job created for one algorithm version and run by another fails with `algorithm_version_mismatch`. A result of an
  earlier version stays stored and readable, marked as not current. Recomputing a stored result must give the stored
  checksum; if it does not, the job fails and nothing is overwritten.

### Tables

Seven, in two additive migrations: the model (ADR-0044), then the results.

| Table | One row per | Primary key | Why it exists |
| --- | --- | --- | --- |
| `reference_model` | Imported model | `id` | ADR-0044 |
| `conformance_job` | Request | `id`; unique live `cache_key` | Leases, progress and errors, which change; results never do |
| `conformance_result` | Result | `id`; unique `cache_key` | Identity, configuration, the model's ID and checksum, totals per verdict, reason and mark **for cases and for forms**, the cases with events that are not steps, the activities that only the log or only the model has, the whole numbers of both fitness figures, what each budget left out, checksum, library versions. Every number of a result that a page shows is stored here or is the length of a list; nothing of a result is counted per request |
| `conformance_activity` | Activity | `(result_id, number)` | The names behind the numbers; whether the model names it and the log has it; its extra and missing deviations and their cases |
| `conformance_form` | Distinct form | `(result_id, number)` | The instants and their steps as whole numbers, cases, verdict, reason and scope, mark, the pairs of its check, and for a deviating form its cost and canonical alignment move by move, or the scope that left it unlisted |
| `conformance_case` | Case | `(result_id, case_id)` | The case's form, a copy of the form's verdict, reason and mark, so that the lists by verdict are index scans, and how many of its events are not steps. A case without a step has a row with no form |
| `conformance_deviation` | Extra or missing step of a deviating case | `(result_id, case_id, place)` | Kind, activity, the source position of the event of an extra step, and of the events before and after a missing one |

- Rows are immutable (a trigger refuses every `UPDATE`) and leave only by cascade with their dataset.
- A result refers to its model with a foreign key that refuses the model's deletion. Deleting a model is also refused
  while a live job names it; a job that finds no model fails with `model_not_found`.
- A case row names its case, whose events are its provenance, as in ADR-0040. A deviation row names events by source
  position, which with the dataset identifies an event (ADR-0014).
- The deviation table has one row per extra or missing step of each deviating case whose alignment was computed. Its
  size grows with the deviating cases and is measured in the benchmark. The event limit and the alignment budgets do
  not bound it (see "Made exact during implementation"); the limit on deviation rows does (amendment of 2026-12-25).
  Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md)), with indexes: 9.9 MB for 40,079 rows
  (ITSM with changes), 29.0 MB for 115,126 rows (onboarding, every case changed), and 97.1 and 120.9 MB for the two
  results at the limit on deviation rows.
- **The `place` of a deviation row** is the place of its move among *all* moves of the form's canonical alignment,
  synchronous ones included, counted from 1. So the rows of a case are in the order of the alignment, with gaps where
  moves are synchronous.
- **The pairs of a form's check** are stored exactly when the form has several admissible orders and its check was
  completed: the number of reachable pairs, the first one included. A form with one admissible order, and a form
  whose check a budget ended, store none.
- Indexes beyond the primary keys are justified in the data design of the G1 package, by the nearest measurements of
  Phase 05, and measured by the benchmark. None was measured on these tables.
  Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md), which holds the sizes and the plans),
  on results of a million events: the three indexes of the case table take 22.1 to 40.4 MB on the four scenario
  logs; the first page of each list took at most 6.7 ms, and every first and middle page of every narrowing at
  most 18.0 ms, both at the median.
  The stored result of the ITSM log is 65.3 MB against a target of 60 MB, which is missed; the owner accepted it on
  2026-12-28 without a change of the tables ([EX-2](../engineering/exceptions-and-release-blockers.md)).

**Retention.** None in this phase: a result stays until its dataset is deleted (TB-06). In demo mode every request
for a check is a write and is refused by the write guard; visitors read prepared results (ADR-0013).

### Limits

| Limit | Initial value | Beyond it |
| --- | --- | --- |
| Events of the dataset (`PULSE_CONFORMANCE_MAX_EVENTS`) | 1,000,000 | Refused when requested (`dataset-too-large`) and by the worker (`too_many_events`) |
| Deviation rows of the result (`PULSE_CONFORMANCE_MAX_DEVIATION_ROWS`; amendment of 2026-12-25) | 500,000 | The check fails in the worker (`too_many_deviations`) before a row is built, and stores nothing |
| Lease and attempts | 600 s and 3 | As for analytics and variants |
| Pairs of one check, and of all checks of a result | 100,000 and 10,000,000 | `undetermined`, reason `limit`, with the scope |
| Size of one alignment, and of all alignments of a result | 1,000,000 and 20,000,000 | Deviations not listed, with the scope |

Every value is initial and stands only once the benchmark has confirmed it. Measured on 2026-12-28
([benchmark](../benchmarks/phase-06-conformance.md), its table "Limits and budgets"): the benchmark states the event
limit and the four budgets as confirmed for its logs, the limit on deviation rows as confirmed for its two logs at the
limit, and the lease as confirmed for its runs (4.3 s at most between two renewals); it did not measure the attempts
limit or any ceiling.

### Checked before publication

- The cases of all forms, plus the cases without a step, are the dataset's cases, each exactly once; the steps of all
  cases plus the other events are the dataset's events.
- Every form has exactly one verdict; conforming, deviating and undetermined cases add up to the cases with a step;
  the reasons add up to the undetermined cases and the marks to the deviating ones.
- A form has a cost and an alignment exactly when it is deviating and was aligned; the cost is at least 1 and at most
  its steps plus the model's shortest run; the alignment is valid in the sense of ADR-0045 and has that cost.
- A deviating case of an aligned form has exactly as many deviation rows as the cost. Each extra step names a step of
  that case with that activity, and no step twice.
- Every number and place is complete, unique and in its defined order; the budget totals add up; the numbers behind
  both fitness figures follow from the rows.
- Every stored count of cases, forms and activities equals the rows that it counts.

A violation fails the job (`invariant_violation`) and stores nothing. The checks confirm that an alignment is valid,
not that it is the shortest or the canonical one: that is what the fixtures and the independent reference are for.

### Threats and controls

This table is the second half of the proposed entry B12 of the threat model, for the check and its results; ADR-0044
holds the half for the import. Every control is planned and none exists yet.

| STRIDE | Threat | Control |
| --- | --- | --- |
| D | A large dataset, a model with many states or many steps at one instant exhaust a worker | The event limit at the request and in the worker; the four budgets with their ceilings; the limit on deviation rows, counted before a row is built (amendment of 2026-12-25); the lease renewed also inside one form; bounded attempts and stable failure codes |
| D | Many distinct requests fill the queue and the disk | Identical requests share one job and one result. Not covered: nothing caps live jobs or stored results, and nothing removes them before their dataset is deleted (TB-06); no rate limit (RB-8) |
| D | A list scans too much or answers too much | Keyset pages of bounded size under the statement timeout. Not covered: a page is bounded in rows, not in bytes (TB-22) |
| T | A wrong result from an engine defect | Invariants and the validity of every alignment before publication; hand-calculated fixtures; an independent reference; hand verdicts written before the engine |
| T | A stored result is altered, or an old one changes its meaning after new code | Triggers refuse updates; the checksum covers every row; a recomputation with another checksum overwrites nothing; a result of an earlier version stays readable and is marked |
| T | A stale or duplicated worker publishes a result | Fenced writes on the shared lease protocol; publication in one transaction that holds the dataset and the model |
| T | A deviation, or a verdict, is read as more than the log supports | A case that only some orders explain, or that a limit left unchecked, is undetermined with its reason; a case that may be incomplete is marked; every list of deviations says that another explanation can be equally short (ADR-0045) |
| T | A forged cursor, or parameters that cannot be combined, reach SQL | Scoped cursors with the range and surrogate checks of the variant lists; such parameters are refused with the rule |
| I | An error, a failure text or a log line repeats an activity name or a case ID | Rules, counts and limits only; a fixed failure text per code. Residual, as in B11: the traceback of an unexpected error, logged for operators, may quote a value |
| I | Results outlive a deleted dataset | Jobs and results cascade with the dataset; publication holds the dataset against deletion |
| E | Demo visitors start checks | The request is a write, refused by the single write guard (ADR-0013). Visitors read prepared results |

## Alternatives considered

- **Budgets in work done** (search states visited before giving up). Simple to build. Rejected: the outcome at the
  limit would depend on the engine's search order, so a second implementation, or the same one after an
  optimisation, could turn a verdict into "undetermined". Both units chosen here are properties of the input.
- **Points times states as the unit of the check as well.** One unit for both. Rejected by the measurement in the
  context: it counts 268,435,456 where 16,384 pairs decide the case, so parallel work recorded with a coarse clock,
  the case the check exists for, would hit the limit first.
- **Refusing the whole result when a budget is reached** (ADR-0022, ADR-0023). Rejected: every other verdict is
  complete, and the owner's rule is that a limit gives "undetermined" with its reason.
- **One alignment per distinct written sequence**, in a table of sequences. This is the unit that the owner approved
  with D12 at G0. Rejected with the written order (ADR-0045): a verdict over every admissible order is a property of
  the form. **The form as the stored unit changes an approved decision and is put to the owner at G1.**
- **Alignment moves as rows** instead of arrays on the form. Nothing queries a single synchronous move, and ADR-0040
  made the same choice for the steps of a variant.
- **Event IDs in the deviation rows.** One join less for the page. Rejected for the checksum, and because the worker
  then reads a wider column for every event.
- **Reading the stored variant grouping** instead of building forms. One implementation of ADR-0039's rules. Rejected
  at G0 (D9): ADR-0040 states that nothing depends on variants. A test reconciles the forms with the grouping's.

## Consequences

- A second implementation of steps and forms exists beside the variants engine. A reconciliation test holds them
  together.
- A check takes a job, never a request. A result is one per dataset, model and configuration, and results accumulate
  (TB-06).
- Raising a budget names a new result and leaves the old one stored.
- The new lists are bounded in rows and time, not in bytes, and join the scope of TB-22. The new read paths join the
  scope of RB-8.
- Event Log Management, Discovery, Analytics and Variants do not change.

## Made exact during implementation

Recorded by the coordinator on 2026-12-24, from the documents task's reading of the code, and corrected on
2026-12-25 after the review of the whole branch. **The first two entries depart from the letter of the decision and
keep its purpose; they are put to the owner at G2.** The third settles a reading. The fourth corrects a statement
of this record about a bound; the owner answered it with a limit, in the amendment at the end of this record.

- **Renewing the lease.** The engine reports progress between forms and, inside one check or one search, at least
  once every 100,000 pairs or nodes, as the decision says. The pipeline renews the lease on such a report only when
  some time has passed since the last renewal: 5 seconds, or a quarter of the lease when that is shorter. So the
  lease is renewed by time, at points that the engine reaches often enough; it is not written to the database
  100,000 pairs apart. The benchmark reports the longest time between two renewals. Measured on 2026-12-28
  ([benchmark](../benchmarks/phase-06-conformance.md)): 4.3 s over 22 attempts, against the lease of 600 s; the
  longest single alignment took 0.4 s.
- **The lock on the dataset at publication.** The model row is held `FOR KEY SHARE`. The dataset is held through
  Event Log Management's `lock_published_dataset`, whose statement renders `FOR NO KEY UPDATE`: a stronger lock than
  this record names. A deletion still waits for the publication, which is what the decision needs; two publications
  for one dataset also wait for each other, which it does not need. The function is older than this phase and is
  used by every module that publishes results; its correction is in the technical backlog and is not made here.
- **Pages go by place.** A page of steps or of alignment moves can end inside an instant, and the first steps that
  a form or case answer carries are cut at 30 names without regard to instants. A missing move carries no instant.
  The interface holds back an instant that is not whole and never shows part of one
  ([interface](../engineering/ai-engineering/phase-06/interface.md)).
- **How many deviation rows there can be.** "Tables" above first said that nothing bounds the deviation table but
  the event limit and the alignment budget. The alignment budgets are spent once per form, on the size of its search,
  and a form's rows are its cost times its cases. So the budgets do not bound the rows: their number is the sum,
  over the listed deviating forms, of cost times cases, and a case can cost as much as its steps plus the model's
  shortest run. By arithmetic on the code, found independently by the security audit and by the review of the
  whole branch: a model that is a sequence of 999 activities is accepted, a log of 1,000,000 cases of one step
  each is within the event limit, its one form has a search of 2,000 against a budget of 1,000,000, and the result
  would have about 10^9 deviation rows. The worker assembles all rows in memory before the one publishing
  transaction, so a result of that shape ended the worker's attempts and stored nothing; no verdict was wrong.
  The owner decided at the G2 fix round, on 2026-12-25, to bound the rows (TB-38): see the amendment below.

## Amendment of 2026-12-25: a limit on deviation rows

Decided by the owner at the G2 fix round, from the last finding above: a narrow, deterministic check before an
excessive row is built or stored, at a measured limit, that refuses an oversized result explicitly, cuts no row,
makes up no verdict and is not tried again.

- **What it is.** The deviation rows of one result are at most `PULSE_CONFORMANCE_MAX_DEVIATION_ROWS`: 500,000 at
  first, at least 1 and at most 10,000,000. A result with exactly that many rows is accepted, and one with one row
  more is refused.
- **Where it is checked.** In the worker, while the forms are aligned in budget order. After each alignment the
  form's extra and missing moves times its cases are added to a sum, before a deviation of that form is written
  down. The first form that takes the sum above the limit ends the work. So no list of deviations and no row of a
  case exists beyond the limit. The request cannot be refused: the number is not known before the alignments.
- **Beyond it.** The job ends as failed at its first attempt, with the code `too_many_deviations` and its fixed
  text, and nothing is stored. The log line of the refusal holds the job's ID, the sum reached and the limit. The
  sum reached is the same for the same input, but it is not the total, because the later forms are not aligned.
  Whether a check is refused does not depend on that order: it follows from the log, the model, the two alignment
  budgets and the limit.
- **It is a limit like the event limit, and not a fifth budget.** It only refuses, so by the rule under "Identity
  and versions" it is not part of the configuration, the cache key or the checksum. Every result within it is the
  one that was computed before, and no version changes.
- **It refuses the whole check, by the owner's decision.** "Alternatives considered" rejects refusing the whole
  result when a *budget* is reached, because a limit of a verdict gives "undetermined" with its reason and every
  other verdict is complete. That still holds for the four budgets. This limit does refuse the whole check all the
  same: also the verdicts already found are not stored, and no verdict is given at all.
- **The value and its origin.** The rule: the largest round number of rows whose memory, added to the worst measured
  grouping of a million events (727.0 MiB), stays under the target of 1.0 GiB for an attempt. Two shapes were
  measured on the development machine, and the worse one decides
  ([by form](../engineering/ai-engineering/phase-06/evidence/g2-deviation-forms.txt), two runs each):

  | Shape | About 500,000 rows add | About 1,000,000 rows add |
  | --- | --- | --- |
  | One form with many cases | 141 and 140 MiB | 178 and 170 MiB |
  | Many forms of one case each | 266 and 283 MiB | 440 and 458 MiB |

  Many forms cost more because each deviation of a form is first an entry of a list. With 727.0 MiB, the worse run
  gives about 1,010 MiB at 500,000 rows and about 1,185 MiB at 1,000,000, so the value is 500,000. An earlier
  measurement of one form alone ([by number](../engineering/ai-engineering/phase-06/evidence/g2-deviation-rows.txt))
  had suggested 1,000,000.
- **What the value does not show.** Each sum is an estimate and not a measured attempt. It was written as an upper
  estimate, and the reviewer's check of this fix showed that it is not one: the two measurements leave out the
  invariants, which for the worse shape raise the added memory from 283 to about 339 MiB, and that sum is about
  1,066 MiB, above the target. Its margin of 14 MiB was already smaller than the difference between two runs, and
  the shapes are chosen, not a search for the worst one. A third measurement, of
  [one whole process](../engineering/ai-engineering/phase-06/evidence/g2-deviation-attempt.txt) with the invariants
  in it, shows that the peaks of the stages do not add: a log of a million events with about 500,000 rows in many
  forms peaks at 548 MiB, and with about 1,000,000 rows at 721 MiB; a log with as many forms as cases, 500,000 of
  each, at 656 MiB. So 500,000 stands on the bare machine with a wide margin, and the derivation by the sum is
  kept above only as the record of how the value was chosen. None of the three is an attempt of the worker, which
  reads its events from PostgreSQL. The benchmark measures whole attempts of two shapes in the container, and
  confirms the value or reports that it must change. Measured on 2026-12-28
  ([benchmark](../benchmarks/phase-06-conformance.md)), each shape on a log of 1,000,000 events: at the limit
  (500,000 rows in few forms, 499,500 in many) both checks complete, in 5.70 and 7.01 s with peaks of 765.2 and
  720.3 MiB against the target of 1.0 GiB; with one deviating case more the check fails with `too_many_deviations`
  at its first attempt after 0.46 to 1.57 s, with peaks of 607.5 and 617.2 MiB, and no row is left in any of the
  five result tables. The value 500,000 stands for these two shapes.
- **The ceiling is chosen.** 10,000,000 rows, already in the cheaper shape, peaked at 1,321 MiB with 11.7 s for the
  checksum: the ceiling stops a typing error and is not a value to run at.

**Alternative, not taken now: a fifth budget.** It would leave the deviations of further forms "not listed", as the
alignment budgets do, and keep every verdict. A budget that can change an outcome is part of the identity, so it
would change the configuration, the cache key and the checksum of every result. It is TB-44 of the
[technical backlog](../engineering/technical-backlog.md), a possible refinement. On 2026-12-25, with the fix
before them, the owner accepted the refusal of the whole check and deferred TB-44 beyond v1.0.
