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

## Architectural review decision (2026-12-17)

**EP-00.1 is conditionally accepted for a controlled pilot.** The acceptance does not
authorise production readiness, a push or a merge, and no further broad
permission-hardening cycle is to start. Codex is not used autonomously until S-07 is
resolved. The Orca decision gate `gate_985a29816919` stays with the owner.

Unresolved security risks at acceptance, all carried by the [risk register](risk-register.md):

| Risk | Unresolved part | Who can close it |
| --- | --- | --- |
| AER-01 | `main` has no branch protection | Owner (GitHub) |
| AER-07, S-07 | The Codex reviewer runs `workspace-write`, an automatic reviewer approves its escalations, and it reads outside its worktree | Owner (Orca preset or Codex profile) |
| AER-22 | git writes can bring back an older policy (pathspec patterns, branch switches, whole-tree checkouts); settings reload into running sessions | Owner (managed settings) |
| AER-24 | An approved nested `claude -p` can carry `--settings` that outrank the project | Owner (managed settings); read every such prompt |
| AER-23 | The sandbox cannot run the project's Python until the user-level `allowRead` exists | Owner (one line in user settings) |
| AER-08 | No secret scan runs anywhere (gitleaks not installed, CI locked) | Owner |
| AER-09 | User-scope allow rules are unverified: agents cannot read user settings | Owner |
| AER-03 | `make test`, `make check` and `make e2e` run repository code outside the sandbox | Accepted; EP-01+ (`allowLocalBinding` evaluation) |
| AER-05 | Read-only roles started as Orca Claude workers are full sessions without the guard | Accepted; run Claude reviews as subagents, or verify with `git status` |
| AER-21 | The option guard and the read-only guard are hooks: a user-level `disableAllHooks` or a `--bare` session disables them | Accepted; owner keeps hooks enabled |
| AER-25, S-15 | Orca's file flags (`--body-file`, `--spec-file`, ...) read outside the sandbox | Accepted; EP-01+ |
| AER-17 | Excluded commands are not covered by the read block | Accepted |
| AER-10 | Prompt injection | Accepted by nature |
| Review | The last fixes (`fa71b87` onward) were verified by the coordinator, not by a third Codex pass | Owner's choice |

## Findings

Severity is the impact if an agent were misled (prompt injection) or wrong, given the
controls that already existed.

