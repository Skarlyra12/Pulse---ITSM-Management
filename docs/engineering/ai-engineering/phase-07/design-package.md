# Phase 07: Organizational and SLA intelligence, design package

- Status: **Approved at the design gate (G1)** (owner, 2026-12-29): all thirteen decisions as recommended, D13 with
  option (a), with seven guardrails and instructions for the execution ([record](g1-decision.md)). The text below is
  the package as it was put to the owner, after the corrections of its independent review, with what the approval
  added: the guardrails in the words of the pages, and the execution of the [plan](plan.md), sections 5 and 6.
  Where a figure of section 1 on runs of `make check` differs from the plan, the plan is in force.
- Date: 2026-12-29. Base: `main` at `3fb5b6b` (the merge of pull request #20, Phase 06), read together with the
  closure commit `eba5e22` of Phase 06, which changes documents only.
- Execution: the lean strategy that the owner approved in principle at G2 of Phase 06
  ([record](../phase-06/g2-decision.md), "Phase 07"). After approval, implementation starts from the
  [plan](plan.md) without a further gate before G2.

**The package**

| Part | Where |
| --- | --- |
| Decisions, scope, semantics in short, architecture in short, risks | This document |
| Handover, working together, workload, return | [ADR-0047](../../../adr/0047-organisational-measures-over-steps-and-recorded-places.md), proposed |
| Pseudonymised resource views | [ADR-0048](../../../adr/0048-resource-names-pseudonymised-by-the-api.md), proposed |
| SLA rules and verdicts | [ADR-0049](../../../adr/0049-sla-rules-are-declared-documents-and-breaches-are-derived.md), proposed |
| Module, job, stored results, limits | [ADR-0050](../../../adr/0050-organisation-and-sla-results-are-two-stored-computations.md), proposed |
| Tables, migration, identity, API, settings | [Data model and API](data-and-api.md) |
| Pages, states and the exact words | [Interface](interface.md) |
| The owner's decision, the guardrails and where each one binds | [Decision record](g1-decision.md) |
| Limits, targets and the benchmark | [Budgets](budgets.md) |
| Tasks, gates, the owner's two sittings, what the lean plan gives up | [Plan](plan.md), [task specifications](tasks/README.md) |
| Measurements | [Script](evidence/p07_measurements.py), its [output](evidence/p07-measurements.txt) on the seven committed logs, and a [timed pass](evidence/p07-replicated.txt) |

**In one paragraph.** One new module, `organization`, adds two stored computations on one leased job. The
*organisational analysis* counts, over the completed activities of a dataset, who hands over to whom, who appears in
the same cases, how many steps and cases each resource has, and which cases return to a resource. The *SLA
evaluation* gives every case a verdict against a rule that a person declares and imports: met, breached, open,
undetermined, not applicable or without a start. Neither computation ever uses an order that the log does not record:
a handover is counted only between places whose resource is the same in every admissible order, and the rest is
counted as "order not recorded". A deployment setting makes the API replace the name of a resource by a stable
pseudonym, in the resource member of every answer of every module; other fields of a log are not covered. Every
figure opens onto its cases and events. The phase adds nine tables in one additive migration, seventeen API
operations (four of them writes), eight settings, ten pages with two sections of the dataset page, and no
dependency. It is seven task specifications. **Section 1 lists the thirteen decisions for the owner.**

## 1. Decisions for the owner

Each row is one decision with one recommendation. Alternatives stand only where there is a real choice.

| # | Decision | Recommendation |
| --- | --- | --- |
| **D1** | **Scope and the reading of the exit criteria** (section 2). "Handover counts on the `tiny` tier" is read as: the four classes of neighbouring pairs, the count of every ordered pair of resources and the handovers with their records, on `itsm-tiny` and on new hand-written fixtures. "SLA breaches" as: the verdict of every case under the three rules that ADR-0049 names on `itsm-tiny`, and under the rules of the fixtures. "Pseudonymised in every view" as: with the setting on, no `resource` member and no resource label of any `GET` answer holds a recorded name, and every page that shows a resource says that it shows pseudonyms and that other fields can still hold names | Approve |
| **D2** | **A handover is counted over steps, and only where the log fixes both resources** (ADR-0047). A step is a completed activity (ADR-0039). A step without a resource is counted as "resource not recorded" and is never skipped. A pair of neighbouring steps of which one stands at an instant with two resource values is "order not recorded". The result gives the four counts and two bounds: at least H handovers and at most H + T, where T is the number of pairs whose order is not recorded. The handovers of one pair or of one resource are least numbers in the same way, and every page says so. *Alternatives, both measured:* every event instead of steps (the same handovers on the committed logs, 100 more "same resource" pairs on order-to-cash); skipping steps without a resource (406 handovers instead of 306 on order-to-cash, each across a step whose resource is not known) | Approve as proposed |
| **D3** | **"Ping-pong" is a recorded return:** a step by a resource, a later step by another recorded resource, and a later step by the first again, at three different instants. A case returns, may return (order not recorded) or does not. **The page says that work in parallel looks the same:** measured, 75 of 100 onboarding cases return to a resource, because three teams work at the same time; 1 of 100 ITSM cases does. *Alternative:* count returns over chosen activities only (for example "Reassign"). It is not in this package and would need its own parameter and identity | Approve as proposed |
| **D4** | **Workload is steps and cases per resource, as totals.** The module map also names "workload over time" and "resource-activity profiles"; the roadmap names neither | Totals only. The other two get a backlog row, without a release |
| **D5** | **The networks are shown as tables:** a list of pairs with both directions and the common cases, and a matrix when the result has at most 12 resources. No drawing with React Flow and ELK. *Alternative:* a drawing as an eighth task, with a view contract, a rendering budget, a non-graph alternative of its own and an amendment of ADR-0025. The tables are the accessible form in either case, and ELK's layered layout suggests a flow that a handover network does not have | Tables only in v1.0; a backlog row for the drawing |
| **D6** | **Pseudonymisation** (ADR-0048): applied by the API, switched for the whole deployment by `PULSE_RESOURCE_NAMES`, with a code derived by HMAC-SHA-256 from a key, the dataset and the name. It covers the `resource` member and the resource labels of every `GET` answer; section 4 lists what it does not cover, other fields of a log first among them. **It adds a secret,** `PULSE_RESOURCE_PSEUDONYM_KEY`, which only the API service is given, and one read operation, `GET /api/v1/presentation`. The preview of a file that is being imported is exempt. *Alternatives:* a switch on the page, per request (weaker: the names still leave the API whenever a client asks); a key generated in the database instead of an environment secret (no secret to configure, but a migration that writes a random value) | Approve as proposed. Which value the public demo runs with is decided in Phase 10 |
| **D7** | **The SLA rule and its verdicts** (ADR-0049): a JSON document with conditions on attributes, a start activity, an end activity and a limit in seconds; the clock runs from the first completed start to the first completed end after it; "within" includes the limit; the value of an attribute **on the start event** decides whether the rule applies, and cases in which it changes later are counted and listed on both sides; a case whose starts at the first instant differ on the conditions is counted on its own, as neither inside nor outside the rule; the verdict is the one that every admissible order gives | Approve |
| **D8** | **Time and open cases.** Wall-clock time in UTC only: no business calendar, no working hours, no pause. A case without a recorded end is `breached` only when its own later events lie beyond the limit, and `open` otherwise. *Alternative:* judge open cases against the latest event of the whole log. That assumes the log is complete up to its end, which ADR-0028 declined to assume | Approve as proposed |
| **D9** | **Architecture** (ADR-0050): one module with two computations and one job table (the sixth leased job); nine tables in one additive migration; seventeen operations; eight settings; two new read functions in the public service of Event Log Management; no new dependency. **NetworkX is not added,** although the module map and the text of ADR-0012 name it | Approve |
| **D10** | **Limits, targets and "material"** ([budgets](budgets.md)), all initial values; every new list bounded to 1 MiB an answer; and **every figure of a result opens onto cases and events,** either as a list of its length or as the cases whose own counts add up to it ([data model](data-and-api.md), section 4) | Approve |
| **D11** | **Ground truth before the engine:** hand-written expectations for `itsm-tiny`, about twenty small logs and about twenty rule documents, by a QA session that is not the engine's author, and an independent reference that tries every admissible order one by one. The same QA session writes both, which is less than Phase 06 had | Approve |
| **D12** | **The execution plan** ([plan](plan.md)): seven task specifications, four integration gates run by the coordinator, and two sittings of the owner: one for the backup, the one migration and the `compose.yaml` lines, and one for the benchmark and a run of the end-to-end suite on a pseudonymised deployment. One final review. Models as in Phase 06: Opus with high effort for the engines (T3) and the independent review (T7), Sonnet otherwise. The plan's section 8 says what this gives up against Phase 06, with the risk of each point. *Alternative, to have fewer sessions:* one session for both the security audit and the independent review. Not recommended: both are read-only, run side by side and cost no gate | Approve |
| **D13** | **How workers test API code. A plain choice.** In a worker's sandbox the project's Python cannot be executed (verified on 2026-12-29: the interpreter of `apps/api/.venv` gives "operation not permitted", and `uv run` ends with "Failed to query Python interpreter"). So nothing that goes through `uv run` starts there: `make test-unit`, `make lint`, `make typecheck`, `make contracts`, or `pytest` on one file. Only `make check`, `make test` and `make e2e` leave the sandbox. **(a) Keep every setting as it is.** A worker on API code runs the whole `make check` once before its handoff, in a turn that the coordinator gives, as in Phase 06; a task that changes a response model (T2, T4) runs it, commits the regenerated contracts and runs it again. Lint, type and import-contract errors are then first seen in that run. Seven such runs by workers and four by the coordinator. Targeted tests in the workers hold for the web package only. **(b) Change the sandbox** so that it reads the project's Python, the one-time setup that the [workflow](../workflow.md) describes. It is a sandbox setting at the owner's user level; only the owner can decide and apply it, and no agent applies it | **(a).** The owner's standing instruction is that sandbox and user-level settings stay unchanged, and the package does not assume otherwise. The lean plan then still saves by having seven tasks instead of nineteen and no gate and no review per task; it does not save the worker's whole-suite run on an API task ([plan](plan.md), section 5) |

**To note, not to decide.**

- The three clean committed logs do not show the class "order not recorded" at their recorded precision: 0 of 471,
  536 and 712 neighbouring pairs. With the clock rounded to the hour it is 133, 294 and 68 of them. Of the noisy
  logs only the ITSM one has such pairs, 2 in one case. So the class rests on fixtures, as "undetermined" rested on
  ITSM alone in Phase 06.
- No committed log shows a possible return, an SLA verdict that depends on an order, a start that is not unique or
  an attribute that changes inside a case. These rules are proved on fixtures only.
- The resources of the three scenarios are teams, five or six per log, not people. Pseudonymisation is therefore
  shown on team names, in the tests and in a demo that turns it on.
- The steps of one resource open the cases of that resource. A row of that list does not say how many of the case's
  steps are the resource's; the events of the case show them. Storing it would need a row per case and resource,
  366,000 to 688,000 rows per million events, which ADR-0050 leaves out.
- The number of a resource is shown also on a pseudonymised deployment. It follows first appearance, and the name
  only among resources that first appear at one instant of one case (ADR-0047, ADR-0048).
- "Targeted tests in the workers", which the approved strategy names, is reached for the web package only (D13).

**After approval,** T1 and T2 start. The next owner gate is G2, unless something material happens before.

**What the approval changed in the rows above.** The table is kept as it was put to the owner, because it is what
was approved. Two of its figures are no longer the plan's:

- **D13.** "Seven such runs by workers and four by the coordinator" was eleven runs of `make check`. The owner asked
  that no complete gate is repeated where equivalent evidence exists, so the plan now has eight whole-suite runs,
  all by workers, and the coordinator repeats none: seven of `make check` and one of `make test`. The last task
  before a gate makes the run that counts for it. T2 runs `make check` once, not twice. T4 needs three runs, not
  two: one of `make test` that yields its recorded answers, then the two of `make check`
  ([plan](plan.md), section 5).
- **D12.** The two sittings stay two. The first now also holds a short trial of the benchmark script, which T6 hands
  over before the rest of its stage B, and it moves from gate B to after the merge of that script. The second keeps
  the full run and the one end-to-end run on a pseudonymised deployment ([plan](plan.md), section 6).

## 2. Scope and non-goals

**In scope,** as the [roadmap](../../../roadmap.md) says and no more: the handover network, the working-together
network, workload, reassignment ("ping-pong") analysis, pseudonymised resource views in every view, and SLA rules
that a person declares, evaluated against events, with each breach derived and opening onto its events.

**Exit criteria,** unchanged: handover counts and SLA breaches on the `tiny` tier match hand-written expectations;
resource names can be pseudonymised in every view. D1 says how they are read and tested.

**Not in this phase:**

| Not built | Why it is named |
| --- | --- |
| Business calendars, working hours, holidays, time zones, pauses and restarts of an SLA clock | Phase 04 left calendars out; v1.0 counts wall-clock time, and says so on every result |
| Prediction of a breach, of a load or of anything else | No model that forecasts is in the engine (ADR-0012) |
| Causal claims: that a handover caused a delay, that a resource caused a breach | A count is an observation |
| Scoring, ranking or judging a person or a team; a breach per resource | The result has no column that attributes a verdict to a resource |
| Social-network metrics beyond the two networks: centrality, communities, similarity of profiles, organisational roles | Not in the roadmap; they would bring NetworkX |
| Workload over time, resource-activity profiles, a drawing of a network | D4 and D5 |
| A resource read from an attribute, or two resource fields (a person and a group) | The resource is the event's `resource` field, chosen at import |
| A handover across a step without a resource, a handover between a start and a complete of one activity | ADR-0047 |
| Rules on more than one start or end, on the last end, on counts or on resources; editing a rule in the browser; evaluating several rules in one request | ADR-0049 |
| An SLA breach as a deviation of conformance checking, or on the process map | Phase 06 is closed |
| Removing old results (TB-06), rate limits (RB-8), a list of allowed hosts (TB-41), the error texts of the database in the log (RB-10) | Existing rows; section 6 says what this phase does to each |
| Simulation, performance and accessibility work across pages, the public demo and its seeding | Phases 08, 09 and 10 |

## 3. Semantics in short

The records are normative; this is the part that can be checked by hand.

**Steps, places and instants.** A *step* is a completed activity, and an *instant* a timestamp of a case with at
least one step, both as ADR-0039 defines them. The steps of a case stand at *places* 1 to *n* in time order; the
steps of one instant fill neighbouring places in an order that the log does not record. A place is *recorded* when
every admissible order (ADR-0045) puts a step with the same resource value there, which is so exactly when its
instant holds one resource value. "Not recorded" is a value.

**Neighbouring pairs.** A case with *n* steps has *n* − 1 pairs of neighbouring places. Each gets one class:

| Class | When |
| --- | --- |
| `handover` | Both places are recorded and name two different resources |
| `same_resource` | Both places are recorded and name the same resource |
| `resource_not_recorded` | Both places are recorded and at least one has no resource |
| `order_not_recorded` | At least one place is not recorded |

The four counts add up to the steps less the cases with a step. Every admissible order holds the *H* handovers that
are counted, and at most *T* more, where *T* is the number of pairs whose order is not recorded. *H* and *H* + *T*
are bounds, not values that an order need reach, and the handovers of one pair or of one resource are least
numbers in the same way.

**Worked on `itsm-tiny`** (24 steps in 4 cases, 20 pairs): 5 handovers, 7 pairs with the same resource, 8 with a
resource not recorded, 0 with an order not recorded. The five: Service Desk L1 to Network Ops (INC-1, records 3 and
4), to Database Team (INC-2, 8 and 9), to Workplace Support (INC-3, 15 and 16) and to Identity & Access (INC-4, 21
and 23), and Database Team to Network Ops (INC-2, 9 and 10). In INC-3 the group that resolved, then the reopening
without a resource, then the same group again are two pairs with a resource not recorded, not a handover and not a
return.

**Working together.** Two resources work together in a case when each has a step in it. The network counts those
cases per pair. It needs no order.

**Workload.** Per resource: its steps, and the cases in which it has a step. A share is its steps over the steps
that name a resource, sent as two whole numbers.

**Return.** A case returns to a resource R when it has a step by R, at a later instant a step by another recorded
resource, and at a later instant again a step by R. When that holds only with instants that are not all different,
the case *may* return and the order is not recorded. For one resource, "returns" is true in every admissible order
and "may return" in some and not in others; the measurement script checks both against every order, one by one.

**What is not claimed.** A handover is two neighbouring steps of a case that different resources recorded. It is
not proof that work was passed on, and work done in parallel alternates in the same way. Working together does not
say that two resources worked at the same time or with each other. Workload counts recorded steps, not effort or
time. No figure judges a person, and a resource can be a team or a system.

**SLA verdicts.** For a rule with start activity A, end activity B and limit L, and one case:

| Verdict | When |
| --- | --- |
| `no_start` | The case has no step of A |
| `not_applicable` | The first step of A does not meet the rule's conditions: another value, or the attribute is not recorded |
| `met` | In every admissible order the first step of B after the first A lies within L of it |
| `breached` | In every admissible order it does not: the first B after A is later than L (end recorded), or no B is recorded and the case has an event later than L after A (end not recorded) |
| `open` | No B is recorded after A, and no event of the case is later than L after A |
| `undetermined`, reason `order` | A step of B shares the instant of the first A, and the next B is late or absent |
| `undetermined`, reason `attribute` | The steps of A at the first instant differ on the conditions. **The log does not record whether the rule applies,** so the case is neither among the cases it applies to nor among those it does not |

Every case is in one of four groups, which add up to the cases: no start; the rule does not apply; it is not
recorded whether it applies; the rule applies. The cases it applies to are the met, the breached, the open and
those undetermined for an order, and they alone are the denominator of the range that is stated beside the rate.

On `itsm-tiny`, under "every incident resolved within 3 hours": INC-1, INC-3 and INC-4 are met with 2 hours each,
and INC-2 is breached with 3 hours 30 minutes, from record 6 to record 11. Under "P1 resolved within 4 hours":
INC-4 is met, INC-1 and INC-3 are not applicable for another value, and INC-2 because it records no priority.
Under "P2 resolved within 1 hour 30 minutes": INC-1 is breached with 2 hours.

**Traceability (ADR-0012).** Every figure of a result is stored and opens onto cases and events; the
[data model](data-and-api.md), section 4, names the member and the list for each. A count of cases, of handovers or
of resources opens a list of that length. A count of steps, of events that are not steps or of pairs of a class
opens the cases that hold them, each with its own count, and is their sum. A handover names its two records, a
verdict its start record and its end or last record, and each record is a row of the existing events list of its
case. Nothing is counted per request, and no generative model is involved.

## 4. Pseudonymised resource views

**What "every view" means.** The `resource` field is a member of four existing schemas of three modules, is sent
by five existing operations, and is shown by three existing components. Phase 07 adds its own.

| Surface | File | Shows |
| --- | --- | --- |
| Events of a dataset | `apps/api/src/pulse/modules/event_logs/schemas.py` (`EventRecord`), `apps/web/src/app/datasets/[id]/EventsTable.tsx` | The resource of each event |
| Events of an activity of a model | `apps/api/src/pulse/modules/discovery/schemas.py` (`ProvenanceEvent`), `apps/web/src/app/models/[id]/activities/[nodeId]/ActivityEvents.tsx` | The same |
| Pairs of a transition of a model | The same file (`EventPairView`); the page `TransitionPairs.tsx` shows no resource today | Sent, not shown |
| Executions of an activity | `apps/api/src/pulse/modules/analytics/schemas.py` (`EventRefView` of `ExecutionView`), `apps/web/src/app/analytics/[id]/activities/[nodeId]/ExecutionTable.tsx` | The resource of the start and of the complete |
| Pairs of a transition, with elapsed time | The same file (`PairEventView`); the page `PairTable.tsx` shows no resource today | Sent, not shown |
| The earlier execution of a waiting time | `EventRefView.resource` of `previous_completion`, `apps/web/src/components/analytics/text.ts` | Never filled today (TB-21); covered when it is |
| The first and the last event of a case, in the cases of an analytics result | `EventRefView` of `CaseContributionView.first_event` and `last_event`, in the same file | The member exists and is null today; covered when it is filled |
| Variant pages and conformance pages | | No resource in any answer |
| The new lists of this phase | `organization/schemas.py` (`ResourceRef`) | The label of every resource |
| Exports | | None exists. A future export takes its names from the same function |

**Applied by the API.** One function of the platform, `pulse.pseudonyms`, turns a dataset and a recorded name into
the label that is sent. Every schema above calls it. With `PULSE_RESOURCE_NAMES=recorded`, the default, the label is
the name and every existing answer is unchanged. With `pseudonymised` it is a code such as `R-7K2M-9QXA-4TDP`: 60
bits of HMAC-SHA-256 over a fixed label, the dataset's ID and the name, under `PULSE_RESOURCE_PSEUDONYM_KEY`. A
missing resource stays missing. The setting is read at startup; with `pseudonymised` and no key of at least 32
characters the API does not start. Only the API is given the key: the worker, the scheduler and the migration
start without it.

**One more read on four operations.** The function needs the dataset. Of the five operations only the events of a
dataset carry it. The rows behind the other four carry none: the events of an activity and the pairs of a
transition of a model in `discovery`, the executions of an activity and the pairs of a transition of a result in
`analytics`. On those four the handler reads the dataset's ID once more per request, and only when the setting is
`pseudonymised`.

**Stable, and scoped.** One resource has one code in every answer about one dataset, in every session, as long as
the key stays. Two datasets give two codes for the same name, also two versions of one log. A changed key changes
every code.

**Who switches it.** The person who runs the deployment, in its environment. No visitor and no request can switch
it, and no resource member of an answer can hold a name while it is on. `GET /api/v1/presentation` says which of
the two is in force, and every page that shows a resource then says: "Resource names are replaced by pseudonyms in
this deployment. A pseudonym is the same on every page of one dataset. Pseudonyms are not anonymity: other fields
of a log can still hold names, and a resource can still be recognised by what it did." It is the notice of the
[interface](interface.md), section 1, word for word.

**The proof, and what it does not show.** One integration test walks every `GET` operation of the OpenAPI document
against seeded datasets with results of every module. With the setting on, no text value of any answer equals a
recorded resource name of the dataset. With it off, the names are found where this table says. A `GET` operation
without an entry in the test's table fails the test, so a later route cannot be forgotten. The test compares whole
text values, with one request per operation: it does not find a name inside a longer text, in the name of a member,
in the body of an error or in the answer of a `POST` or a `DELETE`. Errors and job texts hold no value of a log by
their own rule (ADR-0009), which is tested where each is raised.

**What pseudonymisation does not protect against.** The full list is kept in the threat model, in the entry of this
phase (section 9); the notice on the pages carries its first point.

- **Anyone with the database, a backup of it, or the key.** The tables hold the names.
- **Other fields of a log.** An attribute can hold a name (an assignee, a reporter, free text), and so can a case
  ID, an activity name, the name of a dataset and the name of the imported file. Only the `resource` field is
  replaced; the events list sends an event's attributes whole.
- **A rule document.** The name of an SLA rule and the values of its conditions are sent back as imported.
- **The preview of an import.** It shows the first records of a file to the person who chose that file.
- **What was sent before the switch:** answers, screenshots and whatever a browser, a cache or a proxy kept.
- **Re-identification by behaviour.** A code is stable on purpose, so everything one resource did stays linked. A
  reader who knows who works at night, who alone performs an activity, or how large each team is can name a code.
  In a small team this is easy.
- **The number of a resource** in a result, among resources that first appear at one instant of one case: there it
  follows the names (ADR-0047).
- **The log of the database.** An error text of PostgreSQL can quote a row (RB-10); the new tables hold resource
  names too.
- **A legal duty.** Pseudonymised personal data are still personal data.

## 5. Architecture in short

```mermaid
flowchart TB
    subgraph web["apps/web"]
        P["organization, organization-jobs,<br/>sla-rules, sla"]
    end
    subgraph organization["pulse.modules.organization (new)"]
        API[api, schemas] --> S[service]
        T[tasks] --> PL[pipeline]
        PL & S --> EN["engine: network, rule, sla,<br/>result, invariants"]
        S & PL --> M[(nine tables)]
    end
    P -->|generated types| API
    S -->|enqueue| Q[(Redis)] --> T
    PL & S --> EL["event_logs.service<br/>(two reads added)"]
    PL & S --> L["pulse.leasing (unchanged)"]
    API --> PS["pulse.pseudonyms (new, platform)"]
    EV["event_logs, discovery, analytics: schemas"] --> PS
```

- **One module, two computations,** as `variants` holds three: the roadmap gives the phase to Organizational
  Intelligence, and one job table saves a second leased job. The two engines do not import each other.
- **Boundaries.** The module reaches Event Log Management through its service only, and no other module; no module
  imports it; `organization.engine` is pure (Polars and the standard library). `pulse.pseudonyms` is platform code
  and imports no module. Import-linter contracts for all four.
- **Event Log Management gets two read functions** and nothing else: the events with their resource, and the events
  with the text of up to four named attributes. No table and no existing function changes.
- **Storage.** Nine tables in one additive migration on `a3d8f1c6b2e9`: the job, five tables of an organisational
  result, the rule, and two tables of an SLA result. Results are immutable, carry a checksum, and leave with
  their dataset. A rule belongs to no dataset and is deleted only while no result and no live job names it.
- **Identity.** A result is named by the dataset's fingerprint, the algorithm and its version, the configuration
  and, for an evaluation, the rule's checksum. No limit is part of an identity, because every limit of this phase
  only refuses.
- **Demo mode.** The four writes are refused by the existing write guard; the thirteen reads are served.
- **Answers** are keyset pages bounded in rows, in time (`PULSE_PROVENANCE_TIMEOUT_MS`) and in bytes: no answer is
  above 1 MiB, because the largest row, a case with 30 labels, stays below it.

Details: [data model and API](data-and-api.md).

## 6. What this phase does to the open items

No existing item is closed, changed or relabelled by this package.

| Item | Effect of Phase 07 |
| --- | --- |
| RB-8, rate limits | **Scope grows:** the paths under `/api/v1/organization-*`, `/api/v1/sla-*` and the two requests under a dataset. The costly ones are the two requests for work and the import (demo mode refuses all three) and the narrowed case lists, which read the case table of a result |
| RB-10, TB-39, row data in database error texts | **Not made worse in kind; one more place.** A new table holds resource names. It gets no index and no constraint on the name, so that a constraint error cannot quote one; an error during `COPY` still can |
| RB-6, demo write guard | Four new writes, covered by the test that enumerates every write |
| TB-22, answers bounded in bytes | **Met for the new lists:** no answer is above 1 MiB. The largest row is a case row with one case ID and at most 30 labels, three lists of 10: at most 761,856 bytes. The row stays open for the variant and conformance lists |
| TB-47, EX-2, an import in the API process | **Not made worse:** an SLA rule is at most 16,384 bytes and is read in one pass, with no states to build. The benchmark times another request during an import at the limit, against the unchanged 100 ms |
| TB-06, retention | **Grows:** one organisational result per dataset, and one SLA result per dataset and rule, until the dataset is deleted. Estimated by arithmetic for a log of a million events: about 76 to 187 MB for an organisational result and 28 to 46 MB for an SLA result ([budgets](budgets.md)) |
| TB-23, TB-42, long case IDs in cursors | The two new case lists have the same limit |
| TB-31, narrowings without an index | The same kind, more of it: the narrowings of the organisational case list by resource and by class of pairs, and the handovers that a resource receives, are read in key order with a filter. The benchmark times each, and the budgets say what follows a miss of the first-page target |
| TB-33, TB-34, TB-43, the dataset lock and `COPY` | The new pipeline uses the same lock and the same bulk insert |
| TB-35, a name with outer whitespace never matches | **Not repeated:** a rule with such an activity name is refused at import |
| TB-45, a deletion that waits for a lock answers 503 | **Not repeated:** the deletion of a rule asks for its lock without waiting and answers 409 |
| TB-17, outputs that follow the source order | Nothing new follows it, but for the records that a handover names and the start, end and last record of an SLA row |
| TB-27, the length of `make check` | Grows with the new tests. The plan runs it seven times, all by workers on API tasks; three of those runs count for gates A, B and C, and gate D takes the last one when the closing changes documents only. Beside them stand three runs of `make test`, which is most of its length: one of T4 for its recorded answers and two of T6 for the deliberate breaks ([plan](plan.md), section 5). It was eleven runs of `make check` and four of `make test` before the approval |
| TB-21, TB-41, TB-01, TB-28, TB-30, TB-44 | Not touched |

## 7. Risks

| Risk | Effect | Response |
| --- | --- | --- |
| A reader takes a return for a reassignment, or a handover for a transfer | Wrong conclusions about teams or people | The sentences of the [interface](interface.md), section 3, on every figure; D3 |
| A log with a coarse clock | Most pairs are "order not recorded": 455 of 471 on ITSM with dates only | Correct, counted and said on the page |
| A pseudonym is taken for anonymity | Personal data are shared as if they were not | The notice on every page, which says that other fields can still hold names; the list of section 4 in the threat model; the comment beside the setting in `.env.example` |
| A later route sends a resource name | The exit criterion is broken silently | The test that walks every `GET` operation and fails on an unlisted one |
| The key is lost or changed | Every code changes; old screenshots no longer match | Stated; nothing stored depends on the key |
| A log with many resources | Pairs grow with the square of the resources | Limits on resources and on pairs that refuse the whole analysis; the benchmark runs a log at both |
| Storage of handover rows | Up to one row per step: 150 to 187 MB estimated for the onboarding log of a million events | A target per log; TB-06; the bound is the event limit |
| Worker memory | The read with the resource column was never measured alone; the only attempt that carried it peaked at 944 to 1,003 MiB (Phase 04) | The existing target of 1.0 GiB stays; a peak above it is material and stops for the owner |
| A mistake shared by the fixtures, the reference and the engine | Wrong counts that agree | Two authors, not three; the measurement script as a third reading; the final review |
| Larger tasks, one review at the end | A defect is found late, on a large diff | Two agreed places to split a task; the coordinator reads each product diff at its merge; plan, section 8 |
| No targeted API tests in a worker (D13) | Lint, type and test failures of API code show only in a whole `make check` of more than 20 minutes; the engine's author gets slow feedback | Accepted with D13 (a): the eight runs of the plan's section 5 (seven of `make check`, one of `make test`) and no other; fixtures to test against exist before the engine |
| A figure that opens onto cases through an unindexed filter | A first page above 100 ms on a large result | The benchmark times every narrowing; the budgets' rule for a missed first page; an index would be a second migration and the owner's decision |
| One full run of the benchmark | A script that fails at its first run costs the owner's second sitting | The script has an integration test that runs its smallest section against a database, and is trialled on one small log in the owner's first sitting, before the full run |
| A count of steps is read as a judgement of a resource | A team or a person is ranked by a number that measures no merit | The two sentences above the resources table, the list of words that the resource pages do not use, and the component test of AC-20 ([interface](interface.md), section 3) |
| Little free disk: 26 GiB of 460 GiB at the closure of Phase 06 | A benchmark database or a new worktree does not fit | Workers reuse existing worktrees; the benchmark drops each throwaway database before the next log; the owner's cleanup is still deferred |
| No CI since the billing lock (EX-1) | Local evidence only | Gates on the exact commit, results recorded |

## 8. What could not be determined

- **Any time or memory of the engine.** No engine exists, and the project's interpreter cannot run in this
  session's sandbox, so no Polars prototype was measured. The timed pass is plain Python on the committed logs
  repeated to a million events: 1.5 to 2.1 s for places, pairs and returns, and 0.3 s for one rule.
- **Bytes per row of the new tables.** The storage targets are arithmetic: measured rows per event times the bytes
  per row that Phase 06 measured for tables of the same shape.
- **A log with many resources.** The committed logs have five or six. The limits of 5,000 resources and 100,000
  pairs are the existing limits of a stored graph, taken by analogy.
- **How a typed attribute value reads through PostgreSQL** for every number that a JSON or XES file can hold. The
  rule is written on the text form that PostgreSQL gives; T4 tests it on a fixture.
- **Whether a function of `discovery` or of `analytics` already gives the dataset's ID of a model or of a result.**
  Four of the five existing operations do not hold it (section 4): the review of this package read that from the
  schemas, and T2 confirms it in the code and adds the one read where none exists.
- **Real names.** No log with people as resources may be used, so pseudonymisation is shown on team names.

## 9. Edits to existing files

**Made at the approval, on 2026-12-29.** Nothing of these is left for the closing but what the second table names.

| File | Edit made |
| --- | --- |
| `docs/roadmap.md` | Phase 07 only: the status "Design approved (owner, 2026-12-29); in implementation"; the reading of the exit criteria (D1); wall-clock time (D8); what is not built (D4, D5); the link to the decision |
| `docs/adr/README.md` | Four rows, 0047 to 0050, *Proposed* |
| `docs/engineering/technical-backlog.md` | Four new rows, TB-48 to TB-51: workload over time and profiles (D4), a drawing of a network (D5), returns over chosen activities (D3), business calendars (D8). No existing row changed |

**Still to be made,** by the closing or by the task named.

| File | Edit | By |
| --- | --- | --- |
| `docs/roadmap.md` | Phase 07: the status after acceptance, and the exit criteria with their evidence | Closing, after G2 |
| `docs/adr/README.md`, ADR-0047 to ADR-0050 | The status *Accepted*, when the owner accepts the phase. No agent sets it | The owner's decision at G2 |
| `docs/architecture/domain-modules.md` | Module 8 as decided: no NetworkX, workload as totals, the SLA evaluation, the tables, operations and limits; the two reads under Event Log Management; `pulse.pseudonyms` among the platform code | Closing, as built |
| `docs/architecture/glossary.md` | "Handover of work" and "Reassignment" replaced by the definitions of ADR-0047; new entries for place, neighbouring pair, working together, workload, return, pseudonym, SLA rule and its verdicts. "Undetermined" gets a fourth meaning, and "open" a second | Closing |
| `docs/architecture/synthetic-dataset-strategy.md` | What Phase 07 takes from the scenario table; the new fixtures; the sentence on resource names | Closing |
| `docs/architecture/dependency-evaluation.md` | NetworkX: not used by Organizational Intelligence | Closing |
| `docs/security/threat-model.md` | A boundary B13 for this phase, as built, with its tests. **It is the document that carries the full list of what pseudonymisation does not protect against** (section 4 and ADR-0048), and the closing owns it. Also the B5 row on personal data, the B10 row on resource names in provenance, and the scope line | Closing (architect) |
| `docs/engineering/technical-backlog.md` | Additions to TB-06, TB-22, TB-23 and TB-31 as section 6 says, with the measured figures; TB-27 with the measured length of `make check`; TB-28 if a test failed once and passed when run again | Closing |
| `docs/engineering/exceptions-and-release-blockers.md` | RB-8: the new paths. RB-10: the new table | Closing |
| `docs/operations/resource-budget.md` | A section for the jobs of this phase, after the benchmark | Closing |
| `apps/api/src/pulse/config.py`, `.env.example` | Eight settings. Beside the two of T2, a comment of a few lines: what the setting replaces, that this is pseudonymisation and not anonymisation, that other fields can still hold names, and where the full list is. The key's name stands with an empty value | T2 (two), T4 (six) |
| `compose.yaml` | Eight lines: seven in the environment that four services share, and the key's line under the `api` service alone, which passes the value through and has no default. The file is protected | Coordinator, once, with the owner's approval, in the owner's first sitting |
| `datasets/synthetic/README.md` | The two new fixture folders | T1 |
| `docs/CODEBASE_MAP.md`, `README.md` | Refreshed at the end. `README.md` is outside `docs/`: an edit to it after the last counted run of `make check` costs one run of the coordinator ([plan](plan.md), section 5) | Closing |
| The overview in `CLAUDE.md` | Refreshed at the end. `CLAUDE.md` is a governance file and the framework is frozen: **only with the owner's approval at the closing.** The same note on a run applies | Closing, after that approval |
| `docs/engineering/ai-engineering/phase-07/` | The acceptance report for G2, one consolidated report, with the gate table and the raw output of the benchmark | Closing |

The text of ADR-0012, rule 3, names NetworkX among the library versions. An accepted record is not edited; ADR-0050
says that the library is not used.

## 10. Found wrong or stale in existing documents

Reported, not corrected.

| Where | What |
| --- | --- |
| `docs/architecture/synthetic-dataset-strategy.md`, "Generation method" | It describes arrivals shaped by a weekly calendar, waiting from resource capacity, shift calendars, and names "from a generated, obviously fictional name list". The generator (`apps/api/src/pulse/synthetic/scenarios.py`, `generator.py`) draws arrivals from one exponential distribution and waits from log-normal ones, and its resources are five or six fixed team names |
| The same file, the scenario table | "Ping-pong reassignment" and "SLA breach by delay" are listed as injected deviations. Neither is injected or labelled: both arise from the scenario's own loop and waits |
| `docs/architecture/domain-modules.md`, module 8 | NetworkX, workload over time and resource-activity profiles go beyond the roadmap |
| `docs/architecture/glossary.md`, "Handover of work" | Defined on events that directly follow, without a word on a missing resource or a shared instant |
| `Makefile` (its first comment), `docs/CODEBASE_MAP.md` ("Commands"), the tasks README of Phase 06, TB-27 | `make check` is called the fast gate, of 7 to 8 minutes. The API tests alone took 1,182 to 1,370 s in the last four runs |
| `docs/engineering/ai-engineering/workflow.md`, "Working under the sandbox"; `.claude/agents/qa-engineer.md` | They read as if sandboxed commands could run the project's Python, after a one-time setup at the owner's user level. That setup is not in effect, and by the owner's standing instruction the settings stay as they are, so `make lint`, `make typecheck` and `make test-unit` do not start in a worker (D13) |
| The local branch `main` of this clone | It stands at `8709b0d`, the merge of Phase 03. `origin/main` is `3fb5b6b` |
