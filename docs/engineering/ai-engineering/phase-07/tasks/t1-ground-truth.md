Write the hand-calculated fixtures and expectations for the organisational analysis and for SLA rules

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
Before any engine code exists, two folders of small event logs and rule documents hold, for every value that the engines will compute, the expected value and the reasoning behind it in words, worked out by hand from the records.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the head your worktree starts from, after G1 is recorded. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0047, ADR-0049, ADR-0039, ADR-0045, ADR-0014. Read each whole.

1. `docs/engineering/ai-engineering/phase-07/plan.md`, section 3: the list of fixtures. It is the least; add one where a rule of a record has no fixture.
2. `docs/engineering/ai-engineering/phase-07/data-and-api.md`, section 1: the names of the totals and of the columns, which your expected files use.
3. `datasets/synthetic/itsm-tiny/` and its README; `datasets/synthetic/variant-fixtures/` and `datasets/synthetic/conformance-fixtures/` with their READMEs: the form of a fixture.

Do not open `docs/engineering/ai-engineering/phase-07/evidence/`.

## May edit
- `datasets/synthetic/`: only two new folders, one of fixtures for the organisational analysis and one for SLA rules, each with a README
- `datasets/synthetic/README.md`: two rows for them

## Must not edit
`datasets/synthetic/itsm-tiny/` and every other existing folder; anything under `apps/`, `packages/`, `scripts/`, `tests/`.

## Constraints
- **By hand.** No program computes an expected value. Each `expected.json` has, beside every value, a member that says in words why: which records, which instants, which rule of the record.
- **Every case, every pair.** For the organisational fixtures: per case its steps, its events that are not steps, its places with their resource and whether each place is recorded, the class of every neighbouring pair, each handover with its two records, the resources of the case, and its return class with the resources it returns to or may return to; per log the totals, the cases that hold a pair of each class, the two bounds of the handovers, the resources with their numbers, steps, cases and the handovers each gives and receives, and every pair of resources with its handovers each way and its common cases.
- **Every verdict.** For the SLA fixtures: per rule and case the verdict, the detail, the start record, the end record or the last record, the elapsed microseconds, and the two flags; per rule the totals, with the four groups of ADR-0049 (no start, does not apply, applicability not recorded, applies) written out and adding up to the cases, and the changed cases on each side.
- **`itsm-tiny` is not changed.** Its expectations go into the new folders and name the committed file. Its three rules are the three that ADR-0049 names.
- **Rule documents:** at least one accepted document at each limit of ADR-0049, and for each refusal rule a document at one above its limit or with the one fault, with the expected rule, limit, count and position. Limits that depend on a setting are written for the default values.
- **Events are CSV** with the columns of `itsm-tiny`, **except the fixtures for typed values, which are JSON** in the format that the import reads (`datasets/synthetic/itsm-tiny/events.json` shows it): a CSV file records every value as text, so a number, a boolean, a list or an object as the value of an attribute can only be written in JSON. Their expectations say, for each value, the text form that ADR-0049 gives it and why.
- Names are fictional team names; no person's name, real or invented.
- A fixture that you cannot decide from the record's text is a finding: stop and report it in terms of the record.

## Acceptance evidence
- Every fixture of the plan's section 3 exists, and the README of each folder lists its fixtures with the rule each one pins.
- Each of these occurs at least twice. No committed log shows the first four: a possible return, a verdict that depends on an order, a start that is not unique, an attribute that changes (once on each side). Only the noisy logs show the other three: a neighbouring pair whose order is not recorded, a breach without a recorded end, an open case.
- The expectations for `itsm-tiny` hold the four counts of its 20 neighbouring pairs with the cases of each, its handovers with their records, and the verdict of each of its 4 cases under the three rules of ADR-0049, of which two give a breach.
- Every `expected.json` and every rule document that is meant to be JSON parses.
- The handoff states that the evidence folder of the package was not opened.

## Tests you run
`python3 -I -m json.tool` on each JSON file that you wrote, one file a call. Nothing else: there is no code to test yet.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The report lists each fixture with the rule it pins, and every place where the text of a record had to be read twice.

## Escalate when
- The text of ADR-0047 or ADR-0049 allows two values for a fixture.
- A rule of a record cannot be shown by a log of at most 20 events.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-29: tier critical (declared critical; governed by architecture decisions); no skill; retrieval off (this spec names its ADRs). The router names a review per task and Codex as due; by the plan that the owner approved at the design gate, the coordinator reads the diff at the merge, the architect compares the expectations with the measurement script, and the review of the branch is T7's. Codex is not used (owner, design gate).

Placement: this machine (local), set up on this machine.
