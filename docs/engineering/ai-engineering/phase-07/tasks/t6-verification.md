Verify the organization module against a reference, through the API and the pages, and prepare its benchmark

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort. The session of T1; never the session of T3.

## Goal
Stage A: an independent reference, written from the records alone, decides whether the engines are accepted. Stage B: every number is reconciled from the API and the pages to its rows, a few deliberate breaks are shown to be caught, the benchmark script is ready for the owner's window, and the gate table of the phase is filled.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit, stage A: the head your worktree starts from, with T3 merged into it by the coordinator; this is before gate A, on purpose, because accepting the engine is what stage A is for. Stage B: the commit that passed gate B. **The last part of stage B,** your edits to the two specs of T5: the merge commit of T5 on the phase branch, which the coordinator merges into your branch; until then you do not open a file of T5's. Record each with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0047, ADR-0049, ADR-0048, ADR-0050, ADR-0045, ADR-0012. Read each whole.

1. `docs/engineering/ai-engineering/phase-07/plan.md`, sections 2, 3 and 8.
2. `docs/engineering/ai-engineering/phase-07/budgets.md`, sections 3 to 5: what the benchmark measures and how it is judged.
3. `apps/api/tests/unit/conformance_reference.py` and `test_conformance_reference.py`: the form of a reference in the standard library and of its tests. `scripts/benchmark_conformance.py`: the form of a benchmark script, and what its first run got wrong.
4. Your own fixtures of T1.

Stage A: do not open the engine package of the new module before your reference is committed.

## May edit
- `apps/api/tests/unit/`: only new files, organization_reference.py and its tests
- `apps/api/tests/integration/`: only new files, test_organization_reconciliation.py and a test of the benchmark script; and in the test of T2 that walks every `GET` operation, test_resource_names.py, assertions only
- `tests/e2e/specs/`: a new file for resource names; and, in the last part of stage B only, the two specs of T5 (tests only), after T5 is merged. On those two files the order is T5, then you
- `scripts/`: only a new file, benchmark_organization.py
- `docs/engineering/ai-engineering/phase-07/evidence/`: only a new file, the gate table

## Must not edit
Anything under `apps/api/src/` and `apps/web/src/` that is not a test; the fixtures once the engine has run against them, without the architect's word; `scripts/stack/`, the `Makefile`.

## Constraints
**Stage A**
- **The reference tries every admissible order, one by one,** in the standard library: the resource at each place in each order, the classes of the neighbouring pairs that are the same in every order, the least and the most handovers, a return per resource in every order and in some, and the verdict of a rule in each order. It has no limits and shares no code with the engine.
- **Checks:** every fixture against the reference and against the engine; random small logs with fixed seeds, with shared instants, missing resources and repeated activities; the three clean committed logs against the counts of the budgets' section 1.
- **A disagreement is a finding, not something to fix on your side.** Describe it in terms of the record.

**Stage B**
- **Reconciliation through the API:** every figure against its list, by length or by the sum of its rows as the data model's section 4 says; every list against the events it names; the four groups of an evaluation against the cases; on `itsm-tiny`, the three clean logs and two fixtures with shared instants. The rewritten-order half of AC-6.
- **The resource spec** visits every page that shows a resource, reads from `GET /api/v1/presentation` which mode the deployment is in, and asserts that mode: recorded names and no notice, or codes, the notice with its three sentences and none of the known synthetic names. It is the only spec that knows those names as literals.
- **The specs of T5, once merged:** check that neither asserts a resource by a literal name, so that the whole suite can run on a pseudonymised deployment; add the checks of AC-7 and AC-16 that they miss. A fault of the pages goes back to T5; you edit tests only.
- **Deliberate breaks,** by hand, never committed, six in all. Four in the engine and the API, one `make test` each: "recorded place" read as "any place"; a step without a resource skipped; "within" read as "less than"; the label taken from the name with the setting on. Two in the pages, shown by `make test-web`: the notice left out on a pseudonymised deployment; the sentence on least numbers left out when pairs have no recorded order. Each has to be caught by a test that you name.
- **The benchmark script** measures what the budgets' section 3 lists, generates its logs with the committed generator, runs each attempt in a process of its own on a throwaway database, drops and lists those databases, and prints no line that the secret scan reads as a secret. **Its integration test runs its smallest section against the test database,** so that the owner's window does not start with a script that has never met a database. It adds no make target and no stack script.
- **The gate table:** one row per criterion of the plan's section 2, with the test, the command, the commit and the result; a criterion that did not run says so.

## Acceptance evidence
- Stage A: AC-4 and AC-5; the handoff states that the engine was not opened before the reference was committed.
- Stage B: AC-3 (the walk in both modes, and the resource spec), AC-6, AC-7, AC-16 with T5's specs, each deliberate break with the name of the test that caught it, the script's own test, and the commands for the owner's window.

## Tests you run
- **The whole `make check`, once at the end of each stage, alone,** in a turn that the coordinator gives. In stage A it is the run that decides whether the engines are accepted. Report its result line and the commit.
- `make test`, alone, in a turn of its own, once for each of the four breaks in the engine and the API. `make test-web`, in the sandbox, for the two breaks in the pages.
- Nothing through `uv run` starts in your sandbox, so you cannot run your reference or its tests while you write them; their failures first show in the run of the stage. The reference is standard library only: you may run it alone with `python3 -I`, on the machine's Python, to see that it loads and what it gives for a fixture, if it is written for that Python as well. That is no substitute for the run.
- Not `make e2e`: the coordinator runs it at gates A and C, and once in the owner's second window, and gives you the results for the gate table.

## Deliverable
Two handoffs, one per stage, each with small local commits and a report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. Stage A ends with one sentence: the engines are accepted, or the list of disagreements.

## Escalate when
- The reference and the engine disagree and the record's text allows both.
- A defect needs a change of product code: report it with its reproduction, for an engineer.
- The benchmark cannot measure a row of the budgets without a new make target, a stack script or a permission.

## Route

Placement: this machine (local), set up on this machine.
