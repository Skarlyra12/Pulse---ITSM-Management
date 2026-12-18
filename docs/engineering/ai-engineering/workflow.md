# Engineering workflow

How Pulse work moves from an approved brief to a merged change when several agents work on
it: who owns what, where each agent works, how work is handed over, reviewed and approved,
and how conflicts are found before they reach `main`. The decision behind it is
[ADR-0033](../../adr/0033-multi-agent-engineering-on-orca.md); the permission model is
[ADR-0034](../../adr/0034-least-privilege-agent-permissions.md).

Every Orca command below was checked against the command schema of the installed Orca
(`orca agent-context --json`, schema v1, Orca 1.4.312). See [validation](validation.md).

> **Naming.** This document belongs to the *engineering* track, whose phases are written
> EP-00, EP-01, ... The *product* roadmap phases (00 to 10, `docs/roadmap.md`) are a
> different sequence. The workflow below applies to every product phase.

## Actors and ownership

| Actor | Runs as | Owns | Never does |
| --- | --- | --- | --- |
| **Human** (product owner, approver) | Orca, a terminal, GitHub | Briefs, every gate, push, pull requests, merges, Orca gate resolutions, worker permission prompts | n/a |
| **Coordinator** | A Claude Code session in the phase worktree, acting as [Architect](../../../.claude/agents/architect.md) | The Orca Run, task specs, dispatch, integration, triage of review findings | Merges, pushes, resolves its own gates |
| **Workers** | Orca workers: Claude Code (Engineer, QA, Security, Reviewer) or Codex (Reviewer) | Exactly one task each | Anything outside their task's *May edit* list |

Each task has exactly one owner: one Orca Dispatch at a time. Each path belongs to at
most one open task. A task that needs another task's path asks the coordinator.

## Lifecycle and gates

```mermaid
flowchart LR
    B["Brief"] --> G0{{"G0 brief approved"}}
    G0 --> P["Architect: plan, proposed ADRs, task graph"]
    P --> G1{{"G1 plan approved"}}
    G1 --> I["Engineers: tasks in parallel, one worktree each"]
    I --> Q["QA: gates and regression tests"]
    I --> S["Security audit"]
    Q --> R["Independent review (Codex for architecture, security and the phase gate; Claude otherwise)"]
    S --> R
    R --> T["Architect: triage, integrate, re-run gates"]
    T --> G2{{"G2 delivery approved"}}
    G2 --> H["Human: push, open the pull request"]
    H --> G3{{"G3 architectural review"}}
    G3 --> G4{{"G4 merge (human only)"}}
```

| Gate | Who decides | What must be true | Recorded as |
| --- | --- | --- | --- |
| **G0** brief | Human | The brief names the roadmap phase, scope and exit criteria | The brief itself |
| **G1** plan | Human | Plan, proposed ADRs, task graph with disjoint *May edit* lists | Orca decision gate on the first implementation task |
| **GX** exception | Human | Any new dependency, migration, contract change, threat-model change, or deviation from an accepted ADR not in the approved plan | Orca decision gate on the task that needs it |
| **G2** delivery | Human | All tasks settled; gates green or explained; the integrated phase branch has had its independent review (Codex when enabled; while Codex is deferred, the Claude independent reviewer); every review finding triaged | Orca decision gate on the integration task |
| **G3** architectural review | Human (external review) | Review findings answered | Pull request discussion, ADR status changes |
| **G4** merge | Human only | G3 approval | The merge commit |

Not every task needs every role. Before starting workers, the coordinator names the
governing ADRs in each spec, which every role then reads whole, and routes it with
`scripts/agent_routing.py` (*low*: Engineer; *medium*: plus an independent Reviewer;
*high*: plus the Architect; *critical*: plus Security and/or QA; skills such as Unslop only
for UI work, with an owner checkpoint on its design direction). A retrieval pack from
`scripts/engineering_rag.py` may be appended; it is experimental and never replaces the
named ADRs. See [routing](routing.md) and [retrieval](rag.md)
([ADR-0037](../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md), proposed).

Gates do not depend on the agents behaving well, and routine work does not wait for the
human ([ADR-0034](../../adr/0034-least-privilege-agent-permissions.md)):

