# ADR-0050: The organisational analysis and the SLA evaluation are two stored computations of one module, on one leased job

- Status: Accepted (owner, G2 of Phase 07, 2026-12-31)
- Date: 2026-12-29
- Approved by the owner at the design gate (2026-12-29) as the basis of Phase 07
  ([record](../engineering/ai-engineering/phase-07/g1-decision.md)). Accepted with the phase at G2
  ([record](../engineering/ai-engineering/phase-07/g2-decision.md)).

## Context

ADR-0047 defines what is counted between resources and ADR-0049 what a rule says of a case. Both read every event
of a dataset, so both run in the worker, and ADR-0012 asks that their results are deterministic, stored with their
provenance and open onto cases and events. ADR-0030, ADR-0040 and ADR-0046 give the pattern for stored, versioned
results, and ADR-0043 the runner for a leased job.

The module map plans one module for the phase, Organizational Intelligence, with NetworkX for its networks, and the
roadmap gives the whole phase to it. Phase 06 left three lessons that bear on storage and limits: a result's rows
can multiply where no limit looked (TB-38), an answer was bounded in rows and not in bytes (TB-22), and a document
built in the API process delayed other requests (TB-47, EX-2).

Measured for this record ([budgets](../engineering/ai-engineering/phase-07/budgets.md), section 1): each committed
log of 100 cases, repeated under new case names until it has a million events, gives 123,200 to 175,200 cases and
192,720 to 629,552 handovers, with its five or six resources. Plain Python classifies such a log in 1.5 to 2.1 s.
No log of a million events of its own was measured, and none with more resources.

## Decision

### One module, two computations, one job

`pulse.modules.organization` owns both computations, as `variants` owns three (ADR-0040).

- **Boundaries.** It reaches Event Log Management through its public service only, and no other module. No module
  imports it. Its `engine` package is pure computation, Polars and the standard library, with the analysis and the
  evaluation in files that do not import each other. Import-linter contracts enforce all of it.
- **One job table and one pipeline,** the sixth type on `pulse.leasing.LeasedPipeline`: idempotent requests, one
  live job per cache key, fencing, a `REPEATABLE READ` snapshot, one publishing transaction, a reconciler. A job has
  a kind, `organization` or `sla`. Its log events, failure texts and stage names are in the parity tests from its
  first commit. The lease is renewed at every stage boundary and while the engine works.
- **A failed job stores a fixed text for its code,** which never holds a resource name, an activity name, a case ID
  or an attribute value.
- **No new dependency.** The two networks are counts per pair of resources, which Polars groups. **NetworkX is not
  added,** although the module map and rule 3 of ADR-0012 name it; graph measures are outside the phase (ADR-0047).

### What Event Log Management gains

Two read functions in its public service, built like `read_trace_events`: the events with their resource, and the
events with the text of up to four named attributes and whether each is recorded. No table, no index and no
existing function changes. The attribute names reach SQL as parameters.

### Results

- **An analysis** is identified by the dataset's fingerprint, the algorithm `organization`, its version, the schema
  version and the configuration that names the rules of ADR-0047. A dataset has one per version.
- **An evaluation** is identified by the same and the rule's checksum, with the algorithm `sla` and the rules of
  ADR-0049. A dataset has one per rule and version.
- The result's ID is the UUIDv5 of the cache key. A job of one algorithm version run by a worker of another fails
  with `algorithm_version_mismatch`; a result of an earlier version stays readable, marked as not current.
- **Checksum:** the SHA-256 of the canonical JSON of the configuration, the versions, every total and a digest of
  each table by the method of ADR-0040. A resource is in it by name and an event by its source position, as in
  ADR-0046.
- **One log as CSV, JSON and XES** gives one checksum of its analysis, which reads no attribute. It gives one
  checksum of an evaluation where the attributes of the rule's conditions have the same text form in the three
  files, as they have in the files that the generator writes. Where one file records a number or a boolean with
  another text form (ADR-0049), the rule can apply to other cases, and then the totals, the rows and the checksum
  differ.
- **The same log written with another order of its same-instant events** gives the same totals and the same tables
  of resources, pairs and cases; only the records that a handover or a verdict names can differ.
- Results are immutable (triggers), and leave only with their dataset. Recomputing a stored result must give the
  stored checksum.

### Made exact after the design gate (2026-12-29)

On questions of the engine's author. Nothing above changes: each line says which reading the text has, by the
method that the text already names.

- **The checksum of an evaluation holds the rule's checksum,** as the member `rule_checksum`. The method of
  ADR-0040 takes every column of the result's own row but its IDs, the cache key, the fingerprint, the time of
  creation and the library versions. `rule_checksum` is such a column, and it stands in place of the rule's ID,
  as a conformance result holds the checksum of its model (ADR-0046) and a comparison that of its grouping.
  "Every total" above did not name it. Two rules that give the same rows therefore have two result checksums. An
  analysis has no such member.
