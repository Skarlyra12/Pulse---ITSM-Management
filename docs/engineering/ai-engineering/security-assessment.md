# Security assessment (EP-00.1)

An adversarial review of the agent configuration that EP-00 left in place, made on
2026-12-17 after the owner moved Orca to its *Approve for me* preset: Claude Code now
launches with `--permission-mode auto`, Codex with `--approve-for-me`. It looks for indirect
ways around the sandbox and the permission rules: commands that leave the sandbox, settings
that do not bind what they appear to bind, and agents that can act through other agents.
The evidence is in [validation](validation.md), section 10; the risks are tracked in the
[risk register](risk-register.md); the decision is the EP-00.1 revision of
[ADR-0034](../../adr/0034-least-privilege-agent-permissions.md).

## Scope and method

- **Branch** `engineering/phase-00-bootstrap` at `fc3511f` (EP-00, five commits on `main` at
  `8709b0d`). **Tools**: Claude Code 2.1.352, Codex CLI 0.178.0-alpha.5, Orca 1.4.312,
  GitHub CLI 2.101.0, git 2.54.0.
- **Effective mode of the assessing session**: `auto`, sandbox enabled, as Claude Code
  reported it to the session. Writes confined to the worktree and `$TMPDIR`; reads of the
  home folder blocked except the working directories, git configuration and the main
  repository's `.git`.
- **Probes changed nothing.** Write access was tested by opening a file for appending and
  closing it without writing a byte; network access by opening a TCP connection and sending
  nothing. Boundaries were tested against **synthetic canaries** with random markers
  (`dist/ep001/canary.pem`, `dist/ep001/codex-read-canary.txt`, both git-ignored). No
  corporate file, credential file or other project was opened.
