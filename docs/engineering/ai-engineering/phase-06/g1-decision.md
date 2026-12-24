# Phase 06: the owner's G1 decision

## G1: approved (owner, 2026-12-24)

The owner approved the [G1 package](plan.md) at `fd66dac`: **all thirteen decisions G1-1 to G1-13 as recommended**
(plan, section 15), with the clarifications below, and authorized the implementation of all 19 tasks. The next owner
gate is G2.

### The thirteen decisions

| # | Decided |
| --- | --- |
| G1-1 | ADR-0044, ADR-0045 and ADR-0046 are approved as the basis for implementation. Their status line stays *Proposed* until the owner accepts them at the end of the phase, as the decision says |
| G1-2 | Seven tables, two migrations, sixteen API operations, eleven settings, the threat-model section as built. The stored unit is the form |
| G1-3 | A case that may only be incomplete is **deviating with the mark** `may_be_incomplete` |
| G1-4 | Deviations and cost are the least over every admissible order |
| G1-5 | A case without a completed activity is not assessed |
| G1-6 | **Precision is deferred beyond v1.0**, registered as TB-30 in the [technical backlog](../../technical-backlog.md). Discovered models stay in no roadmap phase |
| G1-7 | The limits, budgets and targets of the [budgets](budgets.md) as initial values, and "material" as the plan's section 9 defines it |
| G1-8 | The reworded roadmap section and exit criterion, dataset strategy, glossary and module map |
| G1-9 | The ground truth of the plan's section 5 |
| G1-10 | The interface specification |
| G1-11 | Opus with high effort for T7 and T16, Sonnet otherwise |
| G1-12 | The five kinds of prompt of the plan's section 10, within their stated scope and subject to the existing permission gates |
| G1-13 | Noted: the ITSM scenario shows 30 undetermined cases in 100 |

Phase 08 stays deferred to v1.1 ([G0 record](g0-decision.md)).

### The owner's clarifications, and where each one is kept

| Clarification | Where the package keeps it | Added on approval |
| --- | --- | --- |
| Three mutually exclusive verdicts: conforming, deviating, undetermined | ADR-0045, the verdict table; the check constraint of the `verdict` column | Nothing |
| A potentially incomplete observation is marked explicitly. A deviating observed trace is not proof of a confirmed violation of the real process | The mark `may_be_incomplete` and its two sentences; the words "error" and "violation" are never used for a case ([interface](interface.md), section 3) | One sentence on the result page and the case page, under the verdicts: what a verdict is about (interface, section 3, "What a verdict says") |
| All counts, denominators and uncertainty are displayed | The counts paragraph of the interface; AC-5, AC-11 | Nothing |
| The assessed conformance rate is told apart from the possible range over all assessed and undetermined cases | ADR-0045, "Fitness": case fitness over the decided cases, and the range from *C* of *S* to *C* + *U* of *S*; the two sentences of the interface | The interface now names the two apart: "decided cases" for the rate, "possible range" for the other, never one number for both |
| A least-cost explanation must not imply that an unrecorded order occurred | ADR-0045: "a deviation is a convention where the cost is a fact"; one list item per instant | One sentence under every alignment of a form with same-instant steps (interface, "One form"); AC-11 asserts it |
| A computational limit never gives a fabricated verdict or a falsely optimal explanation | ADR-0046: a check over its budget is `undetermined` with the reason `limit`; an alignment over its budget is not stored at all, and its form is "not listed"; AC-6 | Nothing: the invariant "a form has a cost and an alignment exactly when it is deviating and was aligned" (ADR-0046) fails the job when it is broken, and T7 tests it |

### Execution, as the owner set it

- All 19 tasks, with the existing framework. The framework stays frozen: no Codex, no paid API, no GhostShift work,
  no permission or sandbox change.
- **The independent fixtures and the ground truth come before the engine** (T2, T3, T4 before T7 is handed over).
- Model import limits and pathological cases are validated, ambiguous simultaneous events among them (T2, T6, T8,
  T11).
- **Migrations are rehearsed in isolation before they reach the shared development database**
  (`make migration-rehearsal` in T9 and T10a, then one `make up`). Verified backups and existing data are kept: the
  coordinator takes and proves a backup of the local database before that `make up`, as in Phase 05.
- Routine stack operations use the FM-01 commands. The protected operations of G1-12 are authorized within their
  scope and still ask through the existing permission gates.
- No further architectural approval is requested unless there is a material deviation, a failed acceptance
  criterion or a genuine blocker.
- The approved product scope is not expanded.
- One consolidated G2 report, with evidence, remaining risks and publication readiness.
- No push and no merge without the owner's authorization.