- **Each table is digested as it is stored.** The names of the resources enter the checksum through the table of
  resources, which holds the number and the name of each. The tables of pairs, cases and handovers hold resource
  numbers. That is what "a resource is in it by name ... as in ADR-0046" says: a conformance result holds the
  names of its activities in one table and their numbers in the others. An event is in it by its record.
- **The numbers do not depend on the file.** A number follows the case ID, the instant and, in a tie, the name
  (ADR-0047). None of the three depends on the format of a file or on the order of its rows. So one log as CSV,
  JSON and XES gives the same numbers and the same digests of all four tables, as the criterion above asks; and
  the same log written with another order of its same-instant events gives the same numbers and the same tables
  of resources, pairs and cases. Only the records depend on the file: they are equal where the files hold the
  events in one order, as the three files of each committed log do (checked for this line on four of them).
- **The columns of the conditions follow the canonical document.** The evaluation receives, for the condition at
  index *i* of the rule, counted from 0, a column `value_i` with the text and a column `recorded_i`. The
  conditions of a rule are in the order of its canonical document, the UTF-8 byte order of their attribute names
  (ADR-0049, "Identity"). The order of the submitted file is not stored and plays no part. The pipeline asks
  Event Log Management for the attributes in that order.
- **"Each limit is counted before the work it bounds" ("Limits", below), limit by limit.** The resources are
  counted before anything is computed per resource. The pairs summed over the cases follow from the number of
  resources of each case and are compared before any pair is formed: that limit bounds the forming of pairs.
  The different pairs can only be counted while they are formed, so they are compared while that goes on and
  before a row of any table is built: that limit bounds the rows of the table of pairs. A refusal keeps nothing.
  The number of different pairs that a refusal carries is the number found when the limit was passed, not the
  number that the log has; only the limit is stored and shown.
- **"While the engine works" ("One module, two computations, one job", above) means two things.** The engine
  calls `progress` once for every 100,000 events while it reads them, while it forms pairs, and between its later
  steps. Each later step works on a whole frame at once and cannot be interrupted, so between two calls lies at
  most one such step, not a fixed number of events. The lease has to outlast the longest of them: the targets for
  a whole analysis of a million events are 7 to 11 s end to end against a lease of 600 s, and the benchmark
  reports the time of the stage.

### Tables

Nine, in one additive migration ([data model](../engineering/ai-engineering/phase-07/data-and-api.md)).

| Table | One row per | Why it exists |
| --- | --- | --- |
| `organization_job` | Request, of either kind | Leases, progress and errors, which change; results never do |
| `organization_result` | Analysis | Identity and every total that a page shows |
| `organization_resource` | Resource | Its number and name, its workload, its handovers out and in, its returns |
| `organization_pair` | Pair of resources with a common case | Both networks: the handovers each way, and the common cases |
| `organization_case` | Case | Its count of neighbouring pairs of each class, its resources as numbers, its return class |
| `organization_handover` | Handover | The two records behind every counted handover (ADR-0012, rule 2) |
| `sla_rule` | Imported rule | ADR-0049; it belongs to no dataset |
| `sla_result` | Evaluation | Identity, the rule, and every total |
| `sla_case` | Case | Its verdict, detail and the records it rests on |

- **Every number that a page shows is a stored column, or a sum or difference of stored columns, and every one
  opens onto a list** (ADR-0012, rule 2). For a number of cases, of handovers or of resources the list has that
  length. For the count of neighbouring pairs of a class the list is the cases that hold such a pair, each row with
  its own count, and the number is their sum; how many cases that is, is stored too. Nothing is counted per
  request. Each stored total is checked against its rows before publication.
- **The cases of a resource and of a pair are read from the case table,** whose rows hold the case's resources as an
  array of numbers. No table has a row per case and resource: the committed logs would give 366,000 to 688,000 such
  rows per million events, for lists that the case table can answer.
- **The table of resources has no index and no constraint on the name** (RB-10, TB-40). The engine's invariant keeps
  names distinct.

### Limits

All refuse; none changes an outcome, so none is part of an identity (the rule of ADR-0046).

| Limit | Initial | Beyond it |
| --- | --- | --- |
| Events of the dataset | 1,000,000 | Refused at the request and in the worker |
| Resources of an analysis | 5,000 | The job fails with `too_many_resources` |
| Pairs of resources with a common case | 100,000 | The job fails with `too_many_resource_pairs` |
| Pairs of resources summed over the cases | 100 times the pairs limit, with no setting of its own | The same failure |

- **Each is counted before the work it bounds.** The pairs summed over the cases follow from the number of
  resources of each case, before any pair is formed: one case with 5,000 resources alone has 12,497,500.
