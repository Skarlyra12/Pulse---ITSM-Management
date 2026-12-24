Build the reading of a model document: refusals, canonical form, identity and states

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
`read_document` accepts exactly the documents that ADR-0044 accepts, refuses every other with the right rule, and gives each accepted model its canonical form, checksum, states and shortest run.

Complexity: high

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T2 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0009, ADR-0012, ADR-0014, ADR-0019. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, section 3: the fixed interface.
2. `docs/engineering/ai-engineering/phase-06/budgets.md`, section 2: the limits and their ceilings.
3. The fixtures of T2 under `datasets/synthetic/`, with their README.
4. `apps/api/src/pulse/modules/variants/engine/`: how a pure engine and its canonical JSON are written here (read only).
5. `apps/api/src/pulse/pagination.py`: how a parser's `RecursionError` is turned into a refusal (TB-18).

## May edit
- `apps/api/src/pulse/modules/`: only the new folder conformance, with its `__init__.py`, and in its new folder engine only `__init__.py` and model.py
- `apps/api/tests/unit/`: only the new file test_conformance_model.py
- `apps/api/pyproject.toml`: the import contract for the pure conformance engine only

## Must not edit
Every other file.

**Do not open** the verdict files of the noisy datasets, any file of `apps/api/tests/unit/` whose name begins with conformance_reference or test_conformance_reference, `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py` or `docs/engineering/ai-engineering/phase-06/evidence/g1_measurements.py`.

## Constraints
- Standard library only in this file. No I/O, no settings: the limits are passed in.
- **The eleven rules in their order.** The first that fails is the answer: its name, the limit or count where it has one, and a position built from the format's member names and array indexes only. An answer never holds a name or any other submitted value, also not for an unknown or repeated member.
- Rule 1 is checked here too, on the bytes, although the API's body limit meets it first.
- Duplicate members are found while parsing, not afterwards. A parser that gives up on nesting is rule 2, never an exception that leaves the function.
- `version` is the whole number 1 and nothing else: not `1.0`, not `true`, not a string.
- **States are defined on the runs** (ADR-0044): two beginnings are one state when the same sequences complete them. Whatever you build, merge until no two states have the same completions, and count after merging. Build at most four times the states limit before merging; beyond that it is rule 11.
- The canonical document is the bytes of ADR-0044, the name left out, blocks exactly as written.
- The result does not depend on the hash seed.
- The import contract names only modules that exist today.

## Acceptance evidence
- `test_conformance_model.py`: every model fixture (canonical text, states, shortest run); every refusal fixture; each rule at its limit and one above; names in several scripts, with quotes and 4,096 characters long, never in an answer; a document nested 100,000 deep is refused, not an error; the same model with members in another order gives the same checksum; another arrangement of blocks gives another.
- The ITSM document of ADR-0044 has 9 states and a shortest run of 5 steps, as that record states. T8 checks the three scenario documents of T3.
- A pinned checksum for one model, with a note on what a change of it means.
- A model that reaches the construction limit is refused under rule 11.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A rule of ADR-0044 gives two possible results, or two rules disagree about one document.
- A fixture's expected value looks wrong: report it, do not change it.
- The interface of the plan does not fit.

## Route
Obtained with `scripts/agent_routing.py` when the task starts, and recorded here then.

Placement: this machine (local), set up on this machine.
