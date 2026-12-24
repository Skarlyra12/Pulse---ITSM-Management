Write the three scenario models, add change operators to the generator, and generate three noisy logs

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
Each scenario has a reference model as a document, the generator can inject labelled changes without altering any committed dataset, and three noisy datasets are committed with their labels.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after the owner approves G1. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0045, ADR-0039, ADR-0014. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/plan.md`, section 5: the parts, the rate and the classes that must occur.
2. `apps/api/src/pulse/synthetic/scenarios.py`, `apps/api/src/pulse/synthetic/generator.py` and `apps/api/src/pulse/synthetic/generating_models.py`.
3. `apps/api/tests/unit/test_synthetic.py`: how the committed datasets are pinned.
4. `docs/architecture/synthetic-dataset-strategy.md` and `datasets/synthetic/README.md`.

## May edit
- `apps/api/src/pulse/synthetic/generator.py`
- `apps/api/src/pulse/synthetic/__main__.py`: the options for a noisy log
- `apps/api/src/pulse/synthetic/`: only the new file noise.py, with the operators, the labels and each scenario's planted changes
- `apps/api/tests/unit/test_synthetic.py`
- `datasets/synthetic/`: only the new folder reference-models with three documents and a note beside each, and the three new folders itsm-noisy, o2c-noisy and onboarding-noisy with their generated files, the label file among them
- `datasets/synthetic/README.md`: the rows for the new folders
- `apps/api/tests/unit/test_analytics_engine.py`: only the expected set of its test over every committed dataset, and only if a new log has to be listed

## Must not edit
`apps/api/src/pulse/synthetic/scenarios.py` and `apps/api/src/pulse/synthetic/generating_models.py`. The four committed datasets and every fixture. The verdict files of the noisy datasets, which T4 writes. Product code outside the synthetic package.

## Constraints
- You do not take T6, T7, T10a or T10b afterwards.
- **File names and formats are those of the plan, section 5**, "The files, fixed here": the three model documents and their notes in the folder reference-models; in each noisy folder the label file change-labels.json with the members that the plan lists. The verdict file conformance-truth.json is T4's; you do not create it, not even empty.
- **The committed datasets stay byte-identical.** The operators draw from a random stream of their own, seeded from the log's seed and a fixed label, and a log without changes is generated exactly as today. Prove it before anything else: the existing regeneration test passes unchanged.
- **The models** are written by hand from the code of `scenarios.py`, in the format of ADR-0044, one document per scenario. A rule of the code that depends on data (an amount, a priority) is a choice or an optional block in the model. The ITSM model is the document of ADR-0044. T8 later checks that the three have the states and shortest runs that ADR-0044 gives, and the starts, ends and pairs of `generating_models.py`.
- **Operators** act on a whole execution: a start event goes with its step. Skip removes it. Swap exchanges the times of two neighbouring executions. Repeat adds it a second time. Insert adds an execution of another activity of the scenario.
- **Time of an added step:** strictly between its neighbours where a whole second lies between them, otherwise the time of the step before it. The label says which.
- **Rate:** each case is changed with probability 0.2. On top, each scenario has a short fixed list of planted changes, so that every class of the plan's section 5 can occur. A planted change is labelled like any other.
- **A label** holds the case, the operator, the position, the activities, whether a new time was needed and whether the change was planted, in the members of the plan's section 5. It says what was done and nothing about a verdict.
- 100 cases a log, complete cases only, CSV, JSON and XES as for the clean logs, with a manifest. The manifest names the model, the label file and the verdict file; it carries no checksum of the verdict file, which is written by hand later.
- The clean manifests and the generator's version string for a log without changes do not change.
- The pure-Python expected properties of a manifest are computed as today.

## Acceptance evidence
- `test_synthetic.py`: the four committed datasets regenerate byte for byte; the three noisy ones regenerate byte for byte; every changed case has a label and every label names a changed case; a log generated with a zero rate and no planted change equals the clean log.
- The three model documents, each with a short note beside it that quotes the lines of `scenarios.py` behind each block.
- A table in the handoff: changed cases per scenario and operator, and the planted changes.
- `make check` passes. The coordinator's secret scan of the branch reports nothing.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A committed file would change by a single byte.
- A scenario's code cannot be written as a block model without a rule on data.
- T4 reports that a class of the plan cannot occur with the planted changes.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium; the role of this spec, then the Claude independent-reviewer; Codex not needed; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

Placement: this machine (local), set up on this machine.
