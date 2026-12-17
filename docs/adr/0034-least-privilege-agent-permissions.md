# ADR-0034: Autonomous engineering with governance: sandboxed autonomy, hard safeguards, approvals at gates

- Status: Proposed (revised 2026-12-17, replacing the first EP-00 version of this record)
- Date: 2026-12-17

## Context

AI agents working on Pulse run as the owner's own user, with the owner's git and GitHub
credentials. The repository is public, and `main` has no branch protection (AER-01). Some
actions cannot be undone from inside the repository: pushing, merging, posting to GitHub,
erasing the shared Compose volumes, deleting Orca's coordination state, spending money.

The first version of this decision (least privilege through 51 ask rules, bypass disabled)
stopped routine work all the time, for two measured reasons:

1. **Orca launches agents with its `full-access` preset**, which passes
   `--dangerously-skip-permissions`. The project's bypass block turns that into Claude
   Code's `default` mode, which prompts for every file edit and every Bash command not on
   the allow list (`uv run`, `npm run`, `ls`, `git commit`, `orca orchestration ...`).
   Orca's presets map as follows: `ask` → `default`, `accept-edits` → `acceptEdits`,
   `auto` → `auto`, `full-access` → bypass, `own` → whatever Claude's settings say.
2. **Broad ask rules** (`rm -rf *`, `gh *`, `git stash *`, `git branch -d *`) prompt in
   every mode, auto included, because an ask rule always beats an allow rule.

Claude Code 2.1.341 offers a supported alternative, verified on this machine
([validation](../engineering/ai-engineering/validation.md), section 9): an OS-level
sandbox for Bash (macOS Seatbelt) that confines writes to the working directories and
`$TMPDIR`, filters network traffic through an allowlist, and with
`autoAllowBashIfSandboxed` runs sandboxed commands without prompts.
`permissions.blockReadsOutsideWorkingDirectories` blocks reads of the home folder and other
volumes, except the working directories and git configuration, for the Read tool and
sandboxed Bash alike: other projects and corporate folders become unreadable without being
named. Deny rules apply in every mode; ask rules still prompt when sandboxed.

Measured limits shaped the details:

- A repository cannot widen its own sandbox into the home folder: project-level
  `sandbox.filesystem.allowRead`/`allowWrite` and `permissions.additionalDirectories` for
  home paths do not reach sandboxed Bash. Only a trusted source (user or managed settings,
  or `--settings`) can.
- The uv-managed Python interpreter lives in `~/.local/share/uv`, and uv's cache in
  `~/.cache/uv`; npm's cache in `~/.npm`.
- macOS blocks Unix sockets in the sandbox (the `orca` and `docker` CLIs), database
  drivers ignore the sandbox proxy (integration tests against PostgreSQL), and a linked
  worktree's git metadata lives outside the worktree.
- An excluded command stays sandboxed when it is chained (`a && b`), piped or redirected,
  and a command that starts with an environment assignment (`FOO=1 make x`) is never
  auto-approved.
- Writes to `.claude/` directories are refused inside the sandbox.

## Decision

1. **Sandbox every Bash command by default.** `sandbox.enabled`,
   `autoAllowBashIfSandboxed`, and `allowUnsandboxedCommands: false` (no retry outside the
   sandbox). Writes stay in the workspace and `$TMPDIR`. Network reaches only the Python and
   npm package registries. `permissions.blockReadsOutsideWorkingDirectories: true`.
2. **Exclude only what cannot run sandboxed, and govern it with narrow rules:** `git`
   (its metadata is outside the worktree), `gh`, `orca` (Unix socket), `docker` and the
   stack targets (Unix socket; their lifecycle asks), `make test`, `make check` and
   `make e2e` (localhost services and a browser), `claude` and `codex` (their own
   permission systems). The reviewed list is in `scripts/check_agent_config.py`.
