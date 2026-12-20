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