| ID | Severity | Finding | Evidence | Remediation | Status |
| --- | --- | --- | --- | --- | --- |
| S-01 | High | **Broad sandbox exclusions.** `git *`, `gh *`, `orca *`, `docker *`, `claude *` and `codex *` ran entirely outside the sandbox. For every subcommand without an allow rule, auto mode's classifier was the only check: `orca terminal create --command` or `terminal send --text` (a live, unsandboxed shell), `orca exec`, `computer`, `automations create`, `plugin test` (runs plugin code unsandboxed), `docker run -v /:/host`, `claude --settings …`, `codex --dangerously-bypass-approvals-and-sandbox`, `git -c core.pager=…` | Project settings; Orca's command schema (440 commands); `claude --help`; `codex --help` | Exclusions name exactly the commands that cannot run sandboxed, one subcommand at a time; everything else stays sandboxed, where the Unix socket, the credentials and the network are out of reach | Fixed; V1/V2 steps 17, 18 |
| S-02 | High | **Allowed git commands read and ran outside the boundary.** Allowed and unsandboxed: `git diff --no-index` (and `git diff` with paths outside the tree), `git grep --no-index`, `git blame --contents` read any file the user can; `git rebase --exec` runs any program; `git commit -F/--template` and `--pathspec-from-file` read a named file; `git fetch *` accepted local paths and refspecs that rewrite local branches | Settings; git documentation | git reads run sandboxed (verified to work: status, diff, log, show, grep, blame, ls-files, reflog, worktree list, stash list and show); only git writes leave the sandbox. Their program and file options ask, written as the shortest prefix git accepts (`--fil`, `--te`, `--ex`, `--pathspec-f`; git takes abbreviations); `git fetch origin` is the only fetch that leaves it | Fixed after the review (R-1, abbreviations); V1/V2 steps 14, 15, 19 to 21; V4. Residual: stuck short options such as `-t<file>` (AER-21) |
| S-03 | High | **`gh auth status *` was allowed, and `--show-token` prints the GitHub token** | `gh auth status --help` (gh 2.101.0); the token was not printed | Deny `--show-token` and any `-…t` cluster (`-t`, `-at`); allow and exclude only the bare `gh auth status`, so any variant runs sandboxed, where the gh configuration is unreadable | Fixed (cluster form after review R-6); V1/V2 step 16; V4 step 11 |
| S-04 | High | **Ask rules did not bind Bash.** Sandboxed commands could write `AGENTS.md`, `CLAUDE.md`, `.claude/rules/`, `.github/`, the policy checker, and create `orca.yaml`, without the prompt the Edit ask rules promise. EP-00's AER-22 said otherwise. The review added (R-2): git writes, which run outside the sandbox, can rewrite them too, for example `git checkout <old> -- .claude/settings.json` | Write probe (section 10, P1); Claude Code's documentation: only Edit allow and deny rules, and Read deny rules, feed the sandbox; review R-2 | `sandbox.filesystem.denyWrite` for those paths; `git checkout`, `restore`, `rm` and `mv` naming any of them ask; both required by the checker | Fixed for sandboxed commands (V1/V2 step 13, in-session). For git writes, which run outside the sandbox, the asks are a **tripwire, not a control**: they catch commands that name a governance file (V4 steps 5 to 7), but git resolves pathspec patterns itself (`git checkout <old> -- 'AGENTS.m[d]'`, re-verification), and whole-tree operations (switching branches, merging, rebasing, `checkout <rev> -- .`) change them too. **Open:** only managed settings (owner) lock the policy against the repository it lives in |
| S-05 | Medium | **Orca runs repository setup scripts outside every sandbox.** `worker-start --worktree new-child` runs `orca.yaml`'s setup for a new worktree unless told otherwise, and an agent could create and commit `orca.yaml` with no prompt | Orca's command schema; P1 (`orca.yaml` creatable) | Ask on `orca.yaml` edits, sandbox write deny, the checker fails if the file exists; workers start with `--setup skip` | Fixed |
| S-06 | Medium | **Read-only roles could write.** The Independent Reviewer and Security Auditor keep Bash, and the sandbox lets Bash write the workspace, which for a subagent is the coordinator's worktree | Role files; P1 | `scripts/read_only_bash_guard.py` as a `PreToolUse` hook in both role files: an allowlist of read-only commands; refuses shell operators, `$` and backtick expansions, braces, unquoted filename patterns and a word-initial `~`; matches forbidden options inside short-option clusters and as abbreviations; `uniq` only with a fixed set of flags; 94-case self-test run by the checker, which also requires the hook block verbatim as the role's only `hooks:` key, with nothing added after it | Fixed for subagents in sessions started after the change (G1), after the review's R-3 to R-5 and the re-verification. Not for read-only roles as Orca Claude workers (AER-05). The guard is an allowlist over a shell it parses itself: a parsing gap is possible, and the self-test is its regression record |
| S-07 | Medium | **The Codex reviewer is not read-only.** Under *Approve for me* it runs `workspace-write` with `approvals_reviewer: auto_review`: its escalation requests are approved by an automatic reviewer, not by the owner. It can write its own worktree and `/private/tmp` (which holds Claude Code's `$TMPDIR`), and it **reads outside its worktree** (it read the coordinator's canary) | Codex preflight, section 10; `codex --help` | Project side: review specs forbid escalation except the Orca reporting commands, a preflight reports the effective configuration, and `git status` is checked afterwards. Read-only enforcement is owner-only (below) | Open (AER-07) |
| S-08 | Medium | **Nested sessions could override the project policy.** Settings passed with `claude --settings` outrank project settings, so a nested session could switch the sandbox off; `claude --bg` and `--remote-control` start sessions that outlive the task | Claude Code's documentation (settings precedence); `claude --help`; EP-00 widened a sandbox this way on purpose | Only `claude -p *` leaves the sandbox, and it asks: the owner sees the full command, flags included. Any other `claude` or `codex` command runs sandboxed, without credentials or network | Mitigated; locking requires managed settings (AER-24) |
| S-09 | Low | **Orca refers to `orchestration approve`**, which would let an agent approve another agent's permission prompt. It is not in the 1.4.312 command list | `orchestration deny` notes in Orca's schema | Deny rule in both spellings (shared rule 2), so the command stays denied when Orca adds it | Fixed (pre-emptive); V1/V2 step 25 |
| S-10 | Low | **Cartographer could overwrite governance text.** Its skill (v1.4.0) updates the overview in `CLAUDE.md` and "if `AGENTS.md` exists, update it similarly"; with S-04 such an edit could bypass the prompt, and `make agents-check` was not part of `make check` | Cartographer `SKILL.md`, steps 7 and Update Mode | S-04's write deny; the checker verifies the `CLAUDE.md` working rules and the `AGENTS.md` reviewer statement; `agents-check` runs first in `make check`; the workflow limits Cartographer to the overview section | Fixed (AER-19) |
| S-11 | Info | `make test`, `make check` and `make e2e` still run agent-editable code outside the sandbox. Integration tests cannot move into it: sandboxed TCP connections to localhost are refused (EPERM on 5432, 6379, 8000, 3000) | Probe P3 | None in EP-00.1; evaluating `allowLocalBinding` with a running stack is an EP-01 item | Accepted (AER-03) |
| S-12 | Info | In auto mode (Claude Code 2.1.345 and later) `autoAllowBashIfSandboxed` does not approve commands; a sandboxed command without an allow rule goes to the classifier. Routine commands all have allow rules; the classifier refused one inspection command during this assessment | Claude Code documentation; observed | None needed; noted for diagnosing refusals | Noted |
| S-13 | Info | In a settings file passed with `--settings`, `/path` permission rules anchor at that file's folder, not the project: a validation copy under `dist/` silently loses its Edit ask rules | V2 step 24 against V3 | Validation copies use `//absolute` paths; recorded in the validation procedure | Noted |
| S-14 | Positive | Read deny rules also bind file arguments of Bash commands (`cat`, `git diff --no-index`); the worktree's git control files (`commondir`, `gitdir`, `HEAD`) are write-protected in the sandbox, so git cannot be redirected to an agent-made repository | P1, P4; V1 step 14 | None | Holds |
| S-15 | Low | **Orca's file flags read outside the sandbox.** `orca orchestration` runs outside it, and its `--body-file`, `--spec-file`, `--note-file` and `--file` read any file the user can and deliver it to a local agent | Orca's command schema; noted by the review | None in EP-00.1: path patterns cannot cover quoting and variables, and a partial list would overstate the control | Accepted; EP-01: a hook that resolves these arguments against the workspace (AER-25) |
| S-16 | Info | **Ask rules match the whole command text,** so a branch name containing a governance file name prompts for `git checkout`, `restore`, `rm` or `mv` | Review; Claude Code's matching rules | Accepted as extra prompts, never a wider permission | Noted |
| S-17 | Medium | **Routine commits prompted the owner.** The effective rule was `Bash(git commit *-F*)` in `permissions.ask` (from `a4caa8e`), with its siblings `*--fil*`, `*--te*`, `*-t *`, `git *--pathspec-f*`, `git merge *-F*`/`*--fil*` and `git rebase *-x*`/`*--ex*`: a pattern matches the whole command, message text included. Claude Code's standard commit form, `-m "$(cat <<'EOF' …)"`, never leaves the sandbox (command substitution) and fails on `index.lock`, and the natural fallback, `-F <file>`, always matched | Controlled experiment (section 10, D1/D2): the same two commits refused under the committed policy, run with only `Bash(git commit *-F*)` removed | The nine text-matching asks replaced by `scripts/git_option_guard.py`, a project `PreToolUse` hook that reads the arguments as the shell splits them and asks only for `rebase --exec` or a file option outside the project or on a secret file; commit messages are values and never prompt. `make agents-check` holds a list of routine commands that must match an allow rule and no ask or deny rule. The rules file tells agents to commit with quoted `-m` arguments, each git write as its own call. **The same defect in Orca mail**, found by the Orca validation (V6): `Bash(orca orchestration send *--on*)` and `*bot*` (EP-00) matched report bodies, so a worker's `worker_done` that said `git log --oneline` waited for the owner, and any mention of "bottleneck" would have too. The guard now reads Orca arguments as well (`--on`, `--on-client`, `--to bot:…`, `--environment` other than `local`, in every orchestration command that takes them, not only `send`), and the two text rules are gone | Fixed; validated in fresh Orca Auto workers (section 10, V6, V7) |

