Verify the organization module against a reference, through the API and the pages, and prepare its benchmark

## Role
qa-engineer. Read `.claude/agents/qa-engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort. The session of T1; never the session of T3.

## Goal
Stage A: an independent reference, written from the records alone, decides whether the engines are accepted, and its run counts for gate A. Stage B: **first** the benchmark script and its integration test, handed over on their own so that the owner can trial the script in the first sitting; then every number is reconciled from the API and the pages to its rows, a few deliberate breaks are shown to be caught, the gate table of the phase is filled, and the last run counts for gate C.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit, stage A: the head your worktree starts from, with T3 merged into it by the coordinator; this is before gate A, on purpose, because accepting the engine is what stage A is for. Stage B: the commit that passed gate B; you do not wait for the owner's first sitting, since your tests run on databases that the suite creates and migrates itself. **The last part of stage B,** your edits to the two specs of T5 and your last run: the merge commit of T5 on the phase branch, which the coordinator merges into your branch together with the `compose.yaml` commit of the first sitting; until then you do not open a file of T5's. Record each with `git rev-parse HEAD`.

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
- **Four points made exact after the design gate,** which your tests have to follow where they call the engine (ADR-0049 and ADR-0050, "Made exact after the design gate"): the columns `value_i` and `recorded_i` count from 0 over `rule.conditions`, in the order of the canonical document; the checksum of an evaluation holds the rule's checksum, so two rules never share one; each table is digested as it is stored, the names through the table of resources and numbers elsewhere, so one log as CSV, JSON and XES gives one checksum and a rewritten order of same-instant events changes only the records; white space in rule 6 is what the import of a log trims. Your reference computes no checksum and refuses no rule document, so none of the four changes it.

**Stage B, first: the benchmark script, as a handoff of its own**
- **The benchmark script** measures what the budgets' section 3 lists, generates its logs with the committed generator, runs each attempt in a process of its own on a throwaway database, and drops and lists those databases. It has a short trial on one small log and a full run, each one prepared command for the owner's terminal. It adds no make target and no stack script.
- **Its integration test runs its smallest section against the test database,** so that the script has met a database, and passed lint and types, before the owner trials it.
- **The key** (AC-22, part (e)). For the timings on a pseudonymised deployment the script builds a key when it runs and keeps it in memory. It prints no key, no `cache_key` and no other line that the secret scan reads as a secret; you search the output of the test for them and say so.
- Hand this over as soon as it has passed its run (run 7 of the plan's section 5). The coordinator merges it, and the owner's first sitting ends with the short trial. If the trial fails, the script comes back to you; you correct it before your last run, and the second sitting begins with the trial again.

**Stage B, then**
- **Reconciliation through the API:** every figure against its list, by length or by the sum of its rows as the data model's section 4 says; the steps of one resource, the one figure whose list does not add up to it, counted in the events of its cases by the label that the API sends (AC-7); every list against the events it names; the four groups of an evaluation against the cases; on `itsm-tiny`, the three clean logs and two fixtures with shared instants. The rewritten-order half of AC-6.
- **The resource spec** visits every page that shows a resource, reads from `GET /api/v1/presentation` which mode the deployment is in, and asserts that mode: recorded names and no notice, or codes, the notice with its three sentences and none of the known synthetic names. It is the only spec that knows those names as literals.
- **The specs of T5, once merged:** check that neither asserts a resource by a literal name, so that the whole suite can run on a pseudonymised deployment; add the checks of AC-7 and AC-16 that they miss. A fault of the pages goes back to T5; you edit tests only.
- **Deliberate breaks,** by hand, never committed, six in all. Four in the engine and the API, **in two runs of `make test`.** The first run holds three breaks in three parts that share no code and no test: "recorded place" read as "any place" (the network engine); "within" read as "less than" (the SLA engine); the label taken from the name with the setting on (the labels). The second run holds the other break of the network engine: a step without a resource skipped. Two in the pages, shown by `make test-web`: the notice left out on a pseudonymised deployment; the sentence on least numbers left out when pairs have no recorded order. **Each break has to be caught by a test of its own part that you name;** a break that only a test of another part catches counts as not caught, and if the three of the first run cannot be told apart, say so and ask for a run of its own.
- **The guardrails, as the pages keep them:** check AC-20 and AC-21 against T5's component tests, and that the fixture with two starts that differ is reconciled outside the applicable cases (AC-2).
- **The gate table:** one row per criterion of the plan's section 2, with the test, the command, the commit and the result; for each of the four gates the run of `make check` that counts for it, with its commit and its result lines; a criterion that did not run says so.

## Acceptance evidence
- Stage A: AC-4 and AC-5; the handoff states that the engine was not opened before the reference was committed.
- Stage B, first handoff: the script's own test passed in run 7; the search of its output for a key; the two commands for the owner's sittings.
- Stage B, end: AC-3 (the walk in both modes, and the resource spec), AC-6, AC-7, AC-16 with T5's specs, AC-20 and AC-21 checked, each deliberate break with the name of the test of its own part that caught it, and run 8 ended 0 on the tree of gate C.

## Tests you run
- **`make check`, three times in all, each alone, in a turn that the coordinator gives** (runs 3, 7 and 8 of the plan's section 5), and no other:
  - **at the end of stage A, the run that counts for gate A.** Wait until the coordinator has merged T1, T2 and T3 into your branch; make the run on that commit; it has to end 0. It also decides whether the engines are accepted;
  - **at the first handoff of stage B,** on the benchmark script and its integration test;
  - **at the end of stage B, the run that counts for gate C.** Wait until the coordinator has merged T5 and the `compose.yaml` commit into your branch and you have finished your edits to T5's specs; make the run on that commit; it has to end 0.
  For the two that count for a gate, put the result lines and the commit into the handoff as they were printed. The coordinator compares the trees and does not repeat the run.
- `make test`, alone, in a turn of its own, twice: once for each of the two runs of breaks in the engine and the API. `make test-web`, in the sandbox, for the two breaks in the pages.
- No run during a sitting of the owner: the coordinator gives no turn then.
- Nothing through `uv run` starts in your sandbox, so you cannot run your reference or its tests while you write them; their failures first show in the run of the stage. The reference is standard library only: you may run it alone with `python3 -I`, on the machine's Python, to see that it loads and what it gives for a fixture, if it is written for that Python as well. That is no substitute for the run.
- Not `make e2e`: the coordinator runs it at gates A and C, and once in the owner's second sitting, and gives you the results for the gate table.

## Deliverable
Three handoffs: stage A; the benchmark script; the end of stage B. Each with small local commits and a report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. Stage A ends with one sentence: the engines are accepted, or the list of disagreements. The second names the two prepared commands for the owner.

## Escalate when
- The reference and the engine disagree and the record's text allows both.
- A defect needs a change of product code: report it with its reproduction, for an engineer.
- The benchmark cannot measure a row of the budgets without a new make target, a stack script or a permission.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-29: tier critical (declared critical; product code in the platform; governed by architecture decisions); no skill; retrieval off (this spec names its ADRs). The router names a review per task and Codex as due; by the plan that the owner approved at the design gate, the coordinator reads the diff at each merge, the runs of this task count for gates A and C, and the review of the branch is T7's. Codex is not used (owner, design gate). Stage A started on 2026-12-29 from the commit that records this route, one documentation commit after `84b54bd`, the merge of T3, which also holds T1 and T2. Stage B started on 2026-12-30 from the documentation commit after `54f0bf8`, the merge of T4, which passed gate B; it runs as a new worker when the session of stage A has ended.

Departure accepted by the coordinator on 2026-12-30, reported at G2: the four breaks in the engine and the labels are shown by targeted runs of the unit tests of their own parts, started from the virtual environment of `apps/api` inside the worker's sandbox, and not by two runs of `make test`. The reason is time: only one whole run fits on the machine at once and each takes about 35 minutes, while the unit tests of a part run in seconds. What stays as written: each break has to be caught by a named test of its own part, no break is committed, and the two breaks in the pages are shown by `make test-web`. What the departure costs: a targeted run is no evidence for a gate, and a break that only an integration test would catch is not shown by it; the worker names any such break in its handoff.

Order at gate C, set by the coordinator on 2026-12-30 and reported at G2: `make e2e` is run before the run of `make check` for gate C and not after it, so that the long run is made once, on the final tree. The first `make e2e`, on `37b7476`, ended 1 (58 passed, 3 failed, 7 not run): the import mapping of T5's specs carried no attribute columns (a fault of the specs, corrected here); the resource spec expected a resource on a page that shows executions only for an activity with start events (a fault of this task's spec, corrected here); and one layout defect of the pages, which went to an engineer under T5's spec. The second, on `6698f8e`, ended 0 with 73 passed. Both outputs are kept by the coordinator.

Placement: this machine (local), set up on this machine.
