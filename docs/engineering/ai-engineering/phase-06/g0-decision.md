# Phase 06: owner decisions

## G0: conditional go (owner, 2026-12-24)

The owner approved decisions D1 to D14 of the [G0 brief](g0-brief.md) at `c15546c` with the refinements below, and
authorized **G1 planning only**: the ADRs, the implementation plan, the acceptance criteria and the benchmark
budgets. No implementation until G1 is approved.

### Conformance semantics, as the owner states them

| Status | When |
| --- | --- |
| Conforming | **All** admissible event orders fit the model |
| Deviating | **No** admissible event order fits the model |
| Undetermined | Admissible orders give different verdicts, or the evaluation cannot be completed reliably |

- The classifications are mutually exclusive.
- Their counts and denominators are shown explicitly.
- An uncertain case is never silently classified as conforming.
- A genuinely completed case that violates the model is told apart from an incomplete observation and from a
  computational limit.

### The decisions

| # | Decision | Refinement |
| --- | --- | --- |
| D1 | Approved | A declared block model. No Petri net |
| D2 | Approved | Discovered reference models stay outside Phase 06 |
| D3 | Approved | Token-based replay stays outside Phase 06 |
| D4 | Approved | Precision is delivered last. If it materially increases scope or complexity, the G1 package proposes deferring it |
| D5 | Approved | With the semantics above |
| D6 | **Changed** | The brief recommended "conforming, counted as order-sensitive" for a case that fits as written but not in every order. The owner takes the alternative: such a case is **undetermined**. Conforming needs every admissible order to fit |
| D7 | Refined | A case that stops early must be told apart from a completed case that violates the model. The G1 package says how |
| D8 | Approved | Pulse's own JSON, local mode only |
| D9 | Approved | Conformance owns its reference models and depends on Event Log Management only |
| D10 | Approved | Conformance never receives discovery's ORM rows or engine types. TB-29 stays its own task |
| D11 | Approved | Independent ground truth for the deviation fixtures. Not every synthetic change is a violation |
| D12 | Approved | Initial tables and limits; a computational limit gives "undetermined" with its reason, never a verdict |
| D13 | Approved | Demo visitors read prepared models and results |
| D14 | Approved | G1 stays an owner gate. Routine operations need no approval |

### What the changed D6 does to the brief's figures

The brief measured both readings. Under the owner's semantics the 30 clean ITSM cases whose "Register incident" and
"Categorise" share an instant are undetermined, not conforming: 70 of 100 clean ITSM cases conform, 100 of 100 in
order-to-cash and in onboarding ([measurements](evidence/g0-measurements.txt), "clean cases that fit in every
order", clock second). Criterion AC-8 of the brief and its fitness figures change accordingly in the G1 package.

## Release scope: Pulse v1.0 (owner, 2026-12-24)

| Phase | In v1.0 |
| --- | --- |
| 06 Conformance checking | Yes |
| 07 Organizational and SLA intelligence | Yes |
| 08 Scenario simulation | **Deferred to v1.1** |
| 09 Performance, security and accessibility | Yes |
| 10 Deployment, demo and case study | Yes |

Every release blocker and TB-22 stay as they are. Passing remote CI stays a release requirement.

**Checked before deferring Phase 08 (coordinator, 2026-12-24):** no mandatory release criterion depends on it.
The word "simulation" appears in the roadmap (the phase itself, and the *generator's* record of the scenarios in
Phase 04, which is not this module), in ADR-0002 and ADR-0012 (as an example), in the system context diagram, the
module map and the glossary (all as planned). It does not appear in the exit criteria of Phases 09 and 10, in the
[release blockers](../../exceptions-and-release-blockers.md), in the threat model, in ADR-0013 (the demo), in the
dataset strategy or in the README. The three demo scenarios need no simulation module.

**Remote CI, verified (coordinator, 2026-12-24):** the run on `main` at `43b7359` (run 51499856447) started no job.
Four of its five jobs carry the annotation "The job was not started because your account is locked due to
a billing issue", and the fifth, end to end, was skipped. So the failures are still EX-1, not a defect in the workflow
or the code. CI counts as not executed.
