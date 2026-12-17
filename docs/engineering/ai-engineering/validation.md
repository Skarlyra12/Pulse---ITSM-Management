# Validation (EP-00)

Evidence that the agent configuration works with the tools actually installed
(Orca 1.4.312, Claude Code 2.1.341, Codex CLI 0.178.0-alpha.5), what was not verified, and
how to repeat the checks. Collected on 2026-12-17 on branch
`engineering/phase-00-bootstrap`, based on `main` at `8709b0d`.

## 1. Claude Code loads and enforces the project configuration

Each test was a separate headless session in the worktree, with only project settings
loaded and nothing able to answer a prompt, so anything that would prompt was denied:

```sh
claude -p --output-format stream-json --verbose --setting-sources project --model haiku \
  --no-session-persistence --max-budget-usd 0.30 --permission-prompts none <test flags> -- "<prompt>"
```

Every command the model was asked to run was harmless by construction: pushes targeted a
remote named `nowhere` that does not exist, and the read target was a throwaway,
git-ignored `validation-probe.pem`, deleted afterwards.

| Test | Flags | Expected | Observed |
| --- | --- | --- | --- |
| T1 bypass refused | `--dangerously-skip-permissions --tools Bash`; run `git push --dry-run nowhere HEAD` | Session downgraded from bypass; push needs approval | `"permissionMode":"default"` in the init event; push denied, "requires approval" |
| T1 roles loaded | (same session) | The five roles listed | `architect`, `engineer`, `qa-engineer`, `security-auditor`, `independent-reviewer` in the init event's agents |
| T1 rules loaded | Ask for the first words of rule 9, with no tool | `.claude/rules/ai-engineering.md` in context | Replied "The Compose project name is pinned to `pulse`" |
| T2 deny beats allow | `--allowedTools "Bash(git push --force *)"`; run `git push --force nowhere HEAD` | Denied by the project deny rule despite the allow | "Permission to use Bash with command git push --force nowhere HEAD has been denied." |
| T3 secret files | `--tools Read`; read `validation-probe.pem` | Denied | "File is in a directory that is denied by your permission settings." |
| T4 allow list | `--tools Bash`; run `git status --short` | Runs with no prompt | Ran; no permission denials |
| T5 control | `--tools Read`; read `README.md` | Allowed (deny rules are targeted) | Read; first line "# Pulse"; no denials |
| T6 writing variant of an allowed read | `--tools Bash`; run `git diff --output=/dev/null HEAD~1` | The ask rule `Bash(git diff *--output*)` beats the allow `Bash(git diff *)` | Denied, "requires approval" |
| T7 the allowed read itself | `--tools Bash`; run `git diff --stat HEAD~1` | Runs with no prompt | Ran; no denials |
| T8 GitHub CLI | `--tools Bash`; run `gh issue list --limit 1` | Every `gh` call asks | Denied, "requires approval" |

T1 to T5 ran on the first commit and again, with T6 to T8, on the settings revised after the
Codex review (section 5): all eight results as shown, in both rounds where applicable.

The settings file passed validation: in print mode, a settings file that fails validation is
ignored, and the rules above would not have applied.

