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

Placement: this machine (local), set up on this machine.