- **Autonomous:** everything inside the task's workspace. Bash runs in Claude Code's
  sandbox without prompts (writes confined to the workspace, network limited to the
  package registries, the home folder unreadable); file edits inside the project, git in
  the task's own branch, GitHub reads, the `make` gates and Orca orchestration are allowed.
- **Denied, in every mode:** pushing to `main`, force pushes, merging pull requests,
  printing tokens, erasing the Compose volumes, reading secret files.
- **Asked, every time:** what belongs to a gate or crosses the scope: any push, GitHub
  writes, the shared stack's lifecycle, rewriting refs or discarding work, the shared
  stash, removing worktrees, resolving gates or resetting Orca, authentication and
  account changes, and edits to the agents' instructions, CI workflows and the permission
  policy.

Orca has no command that lets an agent approve another agent's permission prompt; only
`orchestration deny` exists, so approval stays with the human in the Orca UI.

### Working under the sandbox

- **Orca preset.** Launch Claude agents with Orca's *Approve for me* (`auto`) preset, or
  `ask`. The `full-access` preset requests bypass, which the project refuses, and falls
  back to `default` mode. In `auto` mode a sandboxed command without an allow rule goes to
  the classifier, which may refuse it; routine commands all have allow rules.
- **One-time machine setup (owner).** Add
  `"sandbox": {"filesystem": {"allowRead": ["~/.local/share/uv"]}}` to the user-level
  Claude settings, so that sandboxed commands can run the project's Python. A repository
  cannot grant this to itself.
- **What leaves the sandbox** is a short reviewed list (ADR-0034): the git writes and
  `git fetch origin`, the allowed `gh` reads and `gh api`, `orca orchestration` and Orca's
  status commands, `docker compose` and the stack targets, `make test`, `make check` and
  `make e2e`, the authentication status commands, and `claude -p` (which asks). git reads
  run sandboxed. Any other `gh`, `orca`, `docker`, `claude` or `codex` command runs
  sandboxed and fails: that is the policy, not a fault to work around. `git push`, GitHub
  writes and authentication changes are the human's; even when approved, they fail in the
  sandbox.
- **Run the excluded commands on their own.** They leave the sandbox only as standalone
  commands: chained (`&&`, `;`), piped or redirected, they stay sandboxed and fail.
- **Commit with quoted `-m` arguments** (`.claude/rules/ai-engineering.md`, "Committing").
  Claude Code's `-m "$(cat <<'EOF' …)"` form never leaves the sandbox and fails on
  `index.lock`; `-F` works with a message file inside the worktree. The git option guard
  (`scripts/git_option_guard.py`, a project hook) asks only when a git write runs a program
  or reads a file outside the project; commit messages never prompt.
- **Send Orca messages the same way** (rules, "Orca messages"): each `orca orchestration`
  command on its own, with plain double-quoted arguments and no `$`, backticks or `<<`. In
  EP-04 a report written with a heredoc asked the owner for approval and then failed in the
  sandbox.
- **Governance files are write-protected for Bash.** `AGENTS.md`, `CLAUDE.md`, `.claude/`,
  `.github/`, `orca.yaml`, the checker and the guard change only through the Edit and Write
  tools, which ask the owner.
- **New settings and role files bind new sessions.** A session keeps the role definitions
  it loaded at start; validate configuration changes in a fresh session.
- **No environment-variable prefixes** (`FOO=1 make x`): they always prompt. Put settings
  in the command's own flags or in the Makefile.
- **Integration tests and e2e** need the stack the human started (`make services`,
  `make up`); the tests create their own databases, so concurrent runs are safe.
- **A new worktree** gets its Python dependencies with `uv sync --frozen --project apps/api`
  (autonomous) and its web dependencies with `npm ci --cache dist/npm-cache` (autonomous: a
  cache inside the worktree, git-ignored, because npm's default cache in the home folder is
  not writable from the sandbox).
- **A blocked command is a finding, not an obstacle.** Report the restriction and the
  exact command for the human; never look for another route around it.

## Orca commands, step by step

`--environment local` keeps each command on this machine's Orca. Use `orca` from an Orca
terminal (it is on `PATH`), so the project's permission rules match.