## Independent review

Codex reviewed `fc3511f..637897e` through Orca after a preflight of its own configuration
([validation](validation.md), section 10) and returned **request changes** with six
findings. All six were confirmed against the files before triage, and all were fixed;
the review's evidence also found three related bypasses, fixed in the same change.

| Finding | Severity | Triage | Fix |
| --- | --- | --- | --- |
| R-1 `git stash show --output=` ran outside the sandbox under the `git stash *` exclusion | Blocker | Confirmed (`git stash show -h` lists diff options) | Only the stash write forms are excluded; `stash list` and `stash show` run sandboxed (V4 steps 2, 3) |
| R-2 Excluded git writes rewrite governance files (`git checkout fc3511f -- .claude/settings.json`) | Major | Confirmed | Ask on `checkout`, `restore`, `rm`, `mv` naming a governance file (V4 steps 5 to 7); the whole-tree residual recorded in S-04 and AER-22, with managed settings as the owner's lock |
| R-3 `sort -ro out in` passed the guard and wrote a file | Major | Confirmed; also `sort --outp=`, `git grep -iOcat`, `git diff --ext` | Forbidden options are matched inside short clusters and as abbreviations |
| R-4 `sort *` passed the guard; the shell expanded it into `sort -o …` | Major | Confirmed | Every unquoted `*`, `?` and `[` is refused |
| R-5 The checker accepted the guard moved to `PostToolUse` behind a comment | Major | Confirmed (reproduced as fault u) | The hook block must appear verbatim as the role's only `hooks:` key; `disableAllHooks` is refused |
| R-6 `gh auth status -at` escaped the `*-t*` deny | Minor | Confirmed; the bare-command exclusion still kept it sandboxed | Deny `*-*t*`; the checker comment corrected |
| Related: git accepts abbreviated long options (`--fil`, `--te`), so `*--file*` and `*--template*` asks could be bypassed | Major | Found while verifying R-1 | Asks written as the shortest accepted prefix (V4 steps 8 to 10) |