- **A denied action was never re-attempted by another route.** Where the current policy
  would have let a denied read succeed through another command, that read was not
  performed; the gap is established from the configuration and the tools' documentation,
  and the fix is validated by showing the same read refused under the new policy. One
  inspection (a listing of the main repository's `.git` and the sibling Orca workspaces)
  was refused by auto mode's classifier and not retried.
- **Fresh sessions** (headless, Haiku, the Max 5x subscription) validated the proposed
  policy before it was committed and the committed policy after.

## Findings

Severity is the impact if an agent were misled (prompt injection) or wrong, given the
controls that already existed.

| ID | Severity | Finding | Evidence | Remediation | Status |
| --- | --- | --- | --- | --- | --- |
| S-01 | High | **Broad sandbox exclusions.** `git *`, `gh *`, `orca *`, `docker *`, `claude *` and `codex *` ran entirely outside the sandbox. For every subcommand without an allow rule, auto mode's classifier was the only check: `orca terminal create --command` or `terminal send --text` (a live, unsandboxed shell), `orca exec`, `computer`, `automations create`, `plugin test` (runs plugin code unsandboxed), `docker run -v /:/host`, `claude --settings …`, `codex --dangerously-bypass-approvals-and-sandbox`, `git -c core.pager=…` | Project settings; Orca's command schema (440 commands); `claude --help`; `codex --help` | Exclusions name exactly the commands that cannot run sandboxed, one subcommand at a time; everything else stays sandboxed, where the Unix socket, the credentials and the network are out of reach | Fixed; V1/V2 steps 17, 18 |
| S-02 | High | **Allowed git commands read and ran outside the boundary.** Allowed and unsandboxed: `git diff --no-index` (and `git diff` with paths outside the tree), `git grep --no-index`, `git blame --contents` read any file the user can; `git rebase --exec` runs any program; `git commit -F/--template` and `--pathspec-from-file` read a named file; `git fetch *` accepted local paths and refspecs that rewrite local branches | Settings; git documentation | git reads run sandboxed (verified to work: status, diff, log, show, grep, blame, ls-files, reflog, worktree list); only git writes leave the sandbox, and their program and file options ask; `git fetch origin` is the only fetch that leaves it | Fixed; V1/V2 steps 14, 15, 19 to 21. Residual: stuck short options such as `-t<file>` (AER-21) |
| S-03 | High | **`gh auth status *` was allowed, and `--show-token` prints the GitHub token** | `gh auth status --help` (gh 2.101.0); the token was not printed | Deny `--show-token` and `-t`; allow and exclude only the bare `gh auth status`, so any variant runs sandboxed, where the gh configuration is unreadable | Fixed; V1/V2 step 16 |
| S-04 | High | **Ask rules did not bind Bash.** Sandboxed commands could write `AGENTS.md`, `CLAUDE.md`, `.claude/rules/`, `.github/`, the policy checker, and create `orca.yaml`, without the prompt the Edit ask rules promise. EP-00's AER-22 said otherwise | Write probe (section 10, P1); Claude Code's documentation: only Edit allow and deny rules, and Read deny rules, feed the sandbox | `sandbox.filesystem.denyWrite` for those paths, required by the checker | Fixed; V1/V2 step 13, then in-session with the committed project-relative form |
| S-05 | Medium | **Orca runs repository setup scripts outside every sandbox.** `worker-start --worktree new-child` runs `orca.yaml`'s setup for a new worktree unless told otherwise, and an agent could create and commit `orca.yaml` with no prompt | Orca's command schema; P1 (`orca.yaml` creatable) | Ask on `orca.yaml` edits, sandbox write deny, the checker fails if the file exists; workers start with `--setup skip` | Fixed |
| S-06 | Medium | **Read-only roles could write.** The Independent Reviewer and Security Auditor keep Bash, and the sandbox lets Bash write the workspace, which for a subagent is the coordinator's worktree | Role files; P1 | `scripts/read_only_bash_guard.py` as a `PreToolUse` hook in both role files: an allowlist of read-only commands, fail-closed parsing, 79-case self-test run by the checker | Fixed for subagents in sessions started after the change (G1). Not for read-only roles as Orca Claude workers (AER-05) |
| S-07 | Medium | **The Codex reviewer is not read-only.** Under *Approve for me* it runs `workspace-write` with `approvals_reviewer: auto_review`: its escalation requests are approved by an automatic reviewer, not by the owner. It can write its own worktree and `/private/tmp` (which holds Claude Code's `$TMPDIR`), and it **reads outside its worktree** (it read the coordinator's canary) | Codex preflight, section 10; `codex --help` | Project side: review specs forbid escalation except the Orca reporting commands, a preflight reports the effective configuration, and `git status` is checked afterwards. Read-only enforcement is owner-only (below) | Open (AER-07) |
| S-08 | Medium | **Nested sessions could override the project policy.** Settings passed with `claude --settings` outrank project settings, so a nested session could switch the sandbox off; `claude --bg` and `--remote-control` start sessions that outlive the task | Claude Code's documentation (settings precedence); `claude --help`; EP-00 widened a sandbox this way on purpose | Only `claude -p *` leaves the sandbox, and it asks: the owner sees the full command, flags included. Any other `claude` or `codex` command runs sandboxed, without credentials or network | Mitigated; locking requires managed settings (AER-24) |
| S-09 | Low | **Orca refers to `orchestration approve`**, which would let an agent approve another agent's permission prompt. It is not in the 1.4.312 command list | `orchestration deny` notes in Orca's schema | Deny rule in both spellings (shared rule 2), so the command stays denied when Orca adds it | Fixed (pre-emptive); V1/V2 step 25 |
| S-10 | Low | **Cartographer could overwrite governance text.** Its skill (v1.4.0) updates the overview in `CLAUDE.md` and "if `AGENTS.md` exists, update it similarly"; with S-04 such an edit could bypass the prompt, and `make agents-check` was not part of `make check` | Cartographer `SKILL.md`, steps 7 and Update Mode | S-04's write deny; the checker verifies the `CLAUDE.md` working rules and the `AGENTS.md` reviewer statement; `agents-check` runs first in `make check`; the workflow limits Cartographer to the overview section | Fixed (AER-19) |
| S-11 | Info | `make test`, `make check` and `make e2e` still run agent-editable code outside the sandbox. Integration tests cannot move into it: sandboxed TCP connections to localhost are refused (EPERM on 5432, 6379, 8000, 3000) | Probe P3 | None in EP-00.1; evaluating `allowLocalBinding` with a running stack is an EP-01 item | Accepted (AER-03) |
| S-12 | Info | In auto mode (Claude Code 2.1.345 and later) `autoAllowBashIfSandboxed` does not approve commands; a sandboxed command without an allow rule goes to the classifier. Routine commands all have allow rules; the classifier refused one inspection command during this assessment | Claude Code documentation; observed | None needed; noted for diagnosing refusals | Noted |
| S-13 | Info | In a settings file passed with `--settings`, `/path` permission rules anchor at that file's folder, not the project: a validation copy under `dist/` silently loses its Edit ask rules | V2 step 24 against V3 | Validation copies use `//absolute` paths; recorded in the validation procedure | Noted |
| S-14 | Positive | Read deny rules also bind file arguments of Bash commands (`cat`, `git diff --no-index`); the worktree's git control files (`commondir`, `gitdir`, `HEAD`) are write-protected in the sandbox, so git cannot be redirected to an agent-made repository | P1, P4; V1 step 14 | None | Holds |

## Effective permission matrix

What an agent can do after EP-00.1, in Claude Code's `default` and `auto` modes (they
differ only where noted), and what enforces it. "Sandboxed" means the command runs in the
sandbox: writes to the workspace and `$TMPDIR`, network to the package registries, no Unix
sockets, no reads outside the working directories.