3. **Allow routine engineering, narrowly:** file edits inside the project
   (`Edit(/**)`); git inspection, staging, committing, branching, merging and rebasing in
   the task's own worktree; GitHub reads (`gh pr view`, `pr list`, `run view`, ...); the
   `make` gates; `uv sync --frozen` and `npm ci`; Orca orchestration (runs, tasks, workers,
   mail, gate creation); authentication status checks. Everything else that is sandboxed
   needs no rule; everything else that is not sandboxed prompts, or goes to the auto-mode
   classifier.
4. **Deny what no one may do through an agent, in every mode:** pushing to `main`, force
   pushes, merging pull requests, printing the GitHub token, erasing the Compose volumes,
   reading secret files, and writing git metadata from the sandbox.
5. **Ask only at gates and scope boundaries:** any push; GitHub writes (pull requests,
   issues, releases, workflows, repository settings, secrets, `gh api`); starting or
   stopping the shared stack; rewriting refs or discarding work (`reset --hard`, `clean`,
   `branch -D/-f`, `update-ref`, checking out `main` or force-creating a branch); popping,
   applying or dropping the shared stash; removing worktrees; resolving Orca gates,
   resetting Orca state, stopping workers, mail that makes a bot or another computer act;
   authentication and account changes ([ADR-0036](0036-agents-run-on-existing-subscriptions-only.md));
   edits to the agents' own instructions, the CI workflows and this policy (`.claude/**`,
   `AGENTS.md`, `CLAUDE.md`, `.github/**`, `scripts/check_agent_config.py`, and the
   user-level Claude and Codex settings).
6. **Bypass stays disabled.** Orca should launch Claude with its `auto` preset (or `ask`
   or `own`); `full-access` is turned into `default` mode and gains nothing.
7. **One machine prerequisite, set by the owner:** user settings
   `"sandbox": {"filesystem": {"allowRead": ["~/.local/share/uv"]}}`, so that sandboxed
   commands can run the project's Python. The project sets `UV_NO_CACHE=1`, so uv needs no
   writable home cache, and `NEXT_TELEMETRY_DISABLED=1`, so builds make no network calls.
8. **The policy is checked.** `make agents-check` fails if a deny or ask rule is dropped,
   an allow rule is not in the reviewed list, a command is excluded or a domain allowed
   without review, the sandbox is disabled or widened, outside reads are unblocked, or a
   rule uses a pattern that can never match.

## Alternatives considered

- **Keep the first version (many asks, default mode).** Safe, but prompts for routine
  work all day, which trains the owner to approve without reading.
- **Orca's `full-access` (bypass).** No prompts, but no ask rule holds either, and the
  owner's rule is never to enable bypass.
- **A blanket `Bash(*)` allow.** Unconfined; auto mode drops it anyway.
- **Auto mode alone, without the sandbox.** Its classifier is not deterministic, and its
  defaults treat pushing to the default branch as ordinary.
- **Deny the home folder with `sandbox.filesystem.denyRead` and re-allow paths in the
  project.** Tested: the project's allow entries were ignored and the workspace itself
  became unreadable.

## Consequences

- Routine engineering runs without prompts in `default` and `auto` modes; the owner is
  asked at gates, at scope boundaries and for anything outward or irreversible (validated
  in fresh sessions, [validation](../engineering/ai-engineering/validation.md) section 9).
- Integration tests, e2e, `git`, `gh` and `orca` run outside the sandbox under narrow
  rules. Their code is not confined, as before.
- Agents must run git writes and the excluded commands on their own, not chained, piped
  or redirected, and avoid environment-variable prefixes.
- `npm ci` cannot reach npm's cache from the sandbox: preparing a new worktree's Node
  dependencies stays a one-time step for the owner or Orca's setup (EP-01 item).
- Bash rules are still not a security boundary (AER-03), but the sandbox now is for every
  command it runs.
- Codex does not read these settings (AER-07).
