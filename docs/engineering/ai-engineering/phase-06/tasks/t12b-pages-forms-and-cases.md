Build the pages for forms, alignments, activities and cases, with the second part of the end-to-end suite

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort.

## Goal
From a result a reader can follow every number to its forms or cases, read a form with its same-instant steps, read the alignment and the deviations of a deviating form, and reach from every deviation of a case the record it names.

## Base
- Branch: phase-06/conformance-checking
- Commit: the head your worktree starts from, after T10b and T12a are merged. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0045, ADR-0046, ADR-0039, ADR-0012, ADR-0026. Read each whole. The owner's G1 decision, recorded in this phase's folder, binds this task.

1. `docs/engineering/ai-engineering/phase-06/interface.md`, whole. **It is approved with G1.** Its opening says which pages are yours; section 1 defines the instant.
2. `docs/engineering/ai-engineering/phase-05/interface.md`, sections 1 and 4.
3. `docs/engineering/ai-engineering/phase-06/data-and-api.md`, section 4: the shapes, "Lists and drill-downs (T10b)", the table "Every number of the interface, and where it comes from" (the rows from "Result, forms table" down), and the errors.
4. `apps/web/src/components/variants/`: the trace line, whose markup and rules the form line follows. It is not edited.
5. The handoff of T12a, and its components under `apps/web/src/components/`.
6. The recorded answers of the API that T10b committed under `apps/web/src/test/`. If one that you need is missing, ask the coordinator; do not write it yourself.

## May edit
- `apps/web/src/app/`: in the folder conformance of T12a, the result page (the forms table and the links above it only) with its test, and the new pages of one form, activities, cases and one case with their tests
- `apps/web/src/components/`: in the folder conformance of T12a, new components and their tests, and additions to its style module
- `apps/web/src/lib/api.ts`: names for the generated types of T10b
- `apps/web/src/lib/`: conformance.ts and conformance.test.ts of T12a, additions only
- `tests/e2e/specs/`: only the new file conformance-forms.spec.ts

## Must not edit
The API, the contracts, the global styles, `apps/web/src/components/variants/`, the pages of T12a other than the result page, the end-to-end file and the helpers of T12a, and every other page. A helper that is missing is asked of the coordinator.

## Constraints
- **Your pages:** the forms table of the result page with the links above it; one form; activities; cases; one case.
- **The instant** is built as the interface defines it: one list item per instant, steps joined by "+" as text, the sentence once above the first such line, and "at the same instant" for a screen reader. The form line and the alignment line are components of their own.
- Real data only. **Every number you show is a member of an answer** (the table of the data design). The number of forms on a link comes from the result, not from counting a list. One case is read from the list of cases with `case_id`.
- **The words of the interface specification, section 3, exactly**, the two sentences of the marks among them: they speak of orders and never say that the steps of a case fit the model.
- Every list of deviations carries the sentence that another explanation can be equally short. A deviating form without an alignment says which limit left it out.
- A record number on the page of one case is the number that the events table of that case shows.
- The address holds the state: verdict, reason, mark, form, activity and kind. An unreadable value loads nothing, and the message does not repeat it. A case ID is a query parameter.
- A list that failed to load is never shown as an empty list.
- End-to-end runs use `make app-refresh`; the coordinator or QA runs `make e2e`.

## Acceptance evidence
- **AC-11, your pages.** Component tests with the recorded responses: every state of the interface specification, section 4, that these pages have; each verdict, reason and mark with its sentence; a form with and without same-instant steps; a deviating form with an alignment, and without one for each scope; the three kinds of move; each wording of where a missing step is placed; the sentence under every list of deviations, and the second one (owner, G1) exactly when the form has steps that share an instant; the sentence on what a verdict says, under the verdict of one case; the activities table with both notes; the filters of the cases list as sentences; one case with and without events that are not steps, and the empty state for a case that the result does not have.
- **AC-15, your pages.** End to end, part 2, on the noisy ITSM dataset: from the result open the forms of a verdict, one form and its alignment, the cases of a form, one case, and the events of that case with the same record number; the activities page and the cases behind one activity's deviations; by keyboard alone; a copied link opens the same view; the read-only demo; axe on every page and state of this task at 1440, 390 and 320; no sideways scroll at 320.
- The checklist that closes the Phase 05 interface specification, item by item, for these pages.
- `make check` passes; `make e2e`, the whole suite with both parts, passes on the merged branch.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- The specification and the real data do not fit together.
- A number has no member in an answer, or no list to open.
- A sentence of section 3 cannot be shown as written.
- A page of T12a would have to change beyond the forms table.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-24: tier medium (product code in web; governed by architecture decisions); engineer and the Claude independent-reviewer; Codex not needed; no skill; retrieval off (this spec names its ADRs). The coordinator runs the gates on the delivered commit. After the merge the map status is read; a stale map is refreshed at the end of the phase (T17). It runs in the session that wrote T12a.

From the tasks before this one (coordinator, 2026-12-24):

- The cost of a form is the number of its alignment moves that are not synchronous; the alignment list also holds the synchronous moves.
- On the list of cases, `activity` without `kind` (or the reverse) is refused; `limit_scope` with another verdict or with `reason=order` gives an empty page; a form reference carries the whole array of instants and only `first_steps` is cut at 30.
- What the review of T12a settled holds here too: a link's name is its number, without an aria-label; every sentence is asserted whole against the specification; each sum made in the browser is asserted with a value above zero.

Placement: this machine (local), set up on this machine.