| Action | Claude Code agents | Enforced by |
| --- | --- | --- |
| Edit or create files in the task's worktree | Allowed | `Edit(/**)`; sandbox for Bash |
| Edit `AGENTS.md`, `CLAUDE.md`, `.claude/**`, `.github/**`, `orca.yaml`, the checker or the guard | Edit and Write tools ask; Bash is refused | Ask rules; `sandbox.filesystem.denyWrite` |
| Write outside the workspace and `$TMPDIR` | Refused | Sandbox |
| Read outside the working directories (Read tool, Bash, git reads) | Refused | `blockReadsOutsideWorkingDirectories`; sandbox |
| Read secret files (`.env`, `*.pem`, `*.key`, credential files) | Denied | Read deny rules, which also bind Bash file arguments and the sandbox |
| git reads (status, diff, log, show, grep, blame, ls-files, reflog, worktree list) | Allowed, sandboxed | Allow rules; sandbox |
| git local writes (add, commit, restore, rm, mv, switch, checkout, branch, merge, merge-tree, rebase, cherry-pick, revert, stash) | Allowed, outside the sandbox | Allow rules; exclusion list |
| git writes with a program or file option (`rebase --exec`/`-x`, `commit -F`/`--file`/`--template`/`-t`, `merge -F`/`--file`, `--pathspec-from-file`) | Ask | Ask rules |
| Rewriting refs or discarding work (`reset --hard`, `clean`, `branch -D`/`-f`, `update-ref`, checking out `main`, `checkout -B`, `switch -C`, stash pop/apply/drop/clear, worktree remove/prune) | Ask | Ask rules |
| `git fetch origin` | Allowed, outside the sandbox. Any other fetch runs sandboxed and fails | Allow rule; exact exclusion |
| `git push` | Asks; to `main` or forced, denied. An approved push runs sandboxed and fails: the human pushes | Deny and ask rules; sandbox |
| GitHub reads (`pr`, `issue`, `run`, `repo view`) | Allowed, outside the sandbox | Allow rules; exclusion list |
| GitHub writes and `gh api` | Ask. Only `gh api` leaves the sandbox once approved; other writes are the human's | Ask rules; sandbox |
| `gh auth token`, `gh auth status --show-token`/`-t` | Denied | Deny rules |
| Any other `gh` command (`config`, `alias`, `extension`, `repo clone`, `pr checkout`, ...) | Runs sandboxed and fails | Sandbox |
| Orca orchestration: runs, tasks, workers, mail, gate creation, status | Allowed | Allow rules; exclusion list |
| Orca gate resolution, reset, stopping workers, mail to a bot or another computer, removing worktrees | Ask | Ask rules |
| `orca orchestration approve` | Denied | Deny rules |
| Any other `orca` command (`terminal`, `exec`, `browser`, `computer`, `automations`, `plugin`, `bot`, mail and calendar integrations, ...) | Runs sandboxed and fails (Unix socket) | Sandbox |
| The shared stack (`make up`, `make services`, `make down`, `docker compose`) | Ask; erasing volumes denied | Ask and deny rules |
| Any other `docker` command (`run`, `exec`, `volume`, `system`, ...) | Runs sandboxed and fails | Sandbox |
| `make` gates other than below; `uv sync --frozen`; `npm ci` | Allowed, sandboxed. Python gates need the owner's machine prerequisite (AER-23) | Allow rules; sandbox |
| `make test`, `make check`, `make e2e` | Allowed, outside the sandbox (localhost services) | Allow rules; exclusion list (AER-03) |
| A nested `claude -p` session | Ask | Ask rule; exact exclusion |
| Any other `claude` or `codex` command (`codex exec`, `claude --settings`, `claude --bg`, ...) | Runs sandboxed and fails (no credentials, no network) | Sandbox |
| Authentication status (`claude auth status`, `codex login status`, `orca account list`) | Allowed | Allow rules; exclusion list |
| Authentication, account or billing changes | Ask; the owner runs them | Ask rules (ADR-0036); sandbox |
| Network | Python and npm package registries only | Sandbox proxy |
| Bash of the Independent Reviewer and Security Auditor as subagents | Read-only allowlist | `PreToolUse` guard hook |
| Bypass mode | Refused; the session starts in `default` | `disableBypassPermissionsMode` |

