Show every resource by its recorded name or its pseudonym, as the deployment is set, in every existing answer and page

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, high effort.

## Goal
One function of the platform turns a dataset and a recorded resource name into the label that is sent. Every existing answer with a `resource` member uses it, one new operation says which mode is in force, the three existing pages with a resource column say so, and one test proves it for every `GET` operation of the contract.

Critical: yes

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the head your worktree starts from, after G1 is recorded. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0048, ADR-0009, ADR-0013, ADR-0008. Read each whole.

1. `docs/engineering/ai-engineering/phase-07/design-package.md`, section 4: the surfaces, file by file.
2. `docs/engineering/ai-engineering/phase-07/data-and-api.md`: `Presentation` in section 4, the two settings in section 5, section 6.
3. `docs/engineering/ai-engineering/phase-07/interface.md`: "The notice of pseudonyms", and the rule before a sentence of an existing page changes.
4. `apps/api/src/pulse/config.py` and `apps/api/src/pulse/main.py` (where the API application is created, which is where the check of the key stands), `apps/api/tests/unit/test_http_guards.py` (the pattern of a test that enumerates the contract).

## May edit
- `apps/api/src/pulse/`: only the new file pseudonyms.py
- `apps/api/src/pulse/config.py`, `.env.example`: the two settings, and in `.env.example` the comment beside them
- `apps/api/src/pulse/main.py`: the router of the new operation, and the check of the key
- `apps/api/pyproject.toml`: the new platform module in the platform's import contract
- `apps/api/src/pulse/modules/event_logs/schemas.py`, `apps/api/src/pulse/modules/event_logs/api.py`
- `apps/api/src/pulse/modules/discovery/schemas.py`, `apps/api/src/pulse/modules/discovery/api.py`
- `apps/api/src/pulse/modules/analytics/schemas.py`, `apps/api/src/pulse/modules/analytics/api.py`
- `apps/api/src/pulse/modules/discovery/service.py`, `apps/api/src/pulse/modules/analytics/service.py`: only a read that returns the dataset's ID of a model or of a result, and only if no existing function gives it
- `apps/api/tests/unit/`: only the new file test_pseudonyms.py; `apps/api/tests/unit/test_config.py`
- `apps/api/tests/integration/`: only the new file test_resource_names.py
- `apps/web/src/lib/api.ts`: the type and the read of the new operation
- `apps/web/src/components/`: only a new component for the notice, with its test
- `apps/web/src/app/datasets/[id]/EventsTable.tsx`, `apps/web/src/app/models/[id]/activities/[nodeId]/ActivityEvents.tsx`, `apps/web/src/app/analytics/[id]/activities/[nodeId]/ExecutionTable.tsx`
- Their tests: `apps/web/src/app/datasets/[id]/page.test.tsx` (the only test of the events table; it replaces the api module with one function, so the new read has to be added to what it replaces), `apps/web/src/components/analytics/analytics.test.tsx` (the executions table), and a new test beside the activity's events table, which has none
- `packages/contracts/openapi.json`, `packages/contracts/src/schema.d.ts` (generated)

## Must not edit
Every `models.py` and engine; every `service.py` but for the one read named above; the migrations folder; `compose.yaml`; the new module of this phase; any other page.

## Constraints
- **The code:** `R-` and 12 characters of Crockford Base32 in three groups of four, the first 60 bits of HMAC-SHA-256 under the key over the ASCII text `pulse-resource-pseudonym/1`, one zero byte, the 16 bytes of the dataset's ID and the UTF-8 bytes of the name, exactly as ADR-0048 writes it. A missing resource stays null.
- **Default unchanged.** With `PULSE_RESOURCE_NAMES=recorded` no answer changes by a byte, no existing recorded answer or fixture is edited, and no operation makes a read that it did not make before.
- **The dataset's ID.** The rows behind the events of an activity, the pairs of a transition and the executions carry no dataset. Their handlers read its ID once per request, when the setting is `pseudonymised`, through the module's own service.
- **Only the API needs the key.** The API does not start with `pseudonymised` and a key shorter than 32 characters or absent; the error names the variable and never a value. The check stands where the API application is created, not in a validator of the settings: the worker, the scheduler and the migration load the same settings without a key and start. The key is never logged and never part of an answer.
- **No resource member holds a name when the setting is on:** apply the function where each schema is built from a row, not in the page. `previous_completion.resource` and the `first_event` and `last_event` of a case go through it too, although nothing fills them today (TB-21).
- **The walk.** The new integration test reads the OpenAPI document, and for every `GET` operation under `/api/v1` builds a request against seeded synthetic datasets with a model, an analytics result, a variant grouping and a conformance result. With the setting on, no JSON text value of any answer equals a recorded resource name of the dataset. With it off, the names are found in the operations that the package's section 4 lists, so that the test cannot pass on empty answers. A `GET` operation without an entry in the test's table fails the test. Its docstring says what it does not show (ADR-0048).
- **The same resource, the same code:** asserted across the event list, the events of an activity and the executions of one dataset; and two datasets with one resource name give two codes.
- **The pages** show the notice of the interface specification, with its third sentence, when the operation answers `pseudonymised`, and the sentence that the mode cannot be read when it fails. They never transform a label.
- **The comment in `.env.example`** says in a few lines what the setting replaces, that other fields of a log can still hold names, and that the full list is in the threat model.
- The new operation is a read and takes no parameter. The contract gets additions only.
- **Order of work:** the API part first, then the contracts, then the web part, which uses the generated type of the new operation ("Tests you run").

## Acceptance evidence
- AC-3, for the existing operations: the walk, in both modes.
- AC-14: the code of three examples, pinned, each **computed independently of the implementation** (for instance with another tool's HMAC) and with the derivation written beside it; stability; scope per dataset; a missing resource; the API's refusal to start, and the worker's settings loading without a key; no key in an error or a log line; every existing recorded answer unchanged.
- The test key is put together when the test runs, as the tasks README says, and the handoff states that no literal of 32 or more characters stands in for a key anywhere.
- AC-11: the new operation is served in demo mode.
- The three pages show the notice in the one mode and not in the other (component tests); the handoff names every end-to-end spec and component test that reads a sentence of these pages.
- `git diff --numstat` of `openapi.json` against the base, with additions only.

## Tests you run
- `make test-web`, and the lint and the type check of the web package, as often as you need.
- **The whole `make check`, twice, each alone, in a turn that the coordinator gives.** First with the API part done and no web code that uses the new type: it runs your unit tests and the walk, and stops at its contracts step with the regenerated files in the tree. Commit those two files on their own. Then finish the web part and run `make check` again; this run has to pass. Report the result line and the commit of each.
- Nothing through `uv run` starts in your sandbox: lint, type and import-contract errors of the API part first show in the first of these runs. Read your own diff for them before you ask for the turn.

## Deliverable
Small local commits on the task branch, the regenerated contracts in a commit of their own, and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- An existing answer carries a resource name in a member that the package's section 4 does not list.
- The function cannot be applied without changing an existing schema member, or needs more of a `service.py` than the one read.
- An existing test has to change what it expects, beyond replacing one more function of the api module.

## Route

Placement: this machine (local), set up on this machine.
