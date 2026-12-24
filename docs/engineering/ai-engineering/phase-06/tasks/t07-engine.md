Build the conformance engine: forms, verdicts, alignments, fitness and invariants

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Opus, high effort.

## Goal
`conformance(events, model, budgets, progress)` returns, for any event log and accepted model, the forms, verdicts, marks, alignments, deviations and fitness numbers of ADR-0045 within the budgets of ADR-0046, and `violations` proves the invariants.

Complexity: high

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T6 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0045, ADR-0046, ADR-0044, ADR-0039, ADR-0012, ADR-0014, ADR-0040. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task: it settles whether a case that may be incomplete is deviating with a mark.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, section 3 (the fixed interface) and section 7.
2. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, sections 1 to 3: the columns of the five result tables, and what the checksum covers.
3. The fixtures of T2 under `datasets/synthetic/`, with their README.
4. `apps/api/src/pulse/modules/variants/engine/`: steps, forms, canonical form and checksum in a pure engine (read only; do not import it).
5. `read_trace_events` in `apps/api/src/pulse/modules/event_logs/service.py`: the input frame.

## May edit
- `apps/api/src/pulse/modules/`: in the engine folder of the conformance module only `__init__.py` and the new files forms.py, verdicts.py, alignment.py, result.py, invariants.py and canonical.py
- `apps/api/tests/unit/`: only the new file test_conformance_engine.py

## Must not edit
Every other file, model.py of T6 included: a defect there goes back to the coordinator.

**Do not open** the verdict files of the noisy datasets, any file of `apps/api/tests/unit/` whose name begins with conformance_reference or test_conformance_reference, or any of the four evidence scripts of this phase: `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_corrections.py` and `docs/engineering/ai-engineering/phase-06/evidence/g1_import_bound.py`. From T8 on your worktree holds the verdict files and the reference: in a fix round you still do not open them, and the failing case is described to you in terms of the ADR.

## Constraints
- Polars and the standard library only. Steps and forms by ADR-0039, in Polars, with no row-by-row Python over events. Python per distinct form is expected.
- **No verdict, reason, mark, cost or alignment reads the written order** of same-instant events. A frame in which those events have exchanged their source positions gives the same totals and the same tables of activities, forms and cases, and deviation rows with the same case, place, kind and activity. Only the event positions in the deviation rows may differ, and with them the checksum (ADR-0046).
- **A verdict comes from the check, never from an alignment.** A form with one admissible order is decided by one walk. For the others, count reachable pairs as ADR-0045 defines them and stop at the allowed number plus one.
- **The budgets are spent exactly as ADR-0046's two tables say**, in budget order, with the scope recorded. The outcome at a limit depends on the form and the model only.
- **The canonical alignment is ADR-0045's**, among every alignment of least cost over every admissible order: kind first (synchronous, extra, missing), then the activity name in UTF-8 byte order.
- Events of a case are matched to moves instant by instant, steps of one activity in source order. A deviation names source positions, never event IDs. Its `place` counts every move of the alignment, synchronous ones included, from 1.
- A form stores its pairs exactly when it has several admissible orders and its check was completed.
- Both fitness figures as whole numbers, with their populations; none when a population is empty.
- `progress` is called between forms, and inside one check or one search at least once every 100,000 pairs or nodes: one form can outlast a lease.
- The result does not depend on the order of the input rows, the hash seed or the number of threads.
- Memory is a budget: activity numbers instead of names as early as possible; drop frames that are no longer needed.
- `ALGORITHM = "conformance"`, version `1.0.0`, schema version 1.

## Acceptance evidence
- `test_conformance_engine.py`: every log fixture, value by value, the five worked examples of ADR-0045 among them; each budget at its value and one above, with the hand-counted pairs and sizes of the fixtures, and the stop at the result budget; a shuffled input frame gives the same checksum; a frame with rewritten same-instant order gives the same tables but for the event positions of deviation rows, shown on a fixture where those positions do differ; `progress` is called inside one large form; an empty log, a log of starts only, one case, names outside ASCII; each invariant is shown to fail on a corrupted result.
- A pinned checksum for one fixture and for `itsm-small` under the ITSM document of ADR-0044, with a note on what a change of it means.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`. The handoff states that the files named above were not opened.

## Escalate when
- A rule of ADR-0045 or ADR-0046 gives two possible results.
- A fixture's expected value looks wrong: report it in terms of the ADR, do not change it.
- The interface of the plan does not fit, or model.py has a defect.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier high (declared); architect (the plan), engineer, the Claude independent-reviewer. The script marks a Codex review as due for this tier; Codex stays deferred by the owner, so the Claude independent-reviewer reviews it. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

From T6 (coordinator, 2026-12-24): the machine of model.py also has `allowed(state)`, the activities that a state allows, in byte order, with the states they lead to; and a model has `built_states` and `transitions`. They are additions to the plan's interface and may be used.

Placement: this machine (local), set up on this machine.
