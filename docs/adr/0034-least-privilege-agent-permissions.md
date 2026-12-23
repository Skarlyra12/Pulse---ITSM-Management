# ADR-0034: Autonomous engineering with governance: sandboxed autonomy, hard safeguards, approvals at gates

- Status: Proposed (revised 2026-12-17, replacing the first EP-00 version of this record;
  hardened the same day by EP-00.1, see "Revision EP-00.1")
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
- Writes to `.claude/` directories are refused inside the sandbox. (EP-00.1 corrected this:
  only `settings.json`, `agents/`, `skills/` and `hooks/` are; `.claude/rules/` was writable.)

### Revision EP-00.1

After the owner set Orca to *Approve for me* (Claude `--permission-mode auto`, Codex
`--approve-for-me`), an adversarial assessment
([security assessment](../engineering/ai-engineering/security-assessment.md)) found that the
first revision left indirect ways around its own boundary:

- **Whole CLIs ran outside the sandbox** (`git *`, `gh *`, `orca *`, `docker *`, `claude *`,
  `codex *`). For every subcommand without an allow rule, auto mode's classifier was the
  only check, in front of Orca's terminal, exec, automation and plugin commands,
  `docker run`, nested sessions with `--settings`, and Codex's bypass flag.
- **Allowed git commands escaped the read block or ran programs**: `git diff --no-index`,
  `git grep --no-index`, `git blame --contents`, `git rebase --exec`, `git commit -F`,
  `--pathspec-from-file`, `git fetch <path or refspec>`. git reads work inside the sandbox
  (measured); only writes need to leave it, because a linked worktree's metadata is
  write-protected there.
- **`gh auth status *` was allowed**, and `--show-token` prints the token.
- **Ask rules bind only the Edit and Write tools.** Only Edit allow and deny rules, and Read
  deny rules, reach the sandbox, so Bash could write `AGENTS.md`, `CLAUDE.md`,
  `.claude/rules/`, `.github/`, the checker and `orca.yaml`.
- **Orca runs `orca.yaml` setup scripts outside every sandbox** when it creates a worktree.
- **Read-only roles kept a Bash that could write** the coordinator's worktree.
- **`claude --settings` outranks project settings**; only managed settings outrank it.

## Decision

1. **Sandbox every Bash command by default.** `sandbox.enabled`,
   `autoAllowBashIfSandboxed`, and `allowUnsandboxedCommands: false` (no retry outside the
   sandbox). Writes stay in the workspace and `$TMPDIR`. Network reaches only the Python and
   npm package registries. `permissions.blockReadsOutsideWorkingDirectories: true`.