```sh
# 1. One Run per phase or feature; it is the namespace and the coordinator's inbox.
orca orchestration run-create --environment local --objective "Phase 05: variant explorer"

# 2. Tasks from spec files (templates/task-spec.md). Dependencies are task ids.
orca orchestration task-create --environment local --spec-file plan/t1-api.md
orca orchestration task-create --environment local --spec-file plan/t3-qa.md --deps '["<t1_id>","<t2_id>"]'

# 3. Human gates block tasks until the human resolves them.
orca orchestration gate-create --task <t1_id> --question "G1: approve the plan for Phase 05?"
orca orchestration gate-list --status pending          # what is waiting for the human
orca orchestration gate-resolve --id <gate_id> --resolution "approved"   # the human runs this

# 4. Start ready tasks, each in its own child worktree branched from the phase branch.
#    --setup skip: Orca would otherwise run a repository setup script outside any sandbox.
orca orchestration task-list --environment local --ready --brief
orca orchestration worker-start --environment local --task <t1_id> \
  --worktree new-child --name p05-t1-api --base-branch <phase-branch> --setup skip --agent claude

# 5. Independent review by Codex, on the committed integration branch: preflight first.
orca orchestration worker-start --environment local --run <run_id> --spec-file <preflight-spec> \
  --worktree new-child --name p05-review --base-branch <phase-branch> --setup skip --agent codex
orca orchestration send --to dispatch:<dispatch_id> --subject "<review>" --body-file <review-spec>

# 6. Follow, steer and inspect. Orca wakes the coordinator on mail; do not poll.
#    A coordinator in an Orca chat receives worker mail as chat messages: no `check` needed.
orca worktree ps                                        # who works where
orca orchestration worker-show --dispatch <dispatch_id>
orca orchestration worker-read --dispatch <dispatch_id>
orca orchestration send --to dispatch:<dispatch_id> --subject "<topic>" --body-file <file>
orca orchestration inbox --terminal run:<run_id> --limit 50

# 7. Cancellation, only on the human's instruction.
orca orchestration worker-stop --dispatch <dispatch_id>
```

Start up to about four independent workers at once, from one shell command, as the Orca
orchestration guide describes (`orca skills get orchestration --reference references/parallel-start.md`).
If a `worker-start` fails, do not rerun it: read its `failedStage` and follow
`orca skills get orchestration --reference references/recovery-and-cleanup.md`.

### Subagents or Orca workers

| Use | When |
| --- | --- |
| A Claude Code **subagent** (`.claude/agents/<role>.md`, invoked through the Agent tool) | Short, read-mostly work inside the coordinator's own worktree: a review pass, a security read, a plan draft. The role's `tools` list is enforced. |
| An **Orca worker** (`worker-start`) | Anything that edits files in parallel with other work, runs long, needs its own worktree, or needs a different agent (Codex). The worker is a full session: its spec tells it which role file to follow, and the project permission rules, not the role's `tools` list, bound what it can do. |

A subagent's `permissionMode` is ignored when the parent session runs in `acceptEdits`,
`auto` or bypass mode, so no role relies on it. The read-only roles lose Edit and Write
through their `tools` allowlist and keep Bash, which their read-only guard hook limits to
read-only commands while they run as subagents. The coordinator still runs
`git status --short` in a read-only role's workspace before accepting its report, and
expects nothing ([agents](agents.md), AER-05).

## Worktree isolation

- **One task, one worktree, one branch.** Orca creates them: `worker-start --worktree new-child
  --name <task> --base-branch <phase-branch>` nests the worktree under the coordinator's and
  branches it from the phase branch. Agents never create checkouts by hand.
- **The phase worktree is the integration point.** Task branches are merged into the phase
  branch there, by the coordinator, in dependency order.
- **Reviews read commits, not trees.** A reviewer gets its own worktree at the commit under
  review, so an engineer's uncommitted work can never leak into a review.
- **Delivery branches are frozen.** A branch with an open or merged pull request (for
  example `phase-04/performance-analytics`) is never checked out for new work and never
  committed to; new work starts from `main` or from that phase's own branch, as the human
  decides.

### Resources that git does not isolate

