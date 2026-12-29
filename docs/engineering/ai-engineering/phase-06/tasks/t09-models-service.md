Store and serve reference models: migration 1, import and API

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
A model document can be imported, refused with its rule, stored immutably, listed, read and, while nothing names it, deleted, and demo mode refuses the writes.

Critical: yes

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T6 is merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0044, ADR-0009, ADR-0013, ADR-0019. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/data-and-api.md`: migration 1, section 3, "Reference models", errors, settings, contract rules.
2. `docs/engineering/ai-engineering/phase-06/budgets.md`, section 2.
3. `apps/api/src/pulse/modules/variants/`: `models.py`, `service.py`, `schemas.py`, `api.py` are the pattern.
4. `apps/api/src/pulse/migrations/versions/20261221_b7d3f9a2c6e1_variant_clustering.py`: the migration pattern, triggers included, and the head this one revises.
5. `apps/api/src/pulse/main.py` and `apps/api/src/pulse/http_limits.py`: the body limit of a path. `apps/api/src/pulse/write_guard.py`.

## May edit
- `apps/api/src/pulse/modules/`: in the conformance folder only the new files models.py, service.py, schemas.py and api.py
- `apps/api/src/pulse/migrations/versions/`: one new file
- `apps/api/src/pulse/main.py`: the router, and the body limit of the import
- `apps/api/src/pulse/config.py`: the four settings of a model
- `.env.example`: the same
- `compose.yaml`: the same, under the shared API environment. The file is protected: the edit asks the owner. If it is refused, stop and report; do not write the file in any other way
- `apps/api/pyproject.toml`: the import contracts of the conformance module
- `apps/api/tests/integration/`: only the new file test_conformance_models.py
- `apps/api/tests/integration/test_migrations.py`
- `apps/api/tests/unit/test_config.py`
- `apps/api/tests/unit/test_http_guards.py`: the expected list of model modules and tables only
- `apps/web/src/test/`: only the new folder conformance, with recorded answers of the API, one JSON file each
- `packages/contracts/openapi.json` (generated)
- `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
The engine folder of the module, `apps/api/src/pulse/leasing.py`, `apps/api/src/pulse/http_limits.py`, `apps/api/src/pulse/write_guard.py`, and every other module.

## Constraints
- The import calls `read_document` of T6 and adds no rule of its own. It runs off the event loop.
- Rule 1 is the path's body limit, answered by the existing `body-too-large`. Rules 2 to 11 are one new problem with the rule's name, limit, count and position, and for rule 11 `exceeded`, which says whose limit `limit` is. The position is passed on as T6 gives it, cut back to the format's own members. No answer and no log line holds a submitted value, also not a member name that the document made up.
- The same content twice answers 200 with the stored model under its first name.
- A deletion is refused with 409 while a result or a live job names the model. There is no result table yet: write the check so that T10a only adds the two queries.
- Additive migration, as specified, reversible. **Write it by hand**; `make migration` cannot run in your sandbox. Test what the drift check misses: every check constraint and the trigger.
- **Rehearse it** with `make migration-rehearsal` before the handoff. It asks the owner once; report its output.
- The service is the only public interface of the module. Every read runs under `PULSE_PROVENANCE_TIMEOUT_MS` with scoped cursors.
- The four settings have the defaults and ceilings of the budgets document.

## Acceptance evidence
- Integration tests: import, 201 and `Location`; the same document again, 200 and the same ID; each refusal rule through the API with its extensions; a body over the limit; the list and its cursors; deletion, and the two refusals of T10a prepared; the trigger; demo mode refuses both writes; a foreign `Origin` is refused.
- Migration tests: from `b7d3f9a2c6e1` with an existing dataset, model, analytics result and grouping, unchanged afterwards; downgrade and upgrade again. The rehearsal's output.
- `openapi.json` has additions only, and the second `make check` finds nothing to regenerate.
- `make check` passes.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- A column, index or response member differs from the specification.
- The body limit cannot be set per path without changing `http_limits.py`.
- The regenerated contract changes an existing schema.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier critical (declared; a migration, the contracts, `compose.yaml`); architect (the plan), engineer, the Claude independent-reviewer, the security-auditor (T15 audits the phase; the reviewer of this task reads the import's surface) and QA (T14). The script marks a Codex review as due for this tier; Codex stays deferred by the owner, so the Claude independent-reviewer reviews it. No skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit. After the merge the map's status is read; the map is updated once, at the end of the phase (T17).

Placement: this machine (local), set up on this machine.
