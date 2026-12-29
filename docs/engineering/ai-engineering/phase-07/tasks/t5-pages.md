Build the pages of the organisational analysis and of SLA rules, with their end-to-end specs

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort. The session of T2 where possible.

## Goal
A person can request an analysis and an evaluation from the dataset page, follow the job, read each result in the words of the interface specification, and reach from every number its list and from every list the events of a case. Ten pages and two sections of the dataset page, in the existing design system.

Critical: no

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the head your worktree starts from, after gate B and the owner's first window. Record it with `git rev-parse HEAD`.

## Context sources
Governed by: ADR-0047, ADR-0048, ADR-0049, ADR-0026 (keyboard and non-graph rules), ADR-0007, ADR-0016.

1. `docs/engineering/ai-engineering/phase-07/interface.md`, whole. It is the specification of this task; its sentences are asserted by tests.
2. `docs/engineering/ai-engineering/phase-07/data-and-api.md`, section 4: the shapes, and the table "Every number of the interface, and where it comes from".
3. `docs/engineering/ai-engineering/phase-05/interface.md`, section 4, and its closing checklist.
4. `apps/web/src/app/conformance/`, `apps/web/src/components/conformance/`, `apps/web/src/lib/conformance.ts`, `apps/web/src/app/reference-models/`: the pattern for a result page, narrowed lists, an import form and sentences kept in one library file.
5. The recorded answers of T4 under `apps/web/src/test/`.

## May edit
- `apps/web/src/app/`: only new folders, organization, organization-jobs, sla-rules and sla
- `apps/web/src/components/`: only a new folder organization
- `apps/web/src/lib/`: only a new file organization.ts, with its test
- `apps/web/src/lib/api.ts`: the types and reads of the new operations
- `apps/web/src/components/JobState.tsx`: one more export
- `apps/web/src/app/datasets/[id]/page.tsx`, and two new request components beside it
- `apps/web/src/app/datasets/[id]/page.test.tsx`, after T2: the only test of the dataset page; the two new sections need the reads that it replaces
- `tests/e2e/specs/`: only two new files, for the analysis and for the SLA pages; `tests/e2e/support/` where a helper is missing

## Must not edit
Anything under `apps/api/`, `packages/contracts/`, the recorded answers, the components of other modules, the three tables that T2 changed.

## Constraints
- **The words are the contract.** Every sentence of the interface specification, section 3, stands in the library file and is asserted. The sentences on handovers, on returns, on what a verdict says and on how time is counted are shown always, also with zero counts.
- **Every figure of a result is a link to cases or events,** in one of the two ways that the table of the data model names: a list of that length, or the cases whose own counts add up to it, with the sentence that says so and the extra column. Only the sums, differences and bounds that the specification lists are text. No number is computed in the page but those.
- **A resource is its label, as sent.** No page sorts by it, shortens it, transforms it or puts it into an address; a resource in an address is its number. The notice of pseudonyms is T2's component.
- **No end-to-end spec asserts a resource by a literal name.** The whole suite also runs against a pseudonymised deployment. A spec takes every resource label that it expects from an answer of the API in the same run, or reads the presentation operation first and expects the labels of that mode. Counts, records, case IDs and activity names are literals.
- **Least numbers:** where the result has pairs whose order is not recorded, the sentence of the specification stands at every figure of handovers of a pair or of a resource.
- **The four groups of an evaluation** are kept apart on the page as the specification writes them; the cases whose applicability is not recorded are in no other number and in no denominator.
- **The matrix** is one table with headers on both sides, only for a result of at most 12 resources, and never cut.
- **No drawing, no chart, no colour for a verdict, no breach beside a resource.**
- Tables in `ScrollTable`; lists with `usePaged`, `PagedFooter` and `ListFailure`; existing tokens only; tabular right-aligned figures; sentence case; no emoji.
- Component tests read the recorded answers of T4 and nothing made up. A field that is missing from the contract goes back to the coordinator; you change no contract.
- Every state of the specification's section 4 has a sentence and a test.
- The end-to-end specs import the committed logs and fixtures, request the work, and reconcile each page with its lists (AC-7). They delete what they imported, and they do not delete a rule that another spec may be using.

## Acceptance evidence
- AC-15: every sentence of section 3, in component tests on recorded answers, and in the two specs on `itsm-tiny`, on the committed ITSM log and on one fixture with steps at one instant.
- AC-7, the pages: every figure of every page opens its list, and equals its length or the sum of its rows.
- AC-3, the specs: a search of the two specs finds no resource name of any committed log or fixture as a literal, and the handoff shows the search and its result.
- AC-16: axe (WCAG 2.2 A and AA) on every page and state reached, at 1440, 390 and 320 CSS pixels; the whole path by keyboard; no sideways scroll at 320.
- The states of section 4, each with its test; the ones that no test could reach are listed.
- The handoff names every existing end-to-end spec and component test that reads a sentence of the dataset page.
- The states and sentences that only a pseudonymised deployment shows are covered by component tests on the notice and on labels that are codes.

## Tests you run
- `make test-web`, and the lint and the type check of the web package, as often as you need.
- Not `make e2e`: the coordinator runs it at gate C, with your two specs. Write them so that their first run is not their first reading: each step names the sentence it expects.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`, with the checklist that closes the Phase 05 interface specification.

## Escalate when
- A number of the specification has no member in the contract, or a list has no parameter for a narrowing.
- A sentence of the specification is wrong for a case that the recorded answers show.
- The task will not fit one session: say so after the pages of the analysis, which is the agreed place to split.

## Route

Placement: this machine (local), set up on this machine.