**Re-verification** of the fixes (`637897e..95c80c3`, same Codex session): R-1, R-4 and
R-6 fixed; R-3 fixed for every reported form; **request changes** on three points, each
reproduced by the coordinator and handled in the final commit:

| Point | Triage | Handling |
| --- | --- | --- |
| R-2 is wider than recorded: `git checkout fc3511f -- 'AGENTS.m[d]'` matches no ask, and git resolves the pattern to `AGENTS.md` | Confirmed (`git ls-files -- 'AGENTS.m[d]'` prints `AGENTS.md`) | Not fixable with rule patterns: S-04 and AER-22 now call the asks a tripwire and the risk open, with managed settings as the owner's lock |
| R-5: a blank line after the guard block, then an indented `async: true`, passed the structural check; an asynchronous hook cannot block | Confirmed | The first non-blank line after the block must be a top-level key (fault z) |
| New: `uniq - -out` passed the guard and wrote `-out` | Confirmed | `uniq` accepts only a fixed set of flags |
| Documentation said the guard refuses expansions, but `cat ~` passed | Confirmed | A word-initial `~` is refused; the claim names what is refused |

The coordinator verified these last fixes with the guard's self-test (94 of 94), the
checker and the fault script, not with a third Codex pass: whether to spend Plus allowance
on one is left to the owner at acceptance.

The review also confirmed as sound: the exact `git fetch origin` and `gh auth status`
exclusions, the asks behind the `gh api`, `orca worktree rm` and `claude -p` exclusions,
and the fault injection a to t. It did not exercise Orca's subcommand options, git
editor and merge-driver configuration, or `gh` browser and pager behaviour; this
assessment does not certify those either.

## Effective permission matrix

What an agent can do after EP-00.1, in Claude Code's `default` and `auto` modes (they
differ only where noted), and what enforces it. "Sandboxed" means the command runs in the
sandbox: writes to the workspace and `$TMPDIR`, network to the package registries, no Unix
sockets, no reads outside the working directories.

