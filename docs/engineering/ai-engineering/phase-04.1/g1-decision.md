# Phase 04.1: the owner's G1 decision

- Decision: **G1 approved** by the owner, 2026-12-18, in writing, after the acceptance pull
  request (#12, merged as `f31b7d3`) put the [plan](plan.md) on `main`.
- Recorded by the coordinator on `phase-04.1/hardening`. Every task spec is dispatched with
  the directions below that apply to it.

## Scope

- Mandatory: TB-02 and TB-03.
- Approved additional items: TB-05, TB-07, TB-08 and TB-10.
- TB-09, TB-14 and every other backlog item stay in the
  [technical backlog](../../technical-backlog.md).

## Technical direction

- **TB-02:** the pairing-based rule, subject to ADR-0038's approval at GX-1, before any
  change to the analytics engine. ADR-0038 documents explicitly:
  - ambiguous pairing;
  - the resource policy;
  - simultaneous events at the last instant, of one activity and of several;
  - deterministic behaviour: the same events give the same status whatever their source
    record order.
- **Version:** `ALGORITHM_VERSION` 1.1.0. Results of 1.0.0 stay as originally computed.
- **TB-03:** the error stays HTTP 422 and exposes only `unknown_activity_count`. Contract
  compatibility is verified, and no unknown activity name appears in an error message, a
  response or a log.
- **TB-05:** reuses the existing database timeout policy.
- **TB-07:** reproduced before it is corrected.
- **Regression tests:** every correction has tests that fail against the original
  behaviour.

## Execution

- **Orchestration:** Orca orchestration with the adaptive routing policy (`agent_routing.py`
  routes in each spec).
- **Models:** the strongest subscription model for T2 and T9, the default elsewhere. That
  is `opus` (Opus 5.5, the strongest model confirmed available on the existing subscription)
  at high effort, and `sonnet` at medium effort elsewhere.
- **Knowledge:** the codebase map (Cartographer) for navigation, explicit ADR references
  for architectural context. Experimental retrieval and embeddings stay disabled.
- **Unslop** only where UI or UX changes warrant it (T4).
- **No Codex and no paid APIs.**

## Infrastructure

- PostgreSQL and Redis may stay running during T2 to T7.
- `make up` and `make e2e` are authorized for T7 and T11. Only the containers that run
  started are stopped afterwards.

## Governance

- **Autonomy:** routine engineering is autonomous within the existing permissions. GX-1 is
  presented to the owner before T2 starts.
- **Delivery:** G2 is one consolidated report.
- **Never:** pushing or merging, starting Phase 05, touching GhostShift, framework
  development, or machine-level settings.

## Adaptations of the plan, and why

| Plan | Adaptation | Reason |
| --- | --- | --- |
| G1 as an Orca gate on T1 | Recorded here from the owner's written decision; no Orca gate | The owner already decided it; a gate would ask for the same approval twice |
| T8 and T9 as Orca workers | Claude subagents with the role's read-only tools and guard hook | The owner required verified read-only reviewers. An Orca worker is a full session, and the coordinator's sandbox cannot run `git status` in its worktree; a subagent keeps the guard (workflow, "Claude reviews run as subagents") |
| `make up` and `make e2e` inside T7 and T11 | Run by the coordinator on the commit under test; T7's worker writes the tests and runs `make check` | The stack commands are owner-approved for the coordinator's session; inside a worker they would stop for approval |
| T11 as a QA worker | Run by the coordinator | It edits nothing; the verified gitleaks 8.30.1 copy is in the coordinator's worktree; the stack runs there (future phases: "the QA engineer, or the coordinator, runs the gates") |

## GX-1: ADR-0038 approved (owner, 2026-12-20)

The owner approved ADR-0038 as proposed, in writing. The approval covers:

- the pairing-based completeness rule;
- `ALGORITHM_VERSION` 1.1.0;
- preservation of existing 1.0.0 results;
- conservative handling of ambiguous lifecycle pairings;
- the existing resource matching policies;
- no database migration or API contract change.

The Orca gate on T2 (`gate_de4c35d46cd9`) records the decision; the owner resolves it.

**Mandatory verification** (binding for the tasks named):

| Requirement | Where |
| --- | --- |
| E1 to E7 covered under both resource policies | T2 (fixture), T9 |
| Regression failures demonstrated before the implementation | T2, re-run by the coordinator |
| Deterministic behaviour under shuffled event order within an instant | T2 (property test), T9 |
| Ambiguous and unmatched starts remain candidates | T2 (fixture and property test), T9 |
| The reference implementation is independent of the engine | T2, T9 |
| Versioned cache keys, and stored 1.0.0 results still served | T2 (cache key), T7 (stored 1.0.0 result) |
| Changes to case eligibility fully explained; unrelated analytics unchanged | T2 (per-dataset count of changed statuses; unchanged fixtures and ground truth), T7, T9 |
| The largest valid 32-bit cursor position is accepted; a negative longest-first cursor is refused | T7 |
| The scheduled regression and end-to-end gates | T7, T11 |
| T5's optional `timeout_ms` reviewed; every applicable API path enforces the timeout | T9 |
| ADR-0038's implementation and the reference's independence reviewed | T9 |

**Models:** Opus at high effort for T2 and T9; the existing routing for every other task.

### GX-1 recorded in Orca by the coordinator: a one-time exception (2026-12-20)

**The exception.** Project rule 2 says agents never resolve an Orca decision gate. The
owner authorized, in writing, a one-time administrative exception to it.

- **Scope:** recording the owner's existing written approval of ADR-0038 in Orca, and
  nothing else.
  - Run: `run_dbab6ba98de7`.
  - Gate: `gate_de4c35d46cd9`.
  - Decision: APPROVED.
- **Not covered:** any architectural decision by an agent, and every future gate
  resolution. Every other governance rule is unchanged.

**What ran.** One command, from the coordinator session the Run is bound to, with no
permission change and no workaround:

```sh
orca orchestration gate-resolve --id gate_de4c35d46cd9 --resolution "Approved by the owner in writing on 2026-12-20: ADR-0038 as proposed (GX-1)" --json
```

The result was `"ok": true` with status `resolved`. `gate-list` then showed the
resolution text and `resolved_at` 2026-12-20 05:43:15, and T2 changed from `blocked` to
`ready`.

**The Orca limitation that made the exception necessary.**

- **No way in from outside the Run.** `gate-resolve` has no `--run` option. It resolves
  in the caller's own bound Run, and `--from` defaults to the current chat or the terminal
  handle (`gate-list`: "gates are scoped to the caller"). This Run is bound to the
  coordinator's chat, so the owner's commands failed:
  - in a terminal outside Orca with "command not found", because Orca puts its CLI on the
    path only in its own terminals;
  - in an Orca terminal with `run_required`.
- **The only other CLI routes take over the Run or impersonate the coordinator.** The
  owner excluded both:
  - `run-use`, which "binds the selected Run to you and unbinds you from every other Run
    you coordinate", which is a coordinator takeover;
  - `--from` with the coordinator's handle, which is impersonation.
- **The guide doesn't cover it.** The installed orchestration guide
  (`orca skills get orchestration --full`) describes gates only from the coordinator's
  side.

**Framework gap, for a later decision (not addressed in this phase).** The workflow
assumes the owner resolves gates. With a Run bound to a coordinator chat, the owner has no
documented way to do so from the CLI. Options for a future owner decision:

- a documented app-side gate control, if Orca provides one;
- an owner-approved, per-gate exception, as here;
- recording owner gates outside Orca, as G1 was.

## G2: conditional go (owner, 2026-12-21)

The owner reviewed the G2 report on `15f5237` and decided **conditional go; publication is
not yet authorized**.

**Decision 1, ADR-0038 (finding R-2): option C is approved.** When lifecycle pairing depends
on an unrecorded same-instant event order, the case status stays `undetermined`, whatever the
input order. The requirements:

- algorithm version 1.1.0 is kept, and ADR-0038 is amended;
- ADR-0029 is not redesigned;
- regression tests cover the ambiguity, every relevant event permutation and both resource
  matching policies;
- valid, unambiguous pairing behaves as before;
- the reference implementation stays independent;
- T9 reviews the result again.

**Decision 2, TB-08: the web-only implementation is accepted as partial delivery.** The missing
activity stays in TB-21, the API contract does not change, and the documentation states the
limitation.

**Additional compatibility verification.** A synthetic result is generated with the actual
1.0.0 implementation, on isolated test data, and the new implementation must serve it without
changing or recomputing it. No existing user database is modified.

**Final validation:** `make check`, the production build, the complete end-to-end suite, the
relevant mutation and regression tests, final independent review approval, the secret scans
with their coverage limits stated, documentation that matches the behaviour, and the remaining
backlog items preserved. Competing test suites never run against the same database at once.

**Unchanged:** the framework and the permissions, no Codex, no experimental retrieval, no paid
API, no autonomous push or merge, and no Phase 05.

### The rule behind option C, as the coordinator checked it

A start at the case's last instant leaves the candidates only when **every** order of the
events of that instant pairs it with a complete of that same instant. If some orders do and
others do not, it stays a candidate. Before any change, the coordinator compared a closed form
of this rule with brute force over every order, using the committed reference pairing: 15,750
combinations of earlier open starts, starts and completes with up to three resources or none,
under both policies, with no mismatch. The status depended on the order in 660 of them, all
under `disambiguate`, including combinations where a complete names no resource.

## G2: evidence accepted (owner, 2026-12-21)

The owner accepted the revised G2 evidence on `beafa96` and authorized a `.gitleaksignore` for
exactly the six verified `cache_key` false positives: commit-specific fingerprints, each with
its reason and synthetic origin, no rule change, no wildcard, directory or general exception,
the existing history kept, in its own commit (`4c66973`).

Publication stays with the owner: no agent pushes or merges. TB-17 to TB-21 and every remaining
risk are kept. Temporary databases and worktrees are not deleted. The codebase map is
refreshed before Phase 05, which does not start here.

## G3: accepted (owner, 2026-12-21)

The owner approved G2, merged pull request #13 (`4b3b55c`) and asked for the closure of the
phase: ADR-0038 accepted and referenced from ADR-0028, the roadmap and the backlog updated, the
codebase map refreshed, and the evidence, risks, compatibility limits and temporary resources
recorded in the [closure report](closure-report.md). Unverified resources are not deleted, the
framework does not change, and Phase 05 is not implemented.