- **A limit refuses the whole analysis, and nothing is stored,** as ADR-0022 decided for a graph: a network with
  some of its resources or pairs left out would be read as the network.
- **The rows are bounded by the event limit:** an analysis has at most one row per case and one per neighbouring
  pair, so at most as many as the log has steps, and an evaluation one row per case. No further row limit is needed.

### Answers

- Every list is a keyset page with a scoped cursor, read under `PULSE_PROVENANCE_TIMEOUT_MS`.
- **Every list answer is bounded in bytes:** a page ends before the row that would take its JSON above 1,048,576
  bytes and holds at least one row. The largest row is a case row, with one case ID and at most 30 labels in three
  lists of at most 10: 31 texts of at most 4,096 characters, which is at most 761,856 bytes at the six bytes that
  an escaped character can take. So one row always fits, and no answer is above the limit.
- The handovers that a resource gives are read through the index of the pairs. Those that it receives, and the
  cases narrowed by a resource or by a class of pairs, are read in key order with a filter, without an index of
  their own, like the narrowings of TB-31. The benchmark times each, and a miss has its rule in the budgets.
- A resource is sent as its number and its label (ADR-0048).

### The import of a rule

It runs in the API. A rule is at most 16,384 bytes and is read in one pass, with nothing to build, so it is not the
case of TB-47. The benchmark times another request during an import at each limit, against the unchanged target of
100 ms.

### Proposed threat-model entry

It moves into the threat model, as built and with its tests, at the end of the phase.

| STRIDE | Threat | Control |
| --- | --- | --- |
| I | A resource name, which can name a person, is shown to someone who should not see it | ADR-0048: the setting, the keyed code, numbers in addresses, the test over every `GET` operation; its limits stated |
| I | The key leaks, or is the same everywhere | Read from the environment only, by the API process only; not given to the worker, the scheduler or the migration; never logged, sent or stored; no default; the API does not start without it when it is needed |
| T | A count between resources is read as more than the log supports | ADR-0047: classes with denominators, the range, the sentences on every figure |
| T | A breach is read as a judgement, or a flag of the log as a breach | ADR-0049: verdicts with reasons, no verdict per resource, no imported flag |
| D | A log with many resources, or many resources in one case, exhausts a worker | The three limits above, each counted before its work; the event limit; lease, bounded attempts |
| D | A huge, deep or ambiguous rule document | The byte limit before reading; one strict shape; refusals without a submitted value |
| D | A list scans or answers too much | Keyset pages, the statement timeout, the byte bound |
| D | Results fill the disk | One analysis per dataset and one evaluation per dataset and rule; bounded by the event limit; retention stays open (TB-06) |
| T | A stale worker publishes, or a result is altered | The shared lease protocol; immutability triggers; the checksum |
| T | A rule is deleted while a result or a live job names it | The restricting foreign key; a lock on the rule row; 409 without waiting |
| E | Demo visitors import, delete or start work | The four writes are refused by the single write guard |

## Alternatives considered

- **Two modules,** one for resources and one for SLA rules. Cleaner names, and a second job table, pipeline and set
  of parity tests for a computation that shares its read, its job and its lifecycle with the first. The tables are
  prefixed by computation, so a later split moves files and not data.
- **NetworkX for the networks.** It stores a graph that two group-by operations already give, and brings a
  dependency for measures that the phase does not have.
- **A table with a row per case and resource.** It would index the lists of a resource's cases, at one to five
  rows per case. The array on the case row answers them by a filtered read in key order; the benchmark times it.
- **No handover rows:** derive the handovers of a pair from the events on request, as discovery derives transition
  pairs (ADR-0020). The rule of ADR-0047 would then exist twice, in the engine and in SQL, and the two could drift.
- **A limit that leaves out the rarest resources or pairs,** as ADR-0042 does for variants. Rejected above.
- **The SLA evaluation in the API,** on request. It reads up to a million events.

## Consequences

- The module map's entry for Organizational Intelligence changes: no NetworkX, workload as totals, and the SLA
  evaluation.
- Storage grows with the handovers: estimated at 150 to 187 MB for an onboarding log of a million events, where
  parallel work makes most neighbouring pairs a handover. Nothing removes a result before its dataset (TB-06).
- The narrowings of the case list by resource and by class of pairs, and the handovers that a resource receives,
  have no index of their own, like the narrowings of TB-31. An index for one of them would be a second migration.
- The page shows `too_many_resources` and `too_many_resource_pairs` with the limit; an operator can raise both up to
  their ceilings on a machine with the memory for it. No ceiling has been measured.
- Changing a rule of ADR-0047 or ADR-0049 is a new algorithm version: new results, with the stored ones kept as they
  were computed.
