# ADR-0046: A conformance result is stored per form, and its budgets are part of its identity

- Status: Proposed
- Date: 2026-12-24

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
- An alignment took at most 305 search nodes on those logs, where points times states gives at most 2,058. Against
  the 14 parallel activities, 13 steps at one instant took 122,880 nodes.

## Decision

### Ownership and execution

`pulse.modules.conformance` owns everything below. It reads events through `event_logs.service.read_trace_events`,
which gives the case, activity, lifecycle, timestamp and source position of every event; it needs no event ID in the
worker. It uses the dataset's identity and the lock against deletion, and nothing of Discovery, Analytics or
Variants. Its `engine/` package is pure computation. Import-linter contracts enforce all of it.

A check is a leased job, the fifth type on `pulse.leasing.LeasedPipeline` (ADR-0043): idempotent requests, one live
job per cache key, fencing, a `REPEATABLE READ` snapshot, one publishing transaction, a reconciler. Its log events,
failure texts and stage names are added to the parity tests with its first commit. **The lease is renewed between
forms while the checks and the alignments run**, with a test that a computation longer than its lease completes and
that a lost lease stores nothing (TB-25 records what happens without it).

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
- So one log imported as CSV, JSON and XES gives one checksum. **So does the same log written with another order
  of its same-instant events**, because nothing above reads that order.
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
| `conformance_result` | Result | `id`; unique `cache_key` | Identity, configuration, the model's ID and checksum, totals per verdict, reason and mark, the whole numbers of both fitness figures, what each budget left out, checksum, library versions |
| `conformance_activity` | Activity | `(result_id, number)` | The names behind the numbers; whether the model names it and the log has it; its extra and missing deviations and their cases |
| `conformance_form` | Distinct form | `(result_id, number)` | The instants and their steps as whole numbers, cases, verdict, reason and scope, mark, the pairs of its check, and for a deviating form its cost and canonical alignment move by move, or the scope that left it unlisted |
| `conformance_case` | Case | `(result_id, case_id)` | The case's form, and a copy of the form's verdict, reason and mark, so that the lists by verdict are index scans. A case without a step has a row with no form |
| `conformance_deviation` | Extra or missing step of a deviating case | `(result_id, case_id, place)` | Kind, activity, the source position of the event of an extra step, and of the events before and after a missing one |

- Rows are immutable (a trigger refuses every `UPDATE`) and leave only by cascade with their dataset.
- A result refers to its model with a foreign key that refuses the model's deletion. Deleting a model is also refused
  while a live job names it; a job that finds no model fails with `model_not_found`.
- A case row names its case, whose events are its provenance, as in ADR-0040. A deviation row names events by source
  position, which with the dataset identifies an event (ADR-0014).
- The deviation table has one row per extra or missing step of each deviating case whose alignment was computed. Its
  size grows with the deviating cases and is measured in the benchmark; nothing bounds it but the event limit and the
  alignment budget.
- Indexes beyond the primary keys are fixed with their measurements in the data design of the G1 package.

**Retention.** None in this phase: a result stays until its dataset is deleted (TB-06). In demo mode every request
for a check is a write and is refused by the write guard; visitors read prepared results (ADR-0013).

### Limits

| Limit | Initial value | Beyond it |
| --- | --- | --- |
| Events of the dataset (`PULSE_CONFORMANCE_MAX_EVENTS`) | 1,000,000 | Refused when requested (`dataset-too-large`) and by the worker (`too_many_events`) |
| Lease and attempts | 600 s and 3 | As for analytics and variants |
| Pairs of one check, and of all checks of a result | 100,000 and 10,000,000 | `undetermined`, reason `limit`, with the scope |
| Size of one alignment, and of all alignments of a result | 1,000,000 and 20,000,000 | Deviations not listed, with the scope |

Every value is initial and stands only once the benchmark has confirmed it.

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

A violation fails the job (`invariant_violation`) and stores nothing. The checks confirm that an alignment is valid,
not that it is the shortest or the canonical one: that is what the fixtures and the independent reference are for.

## Alternatives considered

- **Budgets in work done** (search states visited before giving up). Simple to build. Rejected: the outcome at the
  limit would depend on the engine's search order, so a second implementation, or the same one after an
  optimisation, could turn a verdict into "undetermined". Both units chosen here are properties of the input.
- **Points times states as the unit of the check as well.** One unit for both. Rejected by the measurement in the
  context: it counts 268,435,456 where 16,384 pairs decide the case, so parallel work recorded with a coarse clock,
  the case the check exists for, would hit the limit first.
- **Refusing the whole result when a budget is reached** (ADR-0022, ADR-0023). Rejected: every other verdict is
  complete, and the owner's rule is that a limit gives "undetermined" with its reason.
- **One alignment per distinct written sequence.** The unit of the brief. Rejected with the written order (ADR-0045).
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