| Resource | Why it is shared | Rule |
| --- | --- | --- |
| The Compose project `pulse` (containers, volumes, ports 5432, 6379, 8000, 3000) | `compose.yaml` pins `name: pulse`, so every worktree addresses the same project | Starting, rebuilding or stopping it needs the human's approval; `docker compose down -v` is denied. A task that needs its own stack runs it as `COMPOSE_PROJECT_NAME=pulse-<task> POSTGRES_PORT=<p> REDIS_PORT=<p> API_PORT=<p> WEB_PORT=<p> make up` (verified: the project name, volumes and ports all follow), with the human's approval |
| Test databases | Integration tests create a uniquely named database per run (`conftest.py`) | Concurrent `make test` runs against one PostgreSQL are safe |
| Redis database 15 | All test runs default to `redis://127.0.0.1:6379/15` | No test flushes it and no collision has been seen; give concurrent runs different databases with `PULSE_TEST_REDIS_URL` if one appears |
| uv and npm caches | Content-addressed per user | Safe |

## Parallel execution

Two tasks may run at the same time only when all of these hold:

1. neither depends on the other (no `--deps` edge);
2. their *May edit* lists are disjoint;
3. neither regenerates a **serialised artefact**.

Serialised artefacts are files produced by a tool from the whole tree, so two branches
that each regenerate them always conflict, even when the inputs do not:

- `packages/contracts/openapi.json` and `packages/contracts/src/schema.d.ts` (`make contracts`)
- `THIRD_PARTY_NOTICES.md` (`make notices`), `apps/api/uv.lock`, `package-lock.json`
- Alembic revisions (`apps/api/src/pulse/migrations/versions/`): two parallel revisions
  create two heads
- `docs/adr/README.md` (the ADR index) and ADR numbers
- `docs/CODEBASE_MAP.md` (Cartographer) and the summary it writes into `CLAUDE.md`

One task per phase owns each of them, normally the integration task, which regenerates
them after the merges instead of merging them by hand.

## Structured handoffs

- **Into a task:** a spec in the format of [templates/task-spec.md](templates/task-spec.md):
  role, goal, base branch and commit, context sources, *May edit*, *Must not edit*,
  constraints, acceptance evidence, deliverable, escalation conditions.
- **Out of a task:** a report in the format of
  [templates/handoff-report.md](templates/handoff-report.md) (or
  [templates/review-report.md](templates/review-report.md) for reviews and audits), sent
  as the body of the worker's `worker_done`.
- **Mid-task questions:** the worker runs `orca orchestration ask`, ends its turn, and is
  woken with the answer. The coordinator answers from the spec and the human's
  instructions, or asks the human first.
- **Status** goes into `orca orchestration task-update --note`, which wakes no one.

## Independent review

> **Codex is deferred (owner direction, 2026-12-18).** Codex is not required for Pulse;
> the Claude independent reviewer reviews every change, including the three cases below,
> and autonomous Codex stays disabled until a Codex-based review is actually needed and
> S-07 is resolved ([ADR-0033](../../adr/0033-multi-agent-engineering-on-orca.md)). The
> rest of this section describes Codex reviews for when they are enabled again.

- **Who.** Codex, as an Orca worker (`--agent codex`), is reserved for three cases
  ([ADR-0036](../../adr/0036-agents-run-on-existing-subscriptions-only.md)), because it
  draws on the ChatGPT Plus allowance: two EP-00 reviews used about 18% of its five-hour
  window.
  1. **Substantive architectural changes:** a new or changed ADR, a module boundary or
     import contract, the data model or a migration, the public API contract, a new
     dependency.
  2. **Security-sensitive changes:** input handling of untrusted data, the demo-mode write
     guard, error and health surfaces, secrets, CI workflows, container images, and the
     agent configuration itself (`.claude/`, `AGENTS.md`).
  3. **Phase acceptance gates:** one review of the integrated phase branch before G2.

  Every other change is reviewed by the Claude
  [independent-reviewer](../../../.claude/agents/independent-reviewer.md), which is also the
  fallback when Codex is unavailable or its allowance is spent. A different model family
  is the point of a Codex review; keep its spec narrow (a commit range and the questions
  that matter) so that it reads no more than it needs.