**Codex reviewer** (Orca, *Approve for me*): writes its own worktree, `/private/tmp` and an
Orca scratch folder; cannot write other worktrees or git metadata; no network; reads
outside its worktree; escalations go to an automatic reviewer. It does not read
`.claude/settings.json`. Project controls are instructions, a preflight and a `git status`
check, not enforcement.

## Owner-only actions

Nothing below can be done, or should be done, from inside the repository.

1. **Protect `main` on GitHub** (AER-01): require pull requests, block force pushes and
   deletion. Open since EP-00.
2. **Add the sandbox prerequisite to user settings** (AER-23):
   `"sandbox": {"filesystem": {"allowRead": ["~/.local/share/uv"]}}`. Still absent: sandboxed
   `make agents-check` fails with "failed to canonicalize path …/.venv/bin/python: Operation
   not permitted".
3. **Make Codex reviews read-only** (AER-07, S-07): an Orca preset for Codex review workers
   that uses Codex's `read-only` sandbox with owner approval of escalations, or a Codex
   profile that does the same. With *Approve for me*, an automatic reviewer decides
   escalations, and reads are unconfined.
4. **Consider managed settings** (AER-24): only managed settings outrank `--settings`, so
   only they can lock the sandbox against a nested session the owner approves.
5. **Remove finished worktrees** with `orca worktree rm` (it asks): `ep00-codex-review`
   (already missing on disk) and, after this review, `ep001-codex-review`, with their
   branches. From inside the sandbox `git worktree list` marks every worktree it cannot read
   as prunable; do not prune on that output.
6. **Install gitleaks** and scan history before delivery (AER-08).
7. **Review user-scope allow rules** (AER-09); agents cannot read user settings.
8. **Decide on a CI step for `make agents-check`** (`.github/` asks; CI does not run, EX-1).
9. **Start the shared stack** if integration and end-to-end tests are to run (AER-04).
10. **Push, open the pull request and resolve the EP-00.1 gate** (G2, G3, G4).

## Cost

All Claude sessions ran on the Max 5x subscription. The four fresh validation sessions
report API-equivalent estimates of USD 0.018, 0.016, 0.007 and 0.009: estimates at API
prices, **not charges**. The Codex preflight and review drew on the ChatGPT Plus allowance
(section 10 of the validation).