2. **Exclude only what cannot run sandboxed, one subcommand at a time** (EP-00.1), and
   govern it with narrow rules: the git writes (`add`, `commit`, `restore`, `rm`, `mv`,
   `switch`, `checkout`, `branch`, `merge`, `merge-tree`, `rebase`, `cherry-pick`,
   `revert`, and the stash write forms, not `stash list` or `stash show`; a linked
   worktree's metadata is write-protected in the sandbox) and exactly `git fetch origin`; the allowed `gh` reads and `gh api` (network and keychain);
   `orca orchestration`, Orca's read-only status commands, `worktree rm` and `account
   list` (Unix socket); `docker compose` and the stack targets (Unix socket; their
   lifecycle asks); `make test`, `make check` and `make e2e` (localhost services and a
   browser); the authentication status commands; and `claude -p`, which asks. git reads,
   and every command not named (`git -c`, `gh extension`, `orca terminal`, `docker run`,
   `claude --settings`, `codex exec`, ...), stay sandboxed, where they cannot reach the
   socket, the credentials, the network or outside files. The reviewed list is in
   `scripts/check_agent_config.py`.
3. **Allow routine engineering, narrowly:** file edits inside the project
   (`Edit(/**)`); git inspection, staging, committing, branching, merging and rebasing in
   the task's own worktree, and `git fetch origin`; GitHub reads (`gh pr view`, `pr list`,
   `run view`, ..., and the bare `gh auth status`); the `make` gates; `uv sync --frozen`
   and `npm ci`; Orca orchestration (runs, tasks, workers, mail, gate creation);
   authentication status checks. Everything else that is sandboxed needs no rule in
   `default` mode and goes to the classifier in `auto` mode; everything else that is not
   sandboxed prompts.
4. **Deny what no one may do through an agent, in every mode:** pushing to `main`, force
   pushes, merging pull requests, printing the GitHub token (`gh auth token`, `gh auth
   status --show-token`/`-t`), approving another agent's permission prompt (`orca
   orchestration approve`), erasing the Compose volumes, reading secret files, and writing
   git metadata from the sandbox.
5. **Ask only at gates and scope boundaries:** any push; GitHub writes (pull requests,
   issues, releases, workflows, repository settings, secrets, `gh api`); starting or
   stopping the shared stack; rewriting refs or discarding work (`reset --hard`, `clean`,
   `branch -D/-f`, `update-ref`, checking out `main` or force-creating a branch); popping,
   applying or dropping the shared stash; removing worktrees; resolving Orca gates,
   resetting Orca state, stopping workers, mail that makes a bot or another computer act;
   authentication and account changes ([ADR-0036](0036-agents-run-on-existing-subscriptions-only.md));
   nested `claude -p` sessions; `git checkout`, `restore`, `rm` and `mv` naming a
   governance file; edits to the agents' own instructions,
   the CI workflows, Orca's setup file and this policy (`.claude/**`, `AGENTS.md`,
   `CLAUDE.md`, `.github/**`, `orca.yaml`, `scripts/check_agent_config.py`,
   `scripts/read_only_bash_guard.py`, and the user-level Claude and Codex settings).
6. **Bypass stays disabled.** Orca should launch Claude with its `auto` preset (or `ask`
   or `own`); `full-access` is turned into `default` mode and gains nothing.
7. **One machine prerequisite, set by the owner:** user settings
   `"sandbox": {"filesystem": {"allowRead": ["~/.local/share/uv"]}}`, so that sandboxed
   commands can run the project's Python. The project sets `UV_NO_CACHE=1`, so uv needs no
   writable home cache, and `NEXT_TELEMETRY_DISABLED=1`, so builds make no network calls.
8. **The policy is checked.** `make agents-check`, the first step of `make check`, fails if
   a deny or ask rule is dropped, an allow rule is not in the reviewed list, a command is
   excluded or a domain allowed without review, the sandbox is disabled or widened, outside
   reads are unblocked, a governance path loses its write protection, a read-only role
   loses its guard or the guard fails its self-test, the `CLAUDE.md` working rules or the
   `AGENTS.md` reviewer statement disappear, an `orca.yaml` appears, or a rule or
   exclusion uses a pattern that can never match.
9. **Sandboxed commands cannot write the governance files** (EP-00.1):
   `sandbox.filesystem.denyWrite` covers `AGENTS.md`, `CLAUDE.md`, `.claude`, `.github`,
   `orca.yaml`, the checker and the guard, so the ask rules on those paths cannot be
   sidestepped with Bash.
10. **Read-only roles are enforced as subagents** (EP-00.1): the Independent Reviewer and
    the Security Auditor run every Bash command through `scripts/read_only_bash_guard.py`,
    a `PreToolUse` hook in their frontmatter that allows a list of read-only commands and
    refuses everything else, failing closed. It runs on the system Python, because hooks run
    before any project environment exists.
12. **Options of git writes are judged on their arguments, not on the command text**
    (EP-00.1): `scripts/git_option_guard.py`, a project `PreToolUse` hook, asks for `git
    rebase --exec` and for a file option of `commit`, `merge` or `--pathspec-from-file`
    that names a path outside the project or a secret file. Ask rules for these options
    matched commit messages and prompted for routine commits, so routine commands are
    listed in the checker and must match no ask or deny rule. Agents commit with quoted
    `-m` arguments, each git write as its own call: Claude Code's `$(cat <<'EOF' …)` form,
    and any chained git write, never leave the sandbox. The same guard asks for Orca
    commands aimed at a bot, another computer or another Orca environment, replacing ask
    rules that matched worker reports.
11. **Codex reviews start with a preflight** (EP-00.1): the worker reports its effective
    sandbox, approval and network configuration and runs probes that must be refused,
    before the review is sent; review specs allow escalation only for Orca's reporting
    commands. Making Codex reviews read-only is the owner's choice of Orca preset or Codex
    profile.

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
- EP-00.1: an approved `git push`, GitHub write other than `gh api`, or authentication
  change runs sandboxed and fails; the human performs those, as the shared rules already
  say. A nested session needs the owner's approval each time, and the owner must read its
  flags: only managed settings could lock the sandbox against `--settings` (AER-24).
- EP-00.1: role-file and settings changes bind sessions started afterwards, not the session
  that made them; validation therefore always uses fresh sessions.
- EP-00.1: stuck short git options (`git commit -t<file>`) are not matched by the ask rules
  (AER-21).
- EP-00.1 review: the policy lives in the repository it governs. git writes, which run
  outside the sandbox, can bring back an older policy, through pathspec patterns git
  resolves itself or operations on the whole tree (switching branches, merging,
  `checkout <rev> -- .`), and Claude Code loads it into running sessions; the asks on
  literal governance paths are a tripwire; `make agents-check` and review
  detect it, only managed settings prevent it (AER-22). Ask rules match the whole command
  text, so a commit message with option-like text can prompt.

## Amendment: fixed stack commands (FM-01, 2026-12-22)

Phase 05 asked the owner at least 28 times for routine stack work that G1 had already
authorized. Six `make` targets with fixed recipes replace it
([design](../engineering/ai-engineering/maintenance/fm-01-routine-stack-commands.md)).

- `make app-refresh`, `make app-stop` and `make db-report` are allowed as exact commands and
  run outside the sandbox. They rebuild, restart or stop the four application services without
  the migration service, and read sizes and counts through a role that can only read.
- `make migration-rehearsal`, `make bench-variants` and `make db-report-role` ask once.
- Every Compose rule stays. A fixed command with anything before or after it matches no
  rule and stays in the sandbox. It cannot be denied: a rule ending in a space and a
  wildcard also matches the bare command.
- What the commands execute is protected like the governance files: the Makefile (and the
  names make would prefer to it), `compose.yaml`, the Dockerfiles, `scripts/stack/` and `.env`.
  The checker compares the recipes.

**Limits.** The protection of these files is the tripwire of AER-22, not a wall: an
unsandboxed git command can still rewrite a tracked file. The commands add no ability that
`make test` does not already give, since it runs the phase's code outside the sandbox; they
remove the prompt before a restart. Shared rule 9 is narrowed accordingly.
