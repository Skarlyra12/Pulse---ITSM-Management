# EP-05: framework consolidation and rollout

Run on 2026-12-18 on branch `engineering/phase-00-bootstrap`, after the EP-04 acceptance.
Local only: nothing pushed or merged remotely; the Phase 04 delivery branch unchanged.

## Summary

| Objective | Outcome |
| --- | --- |
| 1. Targeted improvements | The three approved changes, in the rules file, `AGENTS.md`, two role files and the router: plain Orca message arguments, a workspace npm cache, test execution routed to QA or the coordinator. No permission rule, hook or sandbox setting changed |
| 2. Integration readiness | Package branch `ep05/integration-package` (`d86bcca`): the framework and the EP-04 test. Merged with Phase 04 in a temporary worktree, the map conflict resolved by the documented strategy, provenance current, **every gate passed** (390 API tests, 152 web tests) |
| 3. Reusable framework | [`docs/engineering/framework/`](../../../framework/README.md): eleven templates and a component inventory, free of Pulse decisions and domain |
| 4. GhostShift rollout | [Lightweight plan](../../../framework/rollout/ghostshift.md) in four engineering steps beside GhostShift's own phases, starting with read-only discovery; GhostShift not modified |
| 5. Final validation | Quality gates pass; reports scanned for personal and account data (one identifier class redacted); open risks and owner-only requirements listed below |

## Objective 1: targeted improvements

| Change | Where | Validation |
| --- | --- | --- |
| Orca messages: each command alone, plain double-quoted arguments, no substitution, backticks or heredoc | Rules file ("Orca messages"), `AGENTS.md` (worker section), workflow | The documented form matches the existing allow rule and passes the git option guard; the QA worker sent its reports this way with no approval prompt |
| npm: `npm ci --cache dist/npm-cache`, a cache inside the worktree | Rules file ("npm in the sandbox"), `AGENTS.md`, workflow | Matches `Bash(npm ci *)`; ran in a fresh worktree (the QA worker), sandboxed, without error |
| Test execution routed to QA or the coordinator; the reviewer runs nothing | Reviewer and QA role files, `agent_routing.py` (`verification`), workflow, routing | Routing self-test 24 of 24 (both runners); the reviewer's read-only guard and frontmatter unchanged; the integration gates were run by the QA Engineer |

No new permission exception: `.claude/settings.json` is unchanged, `make agents-check` is
consistent, and the shared rules block stays identical in both instruction files.

## Objective 2: integration readiness

**Status (2026-12-18, after `git fetch origin`).** `main` at `8709b0d` and the Phase 04
branch at `8620d0c` match their remotes; pull request #10 (Phase 04) is open and mergeable.
The fetch brought four new Dependabot branches, outside this work.

**The package.** `ep05/integration-package` at `d86bcca`: the engineering branch (agent
configuration, guard scripts, checker, engineering documentation, ADR-0033 to ADR-0037, the
refreshed codebase map, the benchmark evidence) and a merge of the EP-04 pilot
(`layout.worker.test.ts` in `apps/web/src/lib/`). 30 commits and 118 files ahead of `main`. Against
Phase 04 it conflicts only in `docs/CODEBASE_MAP.md`. Later merges into the package carry this report and the framework kit only: `git diff --name-only d86bcca <tip>` lists no file under
`apps`, `packages`, `tests`, `infrastructure`, `scripts`, `.claude`, or `AGENTS.md`, `CLAUDE.md`, `compose.yaml`,
`Makefile`, so the validation below holds for the tip.

**Validation in a temporary worktree** (`ep05-integration-tmp`, an Orca worker worktree, QA
Engineer, [spec](specs/spec-qa-integration.txt), [reports](results/qa-integration.txt)):

| Step | Result |
| --- | --- |
| `npm ci --cache dist/npm-cache` | Installed |
| Merge `phase-04/performance-analytics` | One conflict: `docs/CODEBASE_MAP.md` |
| Resolve to Phase 04's map (`checkout --theirs`), commit | Merge commit `75dea3c` |
| [`kit/reapply_map_details.py`](kit/reapply_map_details.py) with `mapped_commit` = `75dea3c` | Seven edits applied (provenance and six details); commit `d35ea3f` |
| `engineering_rag.py map-status` | Current: `mapped_commit` `75dea3c`, 0 code files changed since |
| `validate_map.py` (EP-03.2 kit) | 10 of 10 introduced identifiers exist in the merged code; 74 paths resolve, the same 7 do not in Phase 04's map before and after (short file names in its analytics section, outside the validator's search roots) |
| `check_agent_config.py` | Consistent, with Phase 04's `CLAUDE.md` changes merged |
| `make check` | Exit 0: Ruff, import-linter 11 kept, ESLint, mypy (103 and 11 files), `tsc`, web 152 tests, API 390 tests (95% coverage), contracts, notices |