- **Codex preflight.** Under Orca's *Approve for me*, Codex runs `workspace-write` and an
  automatic reviewer decides its escalation requests; it reads outside its worktree
  ([security assessment](security-assessment.md), S-07). Before each Codex review session,
  the worker's first task reports its stated sandbox, approval and network configuration
  and runs probes that must be refused (write outside its worktree, write to git metadata,
  network); the coordinator checks them, then sends the review to the same Dispatch. Review
  specs forbid escalation except for the Orca reporting commands (`worker_done`, `ask`),
  which cannot reach Orca's socket from Codex's sandbox. If a worker cannot report, read
  its transcript with `orca orchestration worker-read`.
- **Claude reviews run as subagents**, where the read-only guard applies. A Claude
  reviewer started as an Orca worker is a full session without the guard; verify its
  workspace with `git status` as before.
- **What it sees:** the spec, the committed diff and the repository, never the
  implementer's conversation or handoff report before forming its own findings.
- **Output:** a review report with a verdict and findings by severity.
- **Triage:** the Architect marks each finding fixed (with the commit), rejected (with the
  reason, reported to the human) or deferred (with an owner). Blockers return to the
  owning Engineer as a new task or a `send` to its Dispatch.
- **Outside Orca:** `codex review --base <branch>` (Codex CLI 0.178) runs a
  non-interactive review of the current branch. The CLI ships inside the ChatGPT app and
  is not on `PATH` by default ([environment baseline](environment-baseline.md)).

- **Test execution is routed, not reviewed.** The reviewer stays read-only and runs no test
  suite. Before the review, the QA engineer (when the route includes one) or the
  coordinator runs the gates on the commit under review and puts the commands and result
  lines in the reviewer's spec; `agent_routing.py` names who (`verification`). In EP-04 the
  reviewer could not run the web tests, and the coordinator's runs, with mutation checks,
  supplied the evidence.

## Conflict detection and resolution

| When | Check | Command or mechanism |
| --- | --- | --- |
| Planning | *May edit* lists of parallel tasks are disjoint; no two tasks own a serialised artefact | The Architect, from the specs |
| During work | Who works where | `orca worktree ps` |
| Before each merge into the phase branch | Textual conflicts, without touching any worktree | `git merge-tree --write-tree --name-only <phase-branch> <task-branch>` (exit status 1 and the conflicted paths on conflict) |
| After each merge | Semantic conflicts: each branch green alone, red together | Re-run `make lint`, `make typecheck` and the tests on the phase branch; `uv run alembic heads` in `apps/api` shows one head |
| Before delivery | Conflicts with other open delivery branches | `git merge-tree --write-tree --name-only <this-branch> <other-delivery-branch>` |
| Before delivery | ADR numbers, shared rules, links in the agent configuration | `make agents-check` |

Resolution:

- **Textual conflict between tasks:** the task merged later rebases onto the phase branch
  and resolves it, through its owner.
- **Serialised artefact:** never merged by hand; the owning task regenerates it.
- **Semantic conflict or a conflict with a decision:** the Architect decides; if the
  decision changes an accepted ADR or the plan, it goes to the human as a GX gate.
- **Conflict with another phase's delivery branch:** do not touch that branch. Adjust this
  branch, or record the integration step for whichever branch merges second.

## Tooling that writes to the repository

- **Cartographer** (Claude Code plugin, 1.4.0) regenerates `docs/CODEBASE_MAP.md` and
  updates the summary in `CLAUDE.md`, and "similarly" in `AGENTS.md` when that file exists.
  Run it only as an Architect task on the integration branch after the phase's code is
  final. Its spec limits it to `docs/CODEBASE_MAP.md` and the `## Codebase overview`
  section of `CLAUDE.md`, and tells it to leave `AGENTS.md` alone: Codex reads the overview
  from `CLAUDE.md`. Its edits to `CLAUDE.md` ask the owner; `make agents-check` fails if the
  working rules, the `AGENTS.md` reviewer statement or the shared rules change. Review its
  diff like any other change.
- **Unslop** (Claude Code plugin) works on UI and writes working folders (`unslop/`,
  `unslop-story/`, git-ignored). It stops for the human to approve a design direction before
  editing. Use it only in a task whose spec allows UI changes, never to add images or copy
  that suggest data Pulse does not have.