| Action | Claude Code agents | Enforced by |
| --- | --- | --- |
| Edit or create files in the task's worktree | Allowed | `Edit(/**)`; sandbox for Bash |
| Edit `AGENTS.md`, `CLAUDE.md`, `.claude/**`, `.github/**`, `orca.yaml`, the checker or the guard | Edit and Write tools ask; sandboxed Bash is refused. git writes run outside the sandbox and **can change them** (pathspec patterns, branch switches, merges, `checkout <rev> -- .`); commands that name them literally ask, as a tripwire (S-04, open) | Ask rules; `sandbox.filesystem.denyWrite`; managed settings would be needed |
| Write outside the workspace and `$TMPDIR` | Refused | Sandbox |
| Read outside the working directories (Read tool, Bash, git reads) | Refused | `blockReadsOutsideWorkingDirectories`; sandbox |
| Read secret files (`.env`, `*.pem`, `*.key`, credential files) | Denied | Read deny rules, which also bind Bash file arguments and the sandbox |
| git reads (status, diff, log, show, grep, blame, ls-files, reflog, worktree list, stash list and show) | Allowed, sandboxed | Allow rules; sandbox |
| git local writes (add, commit, restore, rm, mv, switch, checkout, branch, merge, merge-tree, rebase, cherry-pick, revert, the stash write forms) | Allowed, outside the sandbox | Allow rules; exclusion list |
| Committing with quoted `-m` messages, whatever their text, or with `-F` on a file inside the worktree | Allowed, outside the sandbox, no prompt | Allow rule; exclusion list; git option guard; routine-command check |
| Committing with `-m "$(cat <<'EOF' …)"` | Runs sandboxed and fails (`index.lock`); agents are told to use `-m` | Sandbox |
| `rebase --exec`/`-x`, or a file option (`commit -F`/`--file`/`-t`/`--template`, `merge -F`/`--file`, `--pathspec-from-file`, also clustered, attached or abbreviated) naming a path outside the project, a secret file, or a `$`/`~` path | Ask | Git option guard (`PreToolUse` hook) |
| Rewriting refs or discarding work (`reset --hard`, `clean`, `branch -D`/`-f`, `update-ref`, checking out `main`, `checkout -B`, `switch -C`, stash pop/apply/drop/clear, worktree remove/prune) | Ask | Ask rules |
| `git fetch origin` | Allowed, outside the sandbox. Any other fetch runs sandboxed and fails | Allow rule; exact exclusion |
| `git push` | Asks; to `main` or forced, denied. An approved push runs sandboxed and fails: the human pushes | Deny and ask rules; sandbox |
| GitHub reads (`pr`, `issue`, `run`, `repo view`) | Allowed, outside the sandbox | Allow rules; exclusion list |
| GitHub writes and `gh api` | Ask. Only `gh api` leaves the sandbox once approved; other writes are the human's | Ask rules; sandbox |
| `gh auth token`, `gh auth status --show-token`, `-t` or a cluster with `t` | Denied | Deny rules |
| Any other `gh` command (`config`, `alias`, `extension`, `repo clone`, `pr checkout`, ...) | Runs sandboxed and fails | Sandbox |
| Orca orchestration: runs, tasks, workers, mail, gate creation, status | Allowed | Allow rules; exclusion list |
| Orca gate resolution, reset, stopping workers, removing worktrees | Ask | Ask rules |
| Orca mail or workers aimed at a bot (`--to bot:…`), another computer (`--on`, `--on-client`) or another Orca environment | Ask; mail bodies never prompt | Git option guard (`PreToolUse` hook) |
| `orca orchestration approve` | Denied | Deny rules |
| Any other `orca` command (`terminal`, `exec`, `browser`, `computer`, `automations`, `plugin`, `bot`, mail and calendar integrations, ...) | Runs sandboxed and fails (Unix socket) | Sandbox |
| Shared stack status: exactly `docker compose ps`, `ps -a`, `ps --all`, `version` | Allowed, outside the sandbox (Unix socket); read-only | Exact allow rules; exclusion list (EP-03.1) |
| The shared stack otherwise (`make up`, `make services`, `make down`, every other `docker compose` subcommand, any global option, `ps` with a file or project option) | Ask; erasing volumes denied | Ask and deny rules, one per subcommand; the checker requires them (`GATED_COMMANDS`). A subcommand Compose adds later is not named and goes to the auto-mode classifier |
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
4. **Consider managed settings** (AER-22, AER-24): only managed settings outrank
   `--settings` and cannot be changed by a git operation in the repository, so only they
   can lock the security-critical part of the policy (denies, exclusions, `denyWrite`)
   against a nested session or a whole-tree checkout of an older policy.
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

All Claude sessions ran on the Max 5x subscription. The five fresh validation sessions
report API-equivalent estimates of USD 0.018, 0.016, 0.007, 0.009 and 0.009: estimates at
API prices, **not charges**. The Codex preflight and review drew on the ChatGPT Plus allowance
(section 10 of the validation).
