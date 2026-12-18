# Using the framework in future Pulse phases

How a product phase (Phase 05 onwards in [`docs/roadmap.md`](../../roadmap.md)) runs with
the Personal AI Engineering Framework v0.1 ([kit](../framework/README.md)) once the
framework is on `main`. The details live in the [workflow](workflow.md); this page is the
order of work and the rules that are easy to forget.

## Before the phase

1. **G0, the brief.** The owner approves a brief that names the roadmap phase, its scope,
   non-goals and exit criteria. Nothing starts without it.
2. **One open phase at a time.** Check that no other delivery branch (`phase-NN/...`) is
   open, or list the files it edits (`git diff --name-only main...<branch>`) and keep them
   out of this phase's *May edit* lists.
3. **A worktree from `main`.** The coordinator session runs in its own Orca worktree on a
   new branch `phase-NN/<name>`, never on `main` or an existing delivery branch.
4. **Policy check.** `make agents-check` must print "consistent" before the first task. If
   it does not, stop: the permission policy drifted (AER-22).

## Planning (Architect, G1)

1. The Architect writes the plan, the proposed ADRs (numbered after the highest on `main`)
   and one task spec per task from [the template](templates/task-spec.md), each with an
   explicit *May edit* list. Parallel tasks have disjoint lists and never both regenerate a
   serialised artefact (contracts, notices, lockfiles, migrations, the ADR index, the
   codebase map).
2. **Explicit references, not retrieval.** Each spec names the ADRs, map sections and
   documents that govern it ([ADR-0037](../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md)).
   Check the map's provenance first: `python3 -I scripts/engineering_rag.py map-status`.
   If the map is stale for the code the phase touches, read the code; a Cartographer
   refresh is an approved, incremental task of its own ([Cartographer](../framework/cartographer.md)).
3. **Route every task:** `python3 -I scripts/agent_routing.py <task-spec>` gives the tier
   (low, medium, high, critical), the roles, their skills (Unslop only for UI work) and who
   runs the gates (`verification`). The route goes into the spec.
4. The owner resolves the G1 gate. Anything outside the approved plan (a new dependency, a
   migration, a contract or threat-model change, a deviation from an accepted ADR) is a GX
   gate.

## Delivery

- Workers start through Orca, one task each, in a new child worktree, with setup skipped:
  `orca orchestration worker-start --environment local --run <run> --spec-file <absolute path> --worktree new-child --name <task> --base-branch <phase branch> --setup skip --agent claude --model sonnet --effort medium --json`.
- Every agent follows [the shared rules](../../../.claude/rules/ai-engineering.md): `git add`
  and `git commit` as separate standalone commands with quoted `-m` paragraphs; each
  `orca orchestration` command standalone with plain double-quoted arguments; `npm ci
  --cache dist/npm-cache`; synthetic data only; evidence, not claims.
- **Review.** The Claude [independent reviewer](../../../.claude/agents/independent-reviewer.md)
  reviews each committed change from the spec and the diff. It runs nothing: the QA
  engineer, or the coordinator, runs the gates on the reviewed commit and hands over the
  commands and result lines. Codex is deferred (owner, 2026-12-18) and is not used until a
  Codex review is actually needed and S-07 is resolved.
- **The shared stack.** `make up`, `make services`, `make down` and every other stack
  command need the owner: the Compose project is shared by every worktree. Volumes are
  never erased.

## G2: delivery evidence

On the exact commit to be delivered:

| Gate | Command | Notes |
| --- | --- | --- |
| Fast gates | `make check` | Run alone, never piped: piped, it stays in the sandbox and uv's Python is unreadable (AER-23) |
| Web build | `npm run build` | |
| End-to-end | `make e2e` | Needs the full stack (`make up`), with the owner's approval |
| Secrets | gitleaks 8.30.1 (the version CI pins) over the branch and full history, `--redact` | See the [readiness report](readiness/README.md) for the verified local copy |
| Report hygiene | Search the diff for e-mail addresses, personal paths, account fields and tokens | Reports name commands and results, never accounts |

GitHub Actions does not run on this account (EX-1), so local evidence is the evidence.

## G3 and G4

The owner pushes the branch, opens the pull request, runs the architectural review and
merges. `main` accepts changes only through a pull request with a merge commit: the
[ruleset](readiness/main-ruleset.json) has been active since 2026-12-18 (id 29894527, no
bypass actors). It has no required status checks while CI cannot run (EX-1); once CI runs
again, the owner adds them with
[main-ruleset-required-checks.json](readiness/main-ruleset-required-checks.json). Agents never
push, merge, comment on pull requests or resolve gates.

## After the merge

- Add the phase's ADRs to [the ADR index](../../adr/README.md) and change their status as
  the review decided.
- If code changed, the map is stale: `map-status` says by how much. Refresh it only as an
  approved task.
- Review the [risk register](risk-register.md) and the [kit](../framework/README.md):
  a lesson that changes the framework becomes a proposal for the next version, decided at
  an architectural review, not during a delivery phase.
- Remove the phase's finished worker worktrees with `orca worktree rm` (it asks), keeping
  their branches while reports cite their commits.