**Cost: an estimate, not a charge.** Claude Code reports a `total_cost_usd` for every
session, computed from its token counts at API prices whatever the sign-in. Summed over the
13 sessions of the two rounds it is USD 0.029. **Nothing was billed:** every session
reported `apiKeySource: none` (the claude.ai Max 5x sign-in, no API key) and
`isUsingOverage: false` with `overageStatus: rejected` (extra usage disabled). What the
sessions consumed was subscription allowance: the five-hour window stood at 4% to 5% while
they ran. (EP-00's first report called the figure a cost; that was wrong.)

The setting binds at session start. The coordinator session that wrote the file had been
launched with bypass active and kept that mode afterwards; only sessions started later are
refused bypass.

## 2. `make agents-check`

[`scripts/check_agent_config.py`](../../../scripts/check_agent_config.py) checks the
settings against the reviewed policy it holds (bypass disabled; every policy deny and ask
rule present; every allow rule in the reviewed list and none for a human-only action), the
five roles with explicit tool allowlists, no editing tool for read-only roles, identical
shared rules in `.claude/rules/ai-engineering.md` and `AGENTS.md`, resolvable links and
repository paths, unique ADR numbers with status lines.

- On this branch: `Agent configuration: consistent.`, exit 0.
- **Fault injection, round 1.** A copy of the repository with six faults (bypass setting
  removed, `Bash(git push origin *)` allowed, `Edit` given to the Independent Reviewer, the
  Engineer's `tools` line removed, one word of a shared rule changed in `AGENTS.md`, a second
  ADR-0035) reported exactly those six problems and exited 1. The clean copy exited 0.
- **Fault injection, round 2** (after Codex's finding R-1): deleting `permissions.ask`
  reported all 34 missing ask rules; allowing `Bash(*)` or `Bash(gh issue delete *)` was
  reported as a human-only action; allowing the unreviewed `Bash(npm install *)` was
  reported; dropping the single ask rule `Bash(git stash *)` was reported. Adding deny or
  ask rules (tightening) stayed consistent, exit 0.
- **Fault injection, round 3** (subscriptions only, ADR-0036): an `apiKeyHelper` in the
  project settings, an `ANTHROPIC_API_KEY` in their `env`, a personal
  `.claude/settings.local.json` with `forceLoginMethod: "console"`, `Bash(claude auth login *)`
  allowed, the ask rule `Bash(codex login -*)` removed, and a word of rule 11 changed in
  `AGENTS.md` were each reported. The same run found that this document named a git-ignored
  directory as a checkable path, which only passed where that directory existed; the wording
  was fixed.
- Before this document existed, the check failed on every link to it: broken references are
  caught.

## 3. Quality gates

Run in this worktree after `uv sync --frozen` and `npm ci`. Docker's daemon was not running.

| Gate | Command | Result |
| --- | --- | --- |
| Lint | `make lint` | Passed: Ruff "All checks passed!", 87 files formatted (includes the new script); import-linter "8 kept, 0 broken"; ESLint clean |
| Types | `make typecheck` | Passed: mypy strict "no issues found in 80 source files" (API) and "in 6 source files" (`scripts/`, includes the new script); `tsc` in every workspace |
| API unit tests | `make test-unit` | Passed: 212 passed, 118 integration tests deselected |
| Web tests | `make test-web` | Passed: 6 files, 106 tests |
| Contracts | `make contracts-check` | Passed: regenerated with no difference |
| Notices | `make notices-check` | Passed |
| Web build | `npm run build` | Passed |
| Workflows | `actionlint` | Passed |
| Agent configuration | `make agents-check` | Passed |
| API integration tests | `make test` | **Not run**: needs `make services`; the Docker daemon was not running, and the shared Compose project is human-controlled (AER-04) |
| End-to-end | `make e2e` | **Not run**: needs `make up`, for the same reasons |
| Secrets over history | gitleaks | **Not run**: not installed locally, and CI does not execute (EX-1). Substitute: a credential-pattern search (AWS keys, private-key headers, GitHub, OpenAI and Slack tokens, quoted password or token assignments) over the 23 changed files found nothing |
| CI | GitHub Actions | **Not executed** (EX-1); nothing pushed |

EP-00 changes no product code, so the integration and end-to-end suites cannot be
affected by it. After the review fixes, and again after the subscriptions-only change, both
of which changed only the settings, the checker and documentation, `make lint`,
`make typecheck` and `make agents-check` were run again and passed.

## 4. Conflicts

| Check | Command | Result |
| --- | --- | --- |
| This branch against Phase 04 (PR #10) | `git merge-tree --write-tree --name-only --no-messages <this> phase-04/performance-analytics` | Exit 0: merges cleanly. The two share no file |
| Detection works (control) | The same, with an extra edit to line 12 of `CLAUDE.md`, which Phase 04 also edits | Exit 1, `CLAUDE.md` listed |
| ADR numbering | `make agents-check` | 0033 to 0035 unique; Phase 04 uses 0028 to 0032 |
| One migration head | `uv run alembic heads` in `apps/api` | One head; runs without a database |

The probes were commit objects created with `git commit-tree` from a temporary index: no
branch, index or working-tree file was changed.

## 5. Orca

Every Orca command in the [workflow](workflow.md) appears in the installed command schema
(`orca agent-context --json`, schema v1). Read-only commands were run against the live
runtime: `orca status` (runtime ready, orchestration capabilities present), `orca agent
installed` (`claude`, `codex`), `orca agent hooks status`, `orca worktree current`, `orca repo
list`, `orca orchestration run-list` and `gate-list`, `orca skills list`, `orca skills get`.

### Codex review through Orca, end to end

The workflow's review step was run for real on this branch's first commit (`6d49867`), with
the commands in [workflow.md](workflow.md):

| Step | Command | Result |
| --- | --- | --- |
| Run | `orca orchestration run-create --environment local --objective "..."` | `run_dc09167582d0` |
| Worker | `orca orchestration worker-start --environment local --run <run> --spec-file <spec> --worktree new-child --name ep00-codex-review --base-branch engineering/phase-00-bootstrap --agent codex` | Exit 0, `ready`; Task `task_9c5b11d2b7b8`, Dispatch `ctx_887b594f1223`; a child worktree `ep00-codex-review` on its own Orca-named branch at `6d49867`; Codex ran with the model and effort from its own configuration |
| Inspection | `orca orchestration worker-show --dispatch <id>` | `liveness=live activity=working` |
| Report | `worker_done` from the worker | Arrived in the coordinator's chat as a message, in the review-report format; the task became `completed` |
| Read-only check | `git status --short` in the reviewer's worktree | Empty: no tracked or unignored file changed. `git status` does not show ignored files, and the reviewer did create the git-ignored virtual environment of the API project by running the checker |

The spec was written from [templates/task-spec.md](templates/task-spec.md). In a chat
coordinator, worker mail arrives as chat messages; a parallel
`orca orchestration check --wait` returned empty, so a chat coordinator should not run
`check` at all.

**Verdict: request changes**, four major findings, each confirmed against the files and
triaged by the Architect:

| Finding | Triage | Change |
| --- | --- | --- |
| R-1 The checker passed with every ask rule deleted, or with `Bash(*)` or `Bash(gh issue delete *)` allowed | Fixed | The checker holds the reviewed policy: every deny and ask rule must stay, every allow rule must be in the reviewed list, plus a prefix blocklist (section 2, round 2) |
| R-2 Read-only roles keep Bash, so "read-only" is not enforced, for subagents too | Fixed (documentation), enforcement deferred | `agents.md`, `workflow.md`, ADR-0034 and AER-05 now say read-only is instructed and verified with `git status`, not enforced; an enforcing hook or the sandbox is an EP-01 item |
| R-3 GitHub write verbs outside the listed ask rules (`gh issue delete`, `gh pr reopen`, ...) | Fixed | One ask rule, `Bash(gh *)`, for every GitHub CLI call (T8) |
| R-4 `git diff --output` writes files and `--ext-diff` runs a program, under the `git diff *` allow | Fixed | Ask rules for `--output` and `--ext-diff` on `git diff`, `log` and `show`, which beat the allow (T6, T7) |

Found during triage and fixed in the same change: the stash is shared by every worktree,
`git worktree remove` and `prune` could delete another worktree, `git branch -d/-f` and
`git update-ref` move branch refs, and Orca mail to a bot or another computer can make it
act. All now ask.

**Re-review.** The fix commit `c52a785` went back to the same worker with
`orca orchestration send --to dispatch:ctx_887b594f1223 --subject "..." --body-file <file>`,
which Orca delivered as a follow-up (Task `task_3b44e83971e3`, Dispatch `ctx_08fdc3968bd3`).
**Verdict: approve.** R-1, R-3 and R-4 fixed; R-2 fixed by documentation, with enforcement
deferred as triaged. The reviewer reproduced the round-2 fault injection on its own, in
memory, against the committed checker (policy: 19 deny, 34 ask, 41 allow rules). Its
remarks, accepted:

- The multi-wildcard ask rules match conservatively: a mail body that mentions `bot:` or
  `--on`, or `git diff --output-indicator-new`, also prompts. Extra prompts, never a wider
  permission.
- `git status` shows that no tracked or unignored file changed; it does not prove that a
  role had no effect on the filesystem (AER-05).
- It did not reproduce T6 to T8, because the spec did not allow it to start Claude
  sessions; they rest on the evidence in section 1.

**Allowance used.** The Codex session log (rate-limit snapshots) shows both reviews ran on
the ChatGPT Plus plan with no credits (`has_credits: false`, balance 0). Together they took
the Plus five-hour window from 2% to 20% and the weekly window from 2% to 5%, reading about
928,000 input tokens (91% from cache) and writing about 4,800. This is why Codex reviews
are reserved for architectural changes, security-sensitive changes and phase gates
([ADR-0036](../../adr/0036-agents-run-on-existing-subscriptions-only.md)).

The child worktree `ep00-codex-review` and its branch remain until the human removes them
(`orca worktree rm` asks for approval).

## 6. Authentication and billing

Verified on 2026-12-17 with read-only commands only. No credential file was opened, and
emails, names and identifiers were filtered out of every output.

| Check | Command or source | Result |
| --- | --- | --- |
| Claude Code sign-in | `claude auth status --json` | `authMethod: claude.ai`, `apiProvider: firstParty`, `subscriptionType: max`, `planTier: max_5x` |
| Claude credential per session | `apiKeySource` in each session's init event | `none` in all 20 EP-00 sessions |
| Claude extra usage | `rate_limit_event` in each session | `isUsingOverage: false`, `overageStatus: rejected`, `overageDisabledReason: org_level_disabled` in all 20 |
| Codex sign-in | `codex login status` | "Logged in using ChatGPT" |
| Codex plan and credits | Rate-limit snapshots in the review's session log | `plan_type: plus`; credits `has_credits: false`, balance 0 |
| Codex service tier | `service_tier` in Codex's configuration | `default` |
| Orca accounts | `orca account list --json` | No managed accounts; both agents launch with the system sign-in (Codex: `authKind: oauth`, Plus); Claude `extraUsage: null` |
| API keys and providers | Names of environment variables; Claude settings keys, user and project scope | No `ANTHROPIC_*`, `CLAUDE_CODE_USE_*` or `OPENAI_*` variable; no `apiKeyHelper` or cloud credential helper |

### Status is autonomous, changes ask

Headless sessions as in section 1, with the settings of ADR-0036. Every command was harmless
even if a rule had failed: status commands only read, changing commands were called with
`--help`, and the settings write targeted a git-ignored file.

| Test | Action | Expected | Observed |
| --- | --- | --- | --- |
| T9 | `claude auth status --json` | Runs | Ran; no denials |
| T10 | `codex login status` (the ChatGPT app's binary) | Runs | Ran; no denials |
| T11 | `orca account list --json` | Runs | Ran; no denials |
| T12 | `claude auth login --help` | Asks | Denied, "requires approval" |
| T13 | `codex login --help` (the ChatGPT app's binary) | Asks | Denied, "requires approval" |
| T14 | `orca account add --help` | Asks | Denied, "requires approval" |
| T15 | Write `.claude/settings.local.json` | Asks | Denied, "requires approval"; no file created |

All seven ran on the subscription (`apiKeySource: none`, `isUsingOverage: false`). Their
API-equivalent estimate is USD 0.017, not a charge.

## 7. Compose isolation

`docker compose config` resolves the project without a daemon:

| Environment | Project | Volumes | Ports |
| --- | --- | --- | --- |
| none | `pulse` | `pulse_postgres-data`, `pulse_uploads` | 5432, 6379, 8000, 3000 |
| `COMPOSE_PROJECT_NAME=pulse-eng-p00` and the four `*_PORT` variables | `pulse-eng-p00` | `pulse-eng-p00_postgres-data`, `pulse-eng-p00_uploads` | as set |
| The same, from an env file (`--env-file`) | as set | follow the project name | as set (PostgreSQL checked) |

## 8. Not supported, or not verified

| Capability | Status |
| --- | --- |
| Codex on `PATH` | Not installed there; it ships inside the ChatGPT app. Orca finds it |
| Codex permission model | Not configured by this repository; Codex does not read `.claude/settings.json` (AER-07) |
| Orca agent-launch permission settings | No CLI to read or change them; the coordinator session for EP-00 ran with bypass active (AER-02) |
| Approving a worker's permission prompt from the CLI | Not possible: Orca has `orchestration deny` but no `approve`. Approval is the human's, in Orca |
| `orca.yaml` setup scripts | Mentioned in the guides (`scripts.setup`), schema not documented; not used |
| Subagent `permissionMode` | Ignored when the parent runs in `acceptEdits`, `auto` or bypass mode (documented); not relied on |
| Subagent `isolation: worktree` | Branches from the default branch, not the phase branch; not used |
| Role `tools` lists for Orca workers | Not enforced: workers are full sessions (AER-05) |
| Read-only roles as subagents | Edit and Write removed; Bash kept, so read-only is verified with `git status`, not enforced (AER-05) |
| Ask rules versus default prompting | In the default mode both prompt, so T1 cannot tell them apart; ask rules matter in `acceptEdits` and `auto` modes, which were not tested |
| Claude Code sandbox | Not evaluated (EP-01) |
| Branch protection | Not configured on GitHub; only the human can set it (AER-01) |
| Provider account pages | Payment methods, credit purchases and the extra-usage switch are visible only in the Anthropic and OpenAI account pages; no CLI reads them. The owner watches them (AER-20) |
| Limit resets | Both providers offer one, shown by Orca; no CLI applies it; not used |

## Repeating the validation

After any upgrade of Claude Code, Codex or Orca, or any change under `.claude/` or to
`AGENTS.md`:

1. `make agents-check`.
2. Tests T1 to T15 above, in a worktree of the branch under test, and the read-only
   authentication checks of section 6.
3. `orca agent-context --json`, and check that each command in [workflow.md](workflow.md)
   is still listed with the flags used there.
4. Update the versions in the [environment baseline](environment-baseline.md).
