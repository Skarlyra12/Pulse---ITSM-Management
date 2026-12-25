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

**Do not open** the verdict files of the noisy datasets, any file of `apps/api/tests/unit/` whose name begins with conformance_reference or test_conformance_reference, or any of the four evidence scripts of this phase: `docs/engineering/ai-engineering/phase-06/evidence/g0_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_measurements.py`, `docs/engineering/ai-engineering/phase-06/evidence/g1_corrections.py` and `docs/engineering/ai-engineering/phase-06/evidence/g1_import_bound.py`. From T8 on your worktree holds the verdict files and the reference: in a fix round you still do not open them, and the failing case is described to you in terms of the ADR.

## Constraints
- Standard library only in this file. No I/O, no settings: the limits are passed in.
- **The eleven rules in their order, each over the whole document before the next.** The first rule that fails is the answer, and within it the first failure in document order: the rule's name, the limit, count and position exactly where ADR-0044 gives each. An answer never holds a name or any other submitted value, also not for an unknown or repeated member.
- **The position is cut back to the last value reached through the format's own members** (the four top-level members and the members of the six kinds of block; array indexes count). A repeated member inside a member that the format does not have is reported at the object that holds the unknown member, so no member name that the document made up can be in a position.
- **The one check out of its turn:** after the length and the UTF-8 check, count the nesting of `{` and `[` outside strings before parsing; deeper than twice the depth limit plus one is `too_deep`. No parser's own limit may decide an answer, and no exception leaves the function.
- Rule 1 is checked here too, on the bytes, although the API's body limit meets it first.
- Duplicate members are found while parsing, not afterwards.
- Rule 4 is about members and JSON types, rule 5 about values: `"version": "1"` and `true` are rule 4; `1.0`, `1e0` and 2 are rule 5.
- **The limit of rule 11 counts ADR-0044's construction**: its built states and its transitions, exactly as that record defines expressions, their simplification and reading. Stop as soon as either limit is passed, and say in the refusal which one (`exceeded`: `built_states` or `transitions`), with that limit's value. The record's count is the contract.
- **Read only what a built state can begin with.** ADR-0044 defines which activities an expression can begin with, and requires that the construction reads those and no other: one reading per transition. Trying every activity of the model at every built state gives the same counts and is not allowed, because rule 11 does not bound it: the architect measured 9,107,796 readings and 12.34 s that way for one accepted document, against 54,228 readings and 0.13 s. Within this requirement a faster way to the same counts is yours to choose.
- **States are defined on the runs:** merge the built states until no two have the same completions, and store that count and the shortest run.
- The canonical document is the bytes of ADR-0044, the name left out, blocks exactly as written, strings with exactly the escapes that the record lists.
- The result does not depend on the hash seed.
- The import contract names only modules that exist today.

## Acceptance evidence
- `test_conformance_model.py`: every model fixture (canonical text, built states, transitions, states, shortest run); every refusal fixture; each rule at its limit and one above; a document that breaks two rules answers the earlier one, and one that breaks a rule twice the first place; names in several scripts, with quotes and 4,096 characters long, never in an answer; a document nested 500 deep and one nested 100,000 deep are both `too_deep`; the same model with members in another order gives the same checksum; another arrangement of blocks gives another.
- The ITSM document of ADR-0044 has 10 built states, 9 states and a shortest run of 5 steps, as that record states. T8 checks the three scenario documents of T3.
- A name with a quote, a backslash, a tab, a line feed and U+001F is written in the canonical document as ADR-0044 lists, and the checksum of that document is pinned.
- A pinned checksum for one model, with a note on what a change of it means.
- Rule 11 at each of its two limits: a document with exactly the allowed built states and transitions is accepted, one more of either is refused, and the refusal names the limit that was passed.
- **One reading per transition.** A document of 13 single activities in parallel followed by a sequence of 980 others is accepted with 9,172 built states and 54,228 transitions (by hand: 8,192 + 980, and 13 × 4,096 + 980), and a test shows that building it took 54,228 readings. How the readings are counted is yours to choose; a time limit is not a proof.
- A document that repeats a member inside a member that the format does not have: the answer's position names the object that holds the unknown member, and neither name is in the answer.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A rule of ADR-0044 gives two possible results, or two rules disagree about one document.
- A fixture's expected value looks wrong: report it, do not change it.
- The interface of the plan does not fit.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (declared high; it edits `apps/api/pyproject.toml`, for the import contract only); architect (the plan), engineer, the Claude independent-reviewer, and QA, which is T8 here. The script marks a Codex review as due for this tier; Codex stays deferred by the owner, so the Claude independent-reviewer reviews it. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit.

**Part B (coordinator, 2026-12-25): the third count of rule 11.** The owner's instruction of 2026-12-25 keeps an open proposal out of the backlog only when it is a material correctness, security or resource-exhaustion blocker. The size of one built state is one (a document under 1 kB exhausts the memory of the API), so it is corrected as ADR-0044's amendment of 2026-12-25 says, after the fixtures of T2's third round are committed. No setting, no table and no migration changes.

- *May edit in part B:* `apps/api/src/pulse/modules/conformance/engine/model.py`; in `apps/api/src/pulse/modules/conformance/schemas.py` only the values of `ExceededLimit` and the text of its field; `apps/api/tests/unit/test_conformance_model.py` and, for the answer of the API, `apps/api/tests/integration/test_conformance_models.py`; `packages/contracts/` as `make contracts` writes it; in `apps/web/src/lib/conformance.ts` only the sentence for the new value, with its test in `apps/web/src/lib/conformance.test.ts` and one recorded answer in `apps/web/src/test/conformance/`. Every other file is closed, the fixtures included: a fixture whose expected value looks wrong is reported, not changed.
- *Constraints of part B:* the size of an expression, the limit, the place of each comparison and the answer exactly as the amendment gives them; the size is known without writing an expression out, and no expression larger than the limit is built further or kept; the limit is twice the block limit that is passed in, so no new limit is passed; the second entry point for a stored canonical document stays under no limit; every count, checksum and canonical text of every accepted fixture is unchanged.
- *Acceptance evidence of part B:* every fixture of T2's third round; the three ways in which rule 11 is passed, each named when the others are not passed, and the size named first when a reading passes two; 12, 16 and 30 parallel branches that begin with the same activity are each refused for their size, shown by the number of readings made before the refusal and not by a time limit; a stored document larger than the limit is still read; the answer of the API and the sentence of the page for the new value; the contract differs by additions only; `make check` passes.
- *Review:* no separate review round. The whole-branch review (T16) and the security audit (T15) run after this part and read it.

Placement: this machine (local), set up on this machine.
