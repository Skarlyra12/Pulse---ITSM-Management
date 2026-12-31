Build the two pure engines of the organization module and the reader of an SLA rule document

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort. Not the session of T1 or T6.

## Goal
`pulse.modules.organization.engine` computes, from a frame of events, the organisational analysis of ADR-0047 and, from a frame of events and a rule, the SLA evaluation of ADR-0049; it reads and refuses a rule document; and it checks its own results. It agrees with every hand-written fixture of T1.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the head your worktree starts from, after T1 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0047, ADR-0049, ADR-0050, ADR-0039, ADR-0045, ADR-0012, ADR-0014, ADR-0028. Read each whole.

1. `docs/engineering/ai-engineering/phase-07/tasks/README.md`: the fixed interface of the engines.
2. `docs/engineering/ai-engineering/phase-07/data-and-api.md`, sections 1 and 3: the rows and totals that the frames hold, and what the checksum covers.
3. The two fixture folders of T1 under `datasets/synthetic/`, with their READMEs.
4. `apps/api/src/pulse/modules/conformance/engine/`: `forms.py` (steps and instants from a frame), `model.py` (a strict reader of a JSON document with positions cut to the format's own members), `canonical.py`, `invariants.py`, `result.py`: the patterns.

Do not open `docs/engineering/ai-engineering/phase-07/evidence/p07_measurements.py`.

## May edit
- `apps/api/src/pulse/modules/`: only a new folder organization with `__init__.py` and an `engine` package
- `apps/api/tests/unit/`: only new files, test_organization_network.py, test_sla_rule.py and test_sla_evaluation.py

## Must not edit
`apps/api/pyproject.toml` (T4 adds the import contracts), every other module, the fixtures of T1.

## Constraints
- **Pure:** Polars and the standard library only. No database, HTTP, queue, settings object or other module. Say so in the handoff; the contract that enforces it comes with T4.
- **No order that the log does not record.** No result may depend on the source position of same-instant steps, but for the records that a handover or a verdict names; a test rewrites the order inside every instant and compares.
- **The rule, not the search.** Classes, returns and verdicts come from the rules of the records, which need no order. Do not enumerate orders.
- **Limits before work:** the resources, the pairs and the pairs summed over the cases are counted before a pair or a row is built, and passing one raises its error with nothing kept.
- **The reader of a rule** refuses by the eleven rules of ADR-0049, in their order, with the first failure in document order, and its answer never holds a submitted value. Its position is a JSON Pointer cut to the format's own members. **`RuleRefused` always carries `rule`, `limit`, `count` and `position`, each `None` where the rule has none,** exactly as the table of ADR-0049, "Made exact after the design gate", states rule by rule: a `values` list without a value is `wrong_shape` at the list; the limit of `invalid_name` is that of the kind of name at the position and is given for every way the rule fails; `too_many_conditions` has a count and no position; `too_many_values` has a count and the condition as its position; `duplicate_condition` points to the later of the two equal texts; `invalid_limit` has its limit and `/within_seconds`, and never a count; `same_activity` has none of the three. Document order is the order in which the values at the reported positions begin in the text.
- **The evaluation receives text.** Each condition's column holds the text form of the value, or null, and a second column says whether the event records the attribute; a recorded attribute without a text is another value. Turning a number or a boolean of a file into text is not the engine's work and is not tested here (AC-19 is T4's). T1's JSON fixtures are therefore read by your tests only through their expected text forms.
- **Four groups, never mixed:** no start; does not apply; applicability not recorded (`undetermined` for the attribute); applies (met, breached, open, undetermined for an order). They add up to the cases, the applicable cases are the fourth group only, and the changed cases are counted on each side. A case changes when an event at a later instant than the start records for an attribute of a condition a text that is not among the start's values, **or records it without a text** (a list or an object in the file); an event that does not record the attribute is no change (ADR-0049, "Made exact after the design gate").
- **Totals for every figure:** for each class of pairs the cases that hold one; the cases with events that are not steps and each case's count of them; per resource the handovers it gives and receives.
- **Numbers of resources** are those of ADR-0047: first appearance by case and time, a tie by name in UTF-8 byte order.
- **Checksums** by the method of ADR-0040, over what the data model's section 3 lists. Pin one of each on `itsm-tiny`.
- **Invariants:** every identity that ADR-0047 and ADR-0049 state as a sum, and that the names of a result are distinct. Each one is shown to catch the corruption it guards.
- `progress` is called as the tasks README says.
- Deterministic: no result depends on the hash seed or on the order of the input rows.

## Acceptance evidence
- AC-1 and AC-2 at the engine: every fixture of T1, value for value, read from its `expected.json`.
- AC-8 at the engine: each limit at and above its value; each refusal rule with its answer.
- The rewritten-order test; the two pinned checksums; one corruption per invariant.
- `itsm-tiny`: 5 handovers, 7 pairs with the same resource, 8 with a resource not recorded, 0 with an order not recorded.

## Tests you run
- **`make check`, once, alone, before the handoff,** in a turn that the coordinator gives (run 2 of the plan's section 5). Report its result lines and the commit. No further run unless this one fails.
- Nothing through `uv run` starts in your sandbox, so you cannot run your three test files, the lint or the type check while you write. Lint, type and test failures first show in that run; if it fails, fix and ask for another turn. Work so that the one run is likely to pass: small functions, each fixture read by a test that names it, your own diff read for unused names and missing types before you ask.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The report states that the measurement script was not opened, and lists every place where a record's text had to be read twice.

## Escalate when
- A fixture and a record disagree, or a record allows two values. Do not change either; describe the case in terms of the record.
- The fixed interface cannot hold what the data model needs.
- A limit cannot be checked before the work it bounds.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-29: tier critical (declared critical; product code; governed by architecture decisions); no skill; retrieval off (this spec names its ADRs). The router names a review per task and Codex as due; by the plan that the owner approved at the design gate, the engine is accepted against the reference in stage A of T6, the coordinator reads the diff at the merge, and the review of the branch is T7's. Codex is not used (owner, design gate).

Placement: this machine (local), set up on this machine.
