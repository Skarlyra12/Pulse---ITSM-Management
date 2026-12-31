Build the pages of the organisational analysis and of SLA rules, with their end-to-end specs

## Role
engineer. Read `.claude/agents/engineer.md`, `.claude/rules/ai-engineering.md` and [the rules for every task of this phase](README.md), and follow them.
Model: Sonnet, medium effort. The session of T2 where possible.

## Goal
A person can request an analysis and an evaluation from the dataset page, follow the job, read each result in the words of the interface specification, and reach from every number its list and from every list the events of a case. Ten pages and two sections of the dataset page, in the existing design system.

Critical: no

## Base
- Branch: phase-07/organizational-sla-intelligence
- Commit: the commit that passed gate B. Record it with `git rev-parse HEAD`. You do not wait for the owner's first sitting: nothing of this task needs the migrated, running stack. Your two end-to-end specs are written here and first run by the coordinator at gate C.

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
- **Every figure of a result is a link to cases or events,** in one of the two ways that the table of the data model names: a list of that length, or the cases whose own counts add up to it, with the sentence that says so and the extra column. **One exception: the steps of one resource.** That figure opens the cases of the resource, whose rows do not add up to it; above that list stands, always, the sentence of the specification that the list does not show how many of a case's steps are the resource's and that the events of a case show them. Only the sums, differences and bounds that the specification lists are text. No number is computed in the page but those; of them the page adds up one itself, the cases with a step that names a resource, from the three return classes. Added by the coordinator on 2026-12-30, during the task: a second one, the cases with a completed start on the evaluation page, the cases less those with no start (the data model, made exact the same day).
- **A resource is its label, as sent.** No page sorts by it, shortens it, transforms it or puts it into an address; a resource in an address is its number. The notice of pseudonyms is T2's component.
- **No end-to-end spec asserts a resource by a literal name.** The whole suite also runs against a pseudonymised deployment. A spec takes every resource label that it expects from an answer of the API in the same run, or reads the presentation operation first and expects the labels of that mode. Counts, records, case IDs and activity names are literals.
- **No handover figure without its uncertainty** (owner, design gate). Where the result has pairs whose order is not recorded: the two bounds on the analysis page, "at least" in the line on the dataset page, and the sentence on least numbers at every other figure of handovers, the list of cases and the page of such a case included. "May return" is always counted apart from "returns".
- **Workload is not merit** (owner, design gate; AC-20). The sentence that the counts are not a measure of productivity, utilisation or individual performance stands under every table of resources and on the page of one resource. A table ordered by a count says, in the sentence of the specification, that it is ordered by that count and by nothing else; no column is a rank, no row carries a position, and the first and the last row look like every other. On the pages of the analysis the words "productivity", "utilisation", "utilization", "performance", "efficiency", "best", "worst" and "top" are used about a resource nowhere else: not in a sentence, a heading, a column name, a label, a link or an accessible name.
- **A return is not rework** (owner, design gate; AC-20). The paragraph that a return is a recorded sequence and by itself neither rework nor inefficiency stands wherever a return is counted or named. "Rework", "inefficient", "bounce" and "ping-pong" are used for a return nowhere else, in a route, a component name or a test name either.
- **Never "anonymous"** (AC-21): as in T2, for your pages and code.
- **The four groups of an evaluation** are kept apart on the page as the specification writes them; the cases whose applicability is not recorded are in no other number and in no denominator.
- **The matrix** is one table with headers on both sides, only for a result of at most 12 resources, and never cut.
- **No drawing, no chart, no colour for a verdict, no breach beside a resource.**
- Tables in `ScrollTable`; lists with `usePaged`, `PagedFooter` and `ListFailure`; existing tokens only; tabular right-aligned figures; sentence case; no emoji.
- Component tests read the recorded answers of T4 and nothing made up. The one answer that a test sets itself is that of the presentation operation, which has two values by contract ("Acceptance evidence"). A field that is missing from the contract goes back to the coordinator; you change no contract. Added by the coordinator on 2026-12-30, during the task: a state of section 4 that no recorded answer shows (no resources, more resources than the matrix takes, a result of an earlier code version, a zero count, events that are not steps) may be tested on a recorded answer with members changed, on these terms: the change is made by one named helper in one test file, typed against the contract, that changes only the members the state needs and says in a comment which state it stands for and that no recorded answer shows it; no such test is counted as evidence for AC-15, AC-20 or for a number of a log; the handoff lists each of them. This is a departure from "nothing made up" and is reported at G2.
- Every state of the specification's section 4 has a sentence and a test.
- The end-to-end specs import the committed logs and fixtures, request the work, and reconcile each page with its lists (AC-7). They delete what they imported, and they do not delete a rule that another spec may be using.

