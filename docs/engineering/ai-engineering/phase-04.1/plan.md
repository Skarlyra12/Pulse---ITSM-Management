# Phase 04.1: Hardening, proposed plan

- Status: **Proposed**, for the owner's G0 (brief) and G1 (plan) decisions
- Date: 2026-12-18. Author: the Architect, from the Phase 04 review records
- Inputs: the [Phase 04 review](../readiness/phase-04-review.md) and owner decision, the
  [technical backlog](../../technical-backlog.md), the [roadmap](../../../roadmap.md),
  ADR-0028 to ADR-0032, the [workflow](../workflow.md), [future phases](../future-phases.md)

Phase 04.1 is the first engineering cycle run entirely under the Personal AI Engineering
Framework v0.1. **Phase 05 does not begin until Phase 04.1 is accepted.** Codex is
deferred: the Claude independent reviewer and security auditor do every review.

## 1. Proposed G0 brief

**Goal.** Correct the two defects review 04 made mandatory before Phase 05 (TB-02, TB-03),
and close four contained hardening items where risk or traceability is highest, with
evidence that each correction fails on the old behaviour and passes on the new.

**Scope.**

| Item | In | Why |
| --- | --- | --- |
| TB-02 tie at the last instant | **Must** | Owner directive. Throughput leaves out, as `undetermined`, every case whose end step records start and complete at the same second; ADR-0028 and ADR-0029 disagree |
| TB-03 echoed activity names | **Must** | Owner directive. ADR-0009 compliance defect on an error that returns client text |
| TB-05 drill-down without a statement timeout | Should | Resource exhaustion on the read surface the public demo exposes without accounts, while rate limits (RB-8) are still open. Discovery's pattern exists; no migration, no contract change |
| TB-07 forged cursor gives a 500 | Should | Untrusted input reaches SQL unbounded. Phase 05's lists will likely page with the same cursor module; fixing it now stops the pattern spreading. Two helpers and one shared range check |
| TB-08 waiting time without its source | Should | A displayed figure whose starting event the UI does not show (ADR-0012, ADR-0032). The data is already in the contract; web only |
| TB-10 failed loads reported as facts | Should | The UI states that no activity ends a case when the list failed, and allows the request ("no fake data in the UI"). Two files |

**Out of scope, kept in the backlog.**

| Item | Why not now |
| --- | --- |
| TB-01 drill-downs | Deferred by the owner; needs new observation lists, event IDs on rework rows (migration) and contract changes |
| TB-04 worker memory at the limit | A measurement campaign at 1,000,000 events on the shared stack, not a contained change. Recommended as the first item of a later brief |
| TB-06 retention and paging | Needs a retention decision (ADR-0030 amendment) and a paged contract |
| TB-09 "top 10" label | Minor and cheap; the owner may swap it into T4 (one file) |
| TB-11 typed configuration | Contract change |
| TB-12 test gaps | Only the tests that touch this phase's changes (T7); the rest stays |
| TB-13 job machinery | Cross-module refactor with regression risk and no user-visible defect |
| TB-14 README wording | Documentation; best closed with the review 04 acceptance records |
| TB-15 threat-model upkeep | T6 updates only the rows this phase changes |
| TB-16 nits | Some need a migration (foreign-key indexes) |

**Non-goals.** No Phase 05 work, no new feature, no new dependency, no migration, no
OpenAPI change, no framework development, no change to the Phase 04 delivery branch, no
other repository, no user or machine settings. Anything else needs a GX gate.

**Exit criteria.** Each with the evidence that proves it:

| # | Criterion | Evidence |
| --- | --- | --- |
| EC-1 | TB-02 corrected as ADR-0038 states | The tie-at-end fixture, written by hand first, fails on the base commit and passes; engine and reference agree in the property test under both resource policies; the seven existing fixtures are byte-identical and pass |
| EC-2 | Result identity follows ADR-0030 | `ALGORITHM_VERSION` 1.1.0; same inputs give a new cache key; a stored 1.0.0 result is still listed and served unchanged (T7) |
| EC-3 | TB-03 corrected | Integration test: 422 `unknown-activity` with a count, and none of the submitted strings in the body; fails on the base commit |
| EC-4 | Each should item corrected | A test per item that fails on the base commit (T3 to T5 reports) and a caught mutant per item (T7) |
| EC-5 | Nothing outside the plan changed | Empty `git diff --stat` for contracts, migrations, lockfiles and notices; one Alembic head |
| EC-6 | Decision records amended | ADR-0038 (Proposed) indexed; threat-model rows true of the code (T6, audited in T8) |
| EC-7 | Delivery gates green on the exact delivered commit | T11's table (section 6) |
| EC-8 | Independent review and security audit done | T8 and T9 reports; every finding triaged (T10) |
| EC-9 | Accepted | The owner's architectural review (G3) and merge (G4); then Phase 05 may start |

**Preconditions.** The framework integration pull request and the review 04 acceptance
pull request are merged into `main`; the phase branch `phase-04.1/hardening` starts from
that `main`. `make agents-check` prints "consistent". No other `phase-NN/...` delivery
branch is open. The kept `ep001-commit-validation` worktree is not touched.

## 2. Design per item

### TB-02: the completeness check follows lifecycle pairing (new ADR-0038)

*Today.* `case_observations` counts the events at a case's last instant and those that
are finished executions of an end activity; if some but not all are, the case is
`undetermined` (`tied_last_events`). A start and its own complete at that instant
therefore always disagree, although ADR-0029 orders a start before its own complete.

