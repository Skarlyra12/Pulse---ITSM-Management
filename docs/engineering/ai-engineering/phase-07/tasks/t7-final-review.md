Review the whole Phase 07 branch once: a security audit and an independent review, side by side

## Role
Two read-only sessions from this one spec. Each reads `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md).
- Session A: security-auditor. Read `.claude/agents/security-auditor.md`. Model: Sonnet, medium effort.
- Session B: independent-reviewer. Read `.claude/agents/independent-reviewer.md`. Model: Opus, high effort.

Neither session sees the other's findings, or any task's handoff report, before its own findings are written.

## Goal
Before G2, every change of the phase has been read once against the records, the specifications and the threat model by a session that wrote none of it, and each finding has a severity and a place.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the commit that passed gate C. The coordinator writes its SHA, the results of gates A to C and the benchmark report into this spec when the task starts.
- **Written by the coordinator on 2026-12-30, at the start of the task.** The commit that passed gate C is `04a61796fafd8f1eda6ea48068d63624417ee8f4`. The head of the branch is one documentation commit after it (this text); review the diff `main...04a6179` and read the documents at the head.
- **Gates A to C:** the [gate table](../evidence/gate-table.md) of T6 holds each run with its commit and result lines. Gate A: `make check` ended 0 on `e307d0f` (3,125 API tests, 571 web tests); `make e2e` on `d7ed82a`, 57 passed. Gate B: `make check` ended 0 on `0928c75` (3,302 API tests, 571 web tests, 21 import contracts); `make migration-rehearsal` from `a3d8f1c6b2e9` to `c9b4e2d7a1f5` ended PASS; merge `54f0bf8`. Gate C: `make check` ended 0 on `c204a4f`, which differs from `04a6179` only under `docs/` (3,316 API tests, 668 web tests, 21 import contracts, lint, format and types clean, contracts and notices unchanged; no sleep of the machine in the window); `make e2e` on `6698f8e`, the same product code, ended 0 with 73 passed, in recorded mode. The first `make e2e` with the new pages, on `37b7476`, ended 1: two faults of the specs and one layout defect, and a browser measurement by the coordinator found a second layout defect; both are corrected in `001e4b3` and `84ca640` (routes of T5 and T6).
- **The owner's first sitting (2026-12-30):** the backup ended PASS; the migration is applied to the shared database (schema `c9b4e2d7a1f5`, 28 datasets and 1,344,069 events before and after); `compose.yaml` holds the eight lines (`cbe87e6`).
- **The benchmark:** the short trial of `scripts/benchmark_organization.py` ended 0 on `cbe87e6` (verdict PASS; a trial judges no target; no failure of execution; no database left behind). **The full run has not been made:** it is the owner's second sitting, with the end-to-end run on a pseudonymised deployment. This task starts before it, which departs from the plan's order (section 1: "gate C and the benchmark report") and is reported at G2: the reviews run no test and judge no measured figure, and the night is not lost. Places in the documents that wait for the measured figures are marked as placeholders; do not report them as findings. A material benchmark result stops for the owner as the plan says.
- **Closing documents:** written before this review, as built, and held by `04a6179` (`docs/security/threat-model.md` boundary B13, `docs/architecture/`, the backlog and the register of release blockers). Session A reads B13 as "the entry drafted for the threat model".
- **For session B by name:** the hand-written JSON reader of an SLA rule document, `apps/api/src/pulse/modules/organization/engine/rule.py`, is new parsing code that takes text from outside; and five readings that T4 made of the specification and reported: `ResourceList` carries `count` and `first_resources`; a boolean narrowing accepts `false`; a detail that does not belong to the verdict is answered 422; an unknown resource number gives no row in the list of resources and 422 `unknown-resource` elsewhere; a failure text carries the number of its limit.

## Context sources
Governed by: ADR-0047, ADR-0048, ADR-0049, ADR-0050, and ADR-0009, ADR-0012, ADR-0013.

1. `docs/engineering/ai-engineering/phase-07/design-package.md`, `data-and-api.md`, `interface.md`, `budgets.md`, `plan.md` and the seven specs.
2. The diff of the branch against `main`.
3. `docs/security/threat-model.md`; `docs/engineering/exceptions-and-release-blockers.md`; `docs/engineering/technical-backlog.md`.
4. The gate table of T6.

## May edit
Nothing. Each session writes its report as its handoff.

## Must not edit
Everything.

## Constraints
**Session A, the security audit**
- The new surface: the import of a rule document (each refusal, the body limit, what an answer and a log line hold), the two requests for work, the deletion, the thirteen reads with their parameters and cursors, the bound of an answer in bytes, the limits on resources and pairs.
- **Pseudonymisation:** every place where a resource name can leave the system with the setting on, beyond the walk of the tests: addresses, cursors, errors, job texts, log lines, the order of a list, a number that follows a name. The key: that only the API process reads it and only the `api` service is given it, that it is never logged or sent, what happens without it, and how the tests build theirs. Whether the notice on the pages, the comment beside the setting and the entry drafted for the threat model say what the package's section 4 and ADR-0048 list as not protected, and what the walk of the tests does not show.
- The changed serialisation of `event_logs`, `discovery` and `analytics`: that the default mode changes nothing.
- The open items that the package's section 6 says are not made worse: check each one.

**Session B, the independent review**
- Each rule of ADR-0047 and ADR-0049 against the code that implements it and the test that pins it; each total against its invariant; each number of a page against its list.
- Each departure from the data model, the interface specification and the specs.
- What the lean plan did not check: a product diff that no gate distinguished, a state that no test reached, a break that was not tried.
- The sentences of the pages: whether any implies an order, a transfer, a cause or a judgement that the record does not support.

**The owner's seven guardrails** ([record](../g1-decision.md)), each checked by the session it falls to, against the code, the pages and the tests, with the place where it is kept or broken:
- Session A: pseudonymisation is nowhere called anonymisation (AC-21); the key is never logged, committed or written into a fixture, a recorded answer, a report or the benchmark's output, its line in `compose.yaml` has no default and belongs to the `api` service alone, and the example file holds an empty value (AC-22); the data of the demonstration stay synthetic (AC-23): every data file in the diff of the phase lies under `datasets/synthetic/` or in the folder of recorded answers, is written by hand, generated by the committed generator or an answer about a committed synthetic file, and holds no name, case ID or value of a real system; each handoff carries its line on it.
- Session B: no count of a resource is presented as productivity, utilisation or individual performance, and no table reads as a ranking by merit; a return is nowhere presented as rework or inefficiency (AC-20); no figure of handovers and no SLA figure stands without its uncertainty; a case of unknown SLA applicability is in no denominator and is reported on its own (AC-2).

**Both**
- Run no test suite. A claim about behaviour is supported by a file and a line, or marked as inferred.
- Severity for each finding: blocker, major, minor or nit, with the file, the line and what would settle it.

## Acceptance evidence
Two review reports in the format of `docs/engineering/ai-engineering/templates/review-report.md`, each with a verdict. `git status --short` in each workspace is empty afterwards.

## Deliverable
The two reports. The architect triages every finding as fixed, rejected with a reason, or deferred with an owner; one fix round follows, and a second one only for a blocker.

## Escalate when
- A finding would change a record, a limit, a table or the scope of the phase.
- The branch holds a change that no spec of this phase covers.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-30: tier critical (declared critical; governed by architecture decisions; no *May edit* paths, as a read-only task has none); retrieval for review; no skill. The router names Codex as due; Codex is not used (owner, design gate), and the reviewer is the Claude independent-reviewer, a new session that wrote and reviewed nothing of this phase. The two sessions are subagents of the coordinator's session, read-only, started side by side on `04a6179`: the security audit on Sonnet at medium effort, the independent review on Opus at high effort, as the plan sets. Verification: the gates were run by T6 and the coordinator and are in the Base section; the reviewers run nothing.

Placement: this machine (local), set up on this machine.