## Acceptance evidence
- AC-15: every sentence of section 3, in component tests on recorded answers, and in the two specs on `itsm-tiny`, on the committed ITSM log and on one fixture with steps at one instant.
- **AC-20:** one component test renders each page of the analysis (the analysis, one resource, the handovers, the cases, one case) from the recorded answers and searches its text and its accessible names: none of the words that AC-20 lists outside the two sentences that say what the counts and a return are not; those two sentences present; the two sentences on the order of a table present. It renders each page twice: as recorded, and with the notice (the next line).
- **The pseudonymised mode in a component test.** The recorded answers exist in one mode: they are taken with the setting `recorded`, so their labels are names (AC-22 (d)). A component test of the other mode uses **the same recorded answers and switches only the answer of the presentation operation** to `pseudonymised`, a value that the contract fixes; that is not made-up data, and nothing else is changed or invented. Such a test asserts the notice with its three sentences, the sentences of the page and the absent words. **It never asserts a code,** and it does not claim that a page shows codes: that is proved by the end-to-end run of the owner's second sitting and by T2's walk (AC-3).
- AC-21: a search of your files for the words of anonymity, shown in the handoff.
- AC-15, the uncertainty: a component test on a recorded answer with pairs whose order is not recorded shows the bounds, "at least" on the dataset line, and the sentence on least numbers on each page that the specification names.
- AC-7, the pages: every figure of every page opens its list, and equals its length or the sum of its rows. The steps of one resource open its cases: the list has the length of the resource's cases, and a component test asserts the sentence above it.
- AC-3, the specs: a search of the two specs finds no resource name of any committed log or fixture as a literal, and the handoff shows the search and its result.
- AC-16: axe (WCAG 2.2 A and AA) on every page and state reached, at 1440, 390 and 320 CSS pixels; the whole path by keyboard; no sideways scroll at 320.
- The states of section 4, each with its test; the ones that no test could reach are listed.
- The handoff names every existing end-to-end spec and component test that reads a sentence of the dataset page.
- The states and sentences that only a pseudonymised deployment shows are covered by component tests on the notice, with the answer of the presentation operation switched as above, and on the sentence for a mode that cannot be read. No component test of yours renders a code.

## Tests you run
- **Targeted, in your sandbox, as often as you need:** `make test-web`, and the lint and the type check of the web package. This task changes no API code, so it makes no run of `make check` and none of `make test`: the run that counts for gate C is T6's, on the tree that holds your merge.
- Not `make e2e`: the coordinator runs it at gate C, with your two specs. Write them so that their first run is not their first reading: each step names the sentence it expects.

## Deliverable
Small local commits on the task branch and a handoff report in the format of `docs/engineering/ai-engineering/templates/handoff-report.md`, with the checklist that closes the Phase 05 interface specification.

## Escalate when
- A number of the specification has no member in the contract, or a list has no parameter for a narrowing.
- A sentence of the specification is wrong for a case that the recorded answers show.
- The task will not fit one session: say so after the pages of the analysis, which is the agreed place to split.

## Route
Obtained with `scripts/agent_routing.py` on 2026-12-30: tier medium (product code in web; governed by architecture decisions); skill Unslop for the engineer, as a checklist; retrieval for implementing. The router's checkpoint, an audit and a direction that wait for the owner before any edit, is met by the design gate: `interface.md` says "No new direction", the direction of the variant and conformance pages stands, and the owner approved it with the package. No generated image, no sample data, no snapshot or story script. The router names a review per task; by the plan that the owner approved at the design gate, the coordinator reads the diff at the merge, the pages are driven end to end at gate C, and the review of the branch is T7's. Codex is not needed. Started on 2026-12-30 from the commit that records this route, one documentation commit after `54f0bf8`, which passed gate B: the run of `make check` of T4 on `0928c75` ended 0 (3,302 API tests, 571 web tests, 21 import contracts) on a tree equal to it, and the coordinator's `make migration-rehearsal` from `a3d8f1c6b2e9` to `c9b4e2d7a1f5` ended PASS (up, back, up; earlier tables unchanged).

A fix task under this spec, on 2026-12-30, by a new engineer session on the same branch (the first session had ended): the first `make e2e` with the new pages, on `37b7476`, and a measurement by the coordinator in a browser on all eleven new pages at 1440, 390 and 320 pixels found two layout defects that no component test can show. A sentence built from `Parts` was drawn one fragment per row of a grid, on the analysis page and on the page of an evaluation; and the hidden texts of the matrix left its scrolling wrapper and widened the analysis page by 39 pixels at 390 and by 109 at 320. Corrected in `001e4b3` and `84ca640` (`Parts.tsx`, `organization.module.css`, two component tests), merged as `6698f8e`; measured again in the browser on the refreshed stack: no sideways scroll and no such paragraph at the three widths; `make e2e` on `6698f8e` ended 0 with 73 passed.

Placement: this machine (local), set up on this machine.