*Rule (ADR-0038, Proposed, amends ADR-0028's tie check).* At a case's last instant, a
`start` that ADR-0029 pairs with a `complete` at that same instant cannot be the case's last
event. Every other event at the last instant can be. The case is `complete` when every
event that can be last is a finished execution of an end activity, `open` when none is,
`undetermined` when they disagree; the order of the rules is unchanged.

- *The result's own pairing decides.* Under `disambiguate`, a same-instant start and
  complete by two resources are ambiguous (`resources_differ`), so the case stays
  `undetermined`; under `ignore` they pair. Case status can now differ between resource
  policies; both are already part of the result identity.
- *Unchanged:* the first-instant check (it reads activity names only); events of different
  activities stay unordered; statuses and reasons keep their names.
- *Worked examples* (the tie-at-end fixture, T2): E1 start and complete of the end activity
  at the last instant: `complete` (was `undetermined`); E2 the same, complete written first:
  `complete` (was `undetermined`); E3 plus another activity's complete there:
  `undetermined`; E4 an earlier start, then a complete and a new start at the last instant:
  `undetermined` (the complete closes the earlier start; the new start can be last); E5
  two resources: `undetermined` under `disambiguate`, `complete` under `ignore`; E6 only a
  start at the last instant: `open`; E7 a start activity's start and complete at the first
  instant: `complete`.
- *Alternatives.* The order-only rule (ADR-0029's same-instant order without its pairing)
  claims an order the log does not record when the pairing itself is ambiguous (E4, E5).
  Ignoring every start at the last instant claims that an unpaired start was not last.
  Keeping the limitation is excluded by the owner.
- *Implementation.* Compute executions before case observations and subtract, per case,
  the paired starts whose start and complete are both at the last instant. The reference
  implementation gets its own version from the ADR text, not the engine's code.

*Identity and stored results (ADR-0030).* `ALGORITHM_VERSION` 1.0.0 → **1.1.0** (results can
change); `RESULT_SCHEMA_VERSION` stays 1 (same tables and values); the temporal section of
the normalized configuration names the rule. New requests get new cache keys and new
results. Results of 1.0.0 stay stored and readable as computed, never recomputed or
altered (triggers refuse updates). A 1.0.0 job still live at the upgrade fails with
`algorithm_version_mismatch` and is requested again. T4 shows each result's engine version
in the model's results list so the two can be told apart. **No migration, no contract
change.** **GX-1:** the owner approves ADR-0038 as written before T2 starts, because it
changes an accepted decision and the meaning of new stored results.

### TB-03: the unknown-activity error stops echoing input (ADR-0009, unchanged)

The 422 `urn:pulse:problem:unknown-activity` stays, with its title and its place before
any job exists. The detail gives the count ("2 declared activities are not activities of
this model."); `unknown_activities` goes, and an integer `unknown_activity_count` may replace
it. No submitted string, length or hash in the body or a log. Problem extension members
are not in the OpenAPI schema, so the contract does not change; no web code reads the
member. (Per-entry locations in `errors[]` were rejected: the service sees re-ordered
lists.) No ADR change. GX only if `make contracts` shows a diff.

### TB-05: analytics drill-downs under the provenance statement timeout

The cases, executions and rework lists run under `SET LOCAL statement_timeout` with the
existing `provenance_timeout_ms` (5 s), and a stopped query answers 503
`provenance-timeout`, as discovery's pair queries do. No new setting, problem type, index
or page size. Partial indexes would be a migration (GX) and are not planned. The 503 is
covered by the documented `5XX` problem response, so the contract does not change.

### TB-07: integer cursor keys are range-checked

`decode_cursor` refuses an integer part outside the signed 64-bit range (all lists);
analytics' positions and discovery's ranks refuse values above 2,147,483,647 where the
column is `Integer`. Both answer 400 `invalid-cursor`, never echoing the cursor. The review
called the 500 *probable*: T5 reproduces it first and records what each list returns
today. No contract or ADR change.

### TB-08: each waiting time names its starting execution

The executions table shows, with each waiting time, the earlier execution's activity and
completion time (and resource) from `previous_completion`, already in the contract. The
app has no event page, so no link and no new route.

### TB-10: failed loads are reported as failures

Each failed list (results, end activities, start activities) gets its own message; "No
activity ends a case in this model" appears only when the list loaded and was empty; the
request is disabled with a reason while the end-activity list is unreadable.

### Summary

| Item | ADR | Algorithm version | Contract | Migration | Gate |
| --- | --- | --- | --- | --- | --- |
| TB-02 | New ADR-0038 amends ADR-0028 | 1.1.0 (new results; old ones kept) | No | No | **GX-1** |
| TB-03 | None (complies with ADR-0009) | No | No (verified by `make contracts-check`) | No | GX only on a contract diff |
| TB-05, TB-07 | None | No | No | No (indexes would be GX) | — |
| TB-08, TB-10 | None | No | No | No | Design direction approved at G1 |

## 3. Task graph

```mermaid
flowchart LR
    T1["T1 ADR-0038 (architect)"] --> T2["T2 engine, TB-02 (engineer)"]
    T1 --> T3["T3 error, TB-03 (engineer)"]
    T1 --> T4["T4 web, TB-08 and TB-10 (engineer)"]
    T3 --> T5["T5 timeout and cursors, TB-05 and TB-07 (engineer)"]
    T2 & T3 & T4 & T5 --> T6["T6 threat model (architect)"]
    T2 & T3 & T4 & T5 --> T7["T7 QA (qa-engineer)"]
    T6 & T7 --> T8["T8 security audit"]
    T6 & T7 --> T9["T9 phase-gate review"]
    T8 & T9 --> T10["T10 triage, acceptance report (architect)"]
    T10 --> T11["T11 G2 evidence (qa-engineer)"]
```

| Task | Spec | Owner | Depends on | *May edit* (summary) |
| --- | --- | --- | --- | --- |
| T1 | [t1-adr-0038.md](t1-adr-0038.md) | architect | — | ADR-0038, the ADR index |
| T2 | [t2-engine-tie-at-end.md](t2-engine-tie-at-end.md) | engineer | T1, GX-1 | Five engine files, the engine unit test, the new fixture, the fixtures README |
| T3 | [t3-unknown-activity-error.md](t3-unknown-activity-error.md) | engineer | T1 | Analytics `service.py`, the analytics integration test |
| T4 | [t4-web-traceability.md](t4-web-traceability.md) | engineer | T1 | Three analytics web components, their tests, the analytics e2e spec |
| T5 | [t5-drilldown-bounds.md](t5-drilldown-bounds.md) | engineer | T3 | Analytics `service.py` and `api.py`, discovery `api.py`, `pagination.py`, three test files |
| T6 | [t6-threat-model.md](t6-threat-model.md) | architect | T2–T5 | Named threat-model rows |
| T7 | [t7-qa.md](t7-qa.md) | qa-engineer | T2–T5 | Test files, the e2e spec, an evidence folder here |
| T8 | [t8-security-audit.md](t8-security-audit.md) | security-auditor | T6, T7 | Nothing |
| T9 | [t9-review.md](t9-review.md) | independent-reviewer | T6, T7 | Nothing |
| T10 | [t10-acceptance-report.md](t10-acceptance-report.md) | architect | T8, T9, fix tasks | The acceptance report, backlog statuses |
| T11 | [t11-g2-evidence.md](t11-g2-evidence.md) | qa-engineer | T10 | Nothing |

**Parallel windows.** T2, T3 and T4 after T1 (T2 after GX-1); then T5 alongside T2 and
T4; T6 with T7; T8 with T9. Each window's *May edit* lists are disjoint. T3 and T5 share
`apps/api/src/pulse/modules/analytics/service.py` and
`apps/api/tests/integration/test_analytics.py`, so T5 waits for T3; T7 edits test files of
T2 to T5 only after they are merged. Fix tasks after review take the paths of the task
they fix, with the same rule.

**Serialised artefacts.** The ADR index and the number 0038 belong to T1. No task
regenerates contracts, notices, lockfiles or migrations: T2, T3 and T5 prove an empty diff,
and a needed change stops the task for a GX gate, after which that task owns it. Nobody
regenerates `docs/CODEBASE_MAP.md` in this plan (section 7). The threat model belongs to
T6 and the backlog to T10.

**Integration order.** T1, T3, T2, T4, T5, T7, T6, fix tasks, T10. The coordinator merges
each task branch into the phase branch after `git merge-tree --write-tree --name-only`
exits 0, then re-runs `make lint`, `make typecheck` and the tests; before delivery it
checks against any other open delivery branch the same way.

## 4. Routes

`python3 -I scripts/agent_routing.py <spec>` on each spec (2026-12-18); each spec carries it.

| Task | Tier | Roles the route names | Skills | Who runs the gates |
| --- | --- | --- | --- | --- |
| T1 | high | architect, engineer, independent-reviewer | none | coordinator |
| T2 | high | architect, engineer, independent-reviewer | none | coordinator, then T7 |
| T3 | critical | + security-auditor, qa-engineer | none | qa-engineer (T7) |
| T4 | medium | engineer, independent-reviewer | Unslop (engineer); its checklist (reviewer) | coordinator, then T7 |
| T5 | critical | + security-auditor, qa-engineer | none | qa-engineer (T7) |
| T6 | critical | architect, engineer, independent-reviewer, security-auditor | none | coordinator |
| T7 | high | architect, engineer, independent-reviewer | none | itself |
| T8, T9, T11 | medium | engineer, independent-reviewer (no *May edit*) | none | T7, T11 |
| T10 | medium | engineer, independent-reviewer | none | coordinator, then T11 |

Role sets are met at phase level: the Architect writes T1, T6, T10; T9 reviews every
task's commits; T8 audits T3, T5, T6; QA (T7, T11) runs every gate. Where a route says Codex
is due (ADR-0036), the Claude roles do it. T4's Unslop checkpoint is met by the design
direction in its spec, approved with this plan.

## 5. Orchestration

Commands as in the workflow ("Orca commands, step by step") and future phases; each
`orca orchestration` command runs alone, with plain double-quoted arguments. `<specs>` is
the absolute path of this folder in the phase worktree.

```sh
# 0. Preconditions, in the phase worktree on phase-04.1/hardening (from main)
make agents-check
python3 -I scripts/engineering_rag.py map-status
orca orchestration run-create --environment local --objective "Phase 04.1: Hardening"

# 1. Tasks and their dependencies
orca orchestration task-create --environment local --spec-file <specs>/t1-adr-0038.md
orca orchestration task-create --environment local --spec-file <specs>/t2-engine-tie-at-end.md --deps '["<t1_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t3-unknown-activity-error.md --deps '["<t1_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t4-web-traceability.md --deps '["<t1_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t5-drilldown-bounds.md --deps '["<t3_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t6-threat-model.md --deps '["<t2_id>","<t3_id>","<t4_id>","<t5_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t7-qa.md --deps '["<t2_id>","<t3_id>","<t4_id>","<t5_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t8-security-audit.md --deps '["<t6_id>","<t7_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t9-review.md --deps '["<t6_id>","<t7_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t10-acceptance-report.md --deps '["<t8_id>","<t9_id>"]'
orca orchestration task-create --environment local --spec-file <specs>/t11-g2-evidence.md --deps '["<t10_id>"]'

# 2. Human gates (the owner resolves them in Orca); G1 on T1 holds every task
orca orchestration gate-create --task <t1_id> --question "G1: approve the Phase 04.1 plan: scope, design, task graph?"
orca orchestration gate-create --task <t2_id> --question "GX-1: approve ADR-0038 as written by T1, with algorithm version 1.1.0?"
orca orchestration gate-list --status pending

# 3. Workers, each in a new child worktree from the phase branch, after its dependencies
#    are merged there. Model and effort are the owner's choice per task.
orca orchestration task-list --environment local --ready --brief
orca orchestration worker-start --environment local --task <t1_id> --worktree new-child --name p041-t1-adr --base-branch phase-04.1/hardening --setup skip --agent claude --model <model> --effort <effort> --json
#    the same for t2 to t11, with names p041-t2-engine, p041-t3-error, p041-t4-web,
#    p041-t5-bounds, p041-t6-threats, p041-t7-qa, p041-t8-security, p041-t9-review,
#    p041-t10-report, p041-t11-gates; at most about four at once

# 4. Read-only roles (T8, T9, T11): git status --short in their worktree before accepting
# 5. GX on escalation, and G2 after T11 reports (it records the delivery decision)
orca orchestration gate-create --task <tN_id> --question "GX-n: <the exception and why>"
orca orchestration gate-create --task <t11_id> --question "G2: deliver phase-04.1/hardening at <sha>?"
```

A failed `worker-start` is not rerun (read its `failedStage`). The shared stack starts
and stops only with the owner's approval, never with volumes erased. Fix rounds go to the
owning Dispatch with `send`, or to a new task with the same *May edit* list, then back to
the same reviewer.

## 6. Review, QA and evidence (G2)

**Independent reviewer (T9)** reads the specs, the diff and the records, never the
implementers' reports, and checks: ADR-0038 equals the engine on E1 to E7 and beyond
(several activities, suspensions, overlaps, both resource policies); the reference is
independent of the engine; ADR-0038 agrees with ADR-0028 to ADR-0030; the version and
identity follow ADR-0030; every new test fails on the old behaviour; nothing was weakened;
scope held; every figure still traces to its events.

**Security auditor (T8)** checks echoed input in every analytics and discovery error,
every integer taken from a cursor, the timeout's scope and its 503, RB-6 unaffected, and
each threat-model row against the code.

**QA (T7, then T11)** runs the gates, adds the pipeline, stored-1.0.0 and
`previous_event_id` tests and a mutant per correction (the EP-04 method), and commits its
gate table to an evidence folder here, which T8 and T9 read instead of running tests.

**Gates on the exact delivered commit** (T11). Local evidence is the evidence: GitHub
Actions does not run on this account (EX-1).

| Gate | Command | Notes |
| --- | --- | --- |
| Agent configuration | `python3 -I scripts/check_agent_config.py` | "consistent" |
| Fast gates | `make check` | Run alone, never piped (AER-23); needs `make services` |
| Web build | `npm run build` | |
| End-to-end | `make e2e` | Needs the full stack (`make up`), with the owner's approval |
| Secrets | gitleaks 8.30.1, branch and full history, `--redact` | See the [readiness report](../readiness/README.md) |
| Report hygiene | Search the diff for e-mail addresses, personal paths, account fields, tokens | |

**The acceptance report** (T10) states: scope delivered against this brief, and what was
dropped; each exit criterion with its evidence; the commit graph and merge order; every
finding with its triage; T7's gate table and mutation results; T8's and T9's verdicts; the
routes and how the framework worked (what agents did, what the owner approved, where a
step was adapted); risks and backlog items carried forward; the owner's G3 decisions
(ADR-0038's status, the pointer from ADR-0028, the roadmap entry). T11's final table goes
into the G2 gate and the pull request description, so the delivered commit stays exact.

## 7. Framework steps run for this plan

- `python3 -I scripts/engineering_rag.py map-status` at `f5ab3d6`: status **current**,
  mapped commit `7208f97`, map commit `fb88600`, 0 code files changed since. Specs name map
  sections and tell workers to confirm against the code. T11 reports `map-status` after the
  changes; a Cartographer refresh is then the owner's decision (it edits `CLAUDE.md`).
- `python3 -I scripts/agent_routing.py` on all eleven specs: section 4.
- `python3 -I scripts/check_agent_config.py` with this folder written: "Agent
  configuration: consistent." (exit 0).

## 8. Risks

| Risk | Mitigation |
| --- | --- |
| Case status now depends on the resource policy (E5); readers may not expect it | ADR-0038 says so; the result shows its policy; E5 documents it |
| 1.0.0 and 1.1.0 results of the same policy coexist; the explorer's result picker (`apps/web/src/components/explorer/TimeMeasure.tsx`) labels results by date only | T4 adds the version to the results list; the picker is a proposed new backlog entry |
| The reference copies the engine again, so the property test proves nothing | T2's spec forbids it; T9 checks independence; the fixture is hand-written first |
| The 5 s timeout refuses a legitimate page on a slow machine | Same budget and setting as discovery; a clear 503; measured in T7's e2e run |
| The TB-07 500 does not reproduce | T5 records it; it closes as not reproduced, test kept |
| All reviews are Claude (Codex deferred): less independence | Reviewers start from spec and diff only; mutation checks prove the tests; the owner's G3 review |

## 9. Open questions for the owner

1. **Scope (G0).** Approve TB-05, TB-07, TB-08 and TB-10 as the should set? Swap in TB-09
   (one file in T4), or fold the rest of TB-15 into T6 (documentation only)?
2. **TB-02 rule (GX-1).** Approve the pairing-based rule (conservative; depends on the
   resource policy) over the order-only rule?
3. **Version.** Approve 1.1.0, with 1.0.0 results kept as computed, neither recomputed nor
   flagged beyond the new version column?
4. **TB-03 shape.** Count only, as the review recommends, with `unknown_activity_count`?
5. **Reviews as Orca workers** in their own worktrees (recommended: tracked, at the exact
   commit, verified with `git status`), or as guarded subagents?
6. **Stack windows.** When may `make services` (T2 to T7) and `make up` with `make e2e`
   (T7, T11) run?
7. **Models.** Which model and effort per worker (`--model`, `--effort`)? Suggested: the
   strongest for T2 and T9, the default elsewhere.