The first `make check` was piped, which keeps it in the sandbox (uv's Python is unreadable
there); run alone, as the workflow says, it passed. Nothing was pushed.

**Integration order, when the owner authorises it:** merge Phase 04 (#10) into `main`
first; then integrate the package, resolving the map exactly as above (Phase 04's map, then
the script with the merge commit), and run `map-status`, `validate_map.py` and `make check`.
If review 04 adds ADR numbers from 0033, renumber this branch's ADRs first (AER-12).

## Objective 3: the reusable framework

```
docs/engineering/framework/
├── README.md                 index, component inventory (reusable / adapt / never copy), adoption steps
├── roles.md                  the five roles: skeleton, limits, read-only guard frontmatter
├── orchestration.md          gates, adaptive routing tables, coordinator steps, Orca conventions
├── knowledge-routing.md      explicit references, kinds of question and their sources, precedence
├── governance.md             permission model, rules file sections, owner-only actions, risk register
├── handoff-contracts.md      task spec, handoff report, review report
├── architectural-review.md   phase brief, report structure, review checklist, recording decisions
├── evaluation.md             benchmarks, mutation checks, independent held-out sets, reporting limits
├── cartographer.md           map lifecycle, provenance, staleness, validation, two-branch conflicts
├── unslop.md                 routing rule, checkpoint, data and accessibility rules
├── rag-optional.md           retrieval: off by default, how to enable and evaluate it
└── rollout/ghostshift.md     the GhostShift adoption plan
```

Reusable as they are: the read-only guard, the git option guard and the three handoff
templates. To adapt: the router's path tables, the checker's lists, the settings, the role
files and the rules file's paths. Never copied: Pulse's ADRs, glossary, requirements, map,
judgement sets and results.

## Objective 4: GhostShift

The plan respects GhostShift's modular monolith and its architecture tests, its .NET and
Next.js stack, its xUnit, Testcontainers and three-browser Playwright conventions, its own
ADR-001 to ADR-029, and its release-candidate phase. It adds a separate engineering track
(EP-GS-00 to EP-GS-03): read-only discovery and sandbox toolchain tests first; then
governance, roles and routing; then one measured pilot. Nothing in GhostShift changes before
the owner approves each step.

## Objective 5: final validation

**Quality gates** on this branch: `make check` exit 0 (see the commit that adds this
report); the package's gates passed in the temporary worktree, above.

**Report hygiene.** Every file this branch adds to `main`, and the framework kit, scanned
for e-mail addresses, personal paths, account fields, personal names, token-like strings,
the GitHub handle and session identifiers: none, except the GitHub handle in branch names
in five benchmark reports, now redacted as `<owner>/` (two verbatim records say so), and
Claude Code session identifiers in two benchmark audit files, kept so the owner can extract
token counts (they identify no account). The repository's own URL in a pre-existing product
document is unchanged.

**Unresolved security risks** (security assessment and risk register, unchanged in
substance; AER-12 and AER-23 updated with EP-05's facts):

| Risk | State | Before remote integration |
| --- | --- | --- |
| AER-01: `main` has no branch protection | Open | Owner: enable protection or a ruleset |
| AER-07 / S-07: Codex is not read-only for reviews | Open | Owner: a read-only review preset; until then no autonomous Codex |
| AER-22: git can restore an older policy | Residual | Owner: managed settings to lock the policy |
| AER-24: nested sessions (`claude --settings`) outrank project settings | Residual | Owner: managed settings |
| AER-21: hooks can be disabled by settings | Accepted | Checked by `agents-check`; managed settings would lock it |
| AER-23: uv's Python unreadable in the sandbox | Open (uv part) | Owner: one `allowRead` line in user settings; the npm part is closed |
| AER-08: no secret scanning | Open | Owner: gitleaks before any push |
| AER-09: user-level settings unverified | Open | Owner: review `~/.claude/settings.json` |
| AER-03: `make test`, `make check`, `make e2e` run outside the sandbox | Accepted | Keep in the reviewed exclusion list |
| AER-25 / S-15: Orca file flags | Controlled | The git and Orca option guard; keep it in place |
| EX-1: GitHub Actions cannot run (billing lock) | Accepted exception | Remote CI evidence unavailable; local gates are the evidence |

**Owner-only requirements before remote integration**: decide the integration order and
merge #10; push the package (or a pull request from it) after gitleaks; enable branch
protection; resolve the pending gate `gate_985a29816919`; remove the finished worktrees
(the EP-00 to EP-05 workers, including `ep05-integration-tmp`) with `orca worktree rm`;
optionally delete `dist/ep032/` (the embedding experiment's packages and model) and
`dist/ep04/`, `dist/ep05/`.

## Reproducing

Package: `git log --oneline main..ep05/integration-package`. Integration check: follow
[`specs/spec-qa-integration.txt`](specs/spec-qa-integration.txt) in a new worktree from
the package.
