# ADR-0034: Least-privilege agent permissions in project settings, with bypass mode disabled

- Status: Proposed
- Date: 2026-12-17

## Context

AI agents working on Pulse run as the human's own user, with the human's git and GitHub
credentials. The repository is public, and `main` has no branch protection
(AER-01). Claude Code sessions can be started with every permission check off, and in that
mode ask rules and a subagent's own `permissionMode` are ignored. Some actions cannot be
undone from inside the repository: pushing, merging, posting to pull requests, erasing the
shared Compose volumes, deleting Orca's coordination state.

Claude Code 2.1.341 supports, and its documentation describes:

- project settings in `.claude/settings.json`, merged with user settings, where a deny rule
  in any scope beats an allow rule in any scope, and deny and ask rules apply even before a
  workspace is trusted;
- `permissions.disableBypassPermissionsMode: "disable"`, honoured from project settings,
  which refuses bypass mode even for `--dangerously-skip-permissions`;
- per-subagent `tools` allowlists, enforced whatever the parent's permission mode.

The same documentation states that Bash permission rules are not a security boundary.

## Decision

1. **Bypass mode is disabled for the project**:
   `permissions.disableBypassPermissionsMode: "disable"` in `.claude/settings.json`.
2. **Deny** what no agent may do under any instruction: merging pull requests, force
   pushes, erasing Compose volumes, and reading secret files (`.env`, `.env.local`,
   `.env.*.local`, `*.pem`, `*.key`, and credential files in the home directory).
3. **Ask** for every action that leaves the machine or changes shared state: `git push`;
   every GitHub CLI command (`gh`), reads included, so that no write verb is missed;
   starting or stopping the shared stack; removing worktrees; the stash, which every
   worktree shares; moving or deleting branch refs (`git branch -d/-D/-f`,
   `git update-ref`); history rewrites (`git reset --hard`, `git clean`, `rm -rf`);
   resolving Orca gates, resetting Orca state, stopping workers, and Orca mail that makes
   a bot or another computer act; and every change to authentication, accounts or the
   Claude and Codex settings files ([ADR-0036](0036-agents-run-on-existing-subscriptions-only.md)).
4. **Allow** only what is read-only or a quality gate (`git status`, `diff`, `log`,
   `show`, `merge-tree`; the `make` gate targets; Orca's reporting and inspection
   commands; the authentication status commands), so that the default mode is workable
   without habituating the human to approving prompts. The variants of `git diff`, `log` and `show` that write a file
   (`--output`) or run a program (`--ext-diff`) ask instead: an ask rule beats an allow
   rule.
5. **Role tool allowlists** take Edit and Write away from the read-only roles (Security
   Auditor, Independent Reviewer). They keep Bash, which reviews need for `git` and the
   gates and which can write files, so their read-only status is an instruction that the
   coordinator verifies (`git status` in their workspace before accepting a report), not
   an enforced property. No role relies on `permissionMode`.
6. Personal additions go in `.claude/settings.local.json`, which is git-ignored.
7. **The policy is checked.** `scripts/check_agent_config.py` holds the reviewed policy:
   the settings may add deny and ask rules but not drop any, and may allow only what the
   checker lists. Widening a permission takes a change to both files. It also rejects any
   billed API path in the project settings (ADR-0036).

Every rule traces to a risk in the [risk register](../engineering/ai-engineering/risk-register.md).

## Alternatives considered

- **Bypass mode with instructions only.** Fastest, and the way agent sessions have been
  launched so far, but every safeguard then depends on the model following prose.
- **Deny everything outward, including push.** Removes the agent from any delivery step
  the human wants to delegate explicitly; ask keeps the human in control without forcing
  them to leave the session.
- **The Claude Code sandbox** (filesystem and network isolation). The strongest control
  against AER-03, but it changes how `uv`, `npm` and Docker behave and needs its own
  evaluation; planned for EP-01.

## Consequences

- Sessions prompt more often. The allow list is kept to read-only and gate commands so
  that a prompt means something.
- The rules take effect for sessions started in a checkout that contains them: in
  worktrees made from this branch now, and everywhere once merged to `main`. Sessions on
  the Phase 04 branch are unaffected.
- Bash rules can be sidestepped (AER-03), and read-only roles keep Bash (AER-05);
  protecting `main` on GitHub (AER-01) and the sandbox evaluation remain necessary.
- Allowed gate commands run repository code, so a role that can edit tests can run
  arbitrary code through them. That is inherent in letting agents run the gates.
- Codex does not read these settings (AER-07); its review role is read-only by
  instruction and by worktree isolation.
