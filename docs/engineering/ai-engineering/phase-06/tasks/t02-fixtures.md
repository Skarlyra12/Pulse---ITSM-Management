Write the hand-calculated conformance fixtures

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
Small models and logs with every expected value worked out by hand from the ADR text are committed test data, before any engine exists.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after the owner approves G1. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0046, ADR-0039, ADR-0014. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, sections 7 and 8: what the fixtures must cover.
2. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, sections 1 and 4: the names of the values.
3. `datasets/synthetic/variant-fixtures/README.md` and one of its folders: how a fixture is laid out and explained.
4. `datasets/synthetic/README.md`.

## May edit
- `datasets/synthetic/`: only the new folder conformance-fixtures, with a README.md and one folder per fixture
- `datasets/synthetic/README.md`: one row for the new folder
- `apps/api/tests/unit/test_analytics_engine.py`: only the expected set of its test over every committed dataset, and only if a fixture has to be listed

## Must not edit
Every other dataset. Product code. Every other test.

**Do not open** any of the four evidence scripts of this phase: `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_corrections.py` and `docs/engineering/ai-engineering/phase-06/evidence/g1_import_bound.py`.

## Constraints
- You do not take T4, T5, T6 or T7 afterwards.
- **By hand.** Every expected value is derived in the fixture's README from a quoted rule of an ADR, step by step. No program computes one, not even a throwaway one.
- One folder per fixture: the model as a document, the events as a CSV with the columns of the committed datasets, and one file of expected values. The README of the folder fixes the names of the expected values; they are those of the data model.
- **A fixture of a refused document** holds the document, the rule that refuses it, and the limit, count and position of the answer.
- **A fixture of a refused document** also covers: a document that breaks two rules, and one that breaks a rule in two places, with the one answer that ADR-0044's order gives; a version written as text and one written as `1.0`; a document nested deeper than twice the depth limit plus one.
- **Expected for a model:** its canonical document as text, one of them with a name that holds a quote, a backslash and a control character; its built states and transitions by ADR-0044's construction, each listed; its states (listed, with one beginning each); and its shortest run.
- **Expected for a log:** every form with its instants, cases, verdict, reason, mark, reachable pairs where it has several admissible orders, cost and canonical alignment; every case with its form; every deviation of every deviating case with its place among all moves and its record numbers; the per-activity counts; the whole numbers of both fitness figures.
- **One log twice, written with another order of its same-instant events:** the same forms, verdicts, costs and alignments, and deviation rows that name other records. ADR-0045 gives such a case under "Events".
- **Expected under a budget:** for at least two fixtures, the outcome at a small budget and at one above it, for each of the four budgets, with the pairs and sizes counted by hand.
- Cover every item of the plan's section 8, first bullet. Keep each fixture small enough to check on paper.
- **The five worked examples of ADR-0045 are fixtures too.** The ITSM model is the document of ADR-0044. The record does not write out the onboarding model; use this one: Sign contract, then Create employee record, then in parallel "Create accounts, then one or more Grant access rights", "Prepare workplace" and "Order equipment, then Deliver equipment", then First working day. If your hand calculation differs from the record's table, stop and report it.
- If the test over every committed dataset reports a case of a new fixture, work out by hand from ADR-0038 whether that is correct before you list it, and show the calculation in the handoff.
- **If a rule gives two answers, stop and report it.** Do not choose.

## Acceptance evidence
- A table in the fixtures' README: which fixture covers which item of the plan's section 8.
- Every expected value has its derivation in words.
- The architect's comparison with the instrument of the G1 package reports no difference, or each difference is settled from the ADR text and recorded.
- `make check` passes.
- The coordinator's secret scan of the branch reports nothing.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- An ADR rule is ambiguous, or two rules disagree.
- A value cannot be worked out by hand.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium; the role of this spec, then the Claude independent-reviewer; Codex not needed; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

**Third round (coordinator, 2026-12-25): fixtures for the size of one expression.** ADR-0044's amendment of 2026-12-25 gives rule 11 a third count. Its fixtures are written by hand, by a worker that has not seen the reader, and committed before the reader is changed (T6, part B). The round adds fixtures of documents only, under this spec's constraints, and may edit nothing but new fixture folders, the fixtures' README and its coverage table. It also must not open `apps/api/src/pulse/modules/conformance/`, the tests of that module, `scripts/benchmark_conformance.py` or the coordinator's working files. Its fixtures cannot pass before the reader is changed, so this round runs no gate: the gate runs in T6's part B on both together, and the whole-branch review (T16) reads both.

Placement: this machine (local), set up on this machine.
