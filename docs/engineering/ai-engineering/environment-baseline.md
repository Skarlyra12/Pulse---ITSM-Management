# Environment baseline (EP-00)

The engineering environment as found on 2026-12-17, before any agent configuration
existed. Every value below was read from the installed tools; the commands are in
[validation](validation.md).

## Repository

| Item | State |
| --- | --- |
| Hosting | GitHub, **public**, default branch `main` |
| `main` | `8709b0d`, the Phase 03 merge (PR #8) |
| Branch protection on `main` | **None**, and no rulesets (GitHub API: "Branch not protected") |
| Delivery branches | `phase-00/foundation`, `phase-01/event-log-ingestion`, `phase-02/process-discovery`, `phase-03/process-explorer` (all merged); `phase-04/performance-analytics` (PR #10, open, in its own worktree) |
| This work | Branch `engineering/phase-00-bootstrap`, created from `main` at `8709b0d`, in an Orca-managed worktree. The worktree had the merged delivery branch `phase-00/foundation` checked out; that branch was left unchanged |
| CI | GitHub Actions workflow present; jobs refused by an account billing lock (EX-1), so CI does not execute |
| Agent configuration before EP-00 | `CLAUDE.md` only. No `.claude/` directory, no `AGENTS.md`, no Codex or Orca project files |

## Tools

| Tool | Version | Notes |
| --- | --- | --- |
| Orca | 1.4.312 | Runtime ready; CLI command schema v1 with 440 commands (`orca agent-context --json`) |
| Claude Code | 2.1.341 | Native build |
| Codex CLI | 0.178.0-alpha.5 | Bundled in the ChatGPT app (`ChatGPT.app/Contents/Resources/codex-cli/bin/codex`), **not on `PATH`**. Orca detects it and lists `codex` as an installed agent |
| git | 2.54.0 | `git merge-tree --write-tree` available (2.38 or later) |
| GitHub CLI | 2.101.0 | |
| uv | 0.13.15 | Matches `UV_VERSION` in CI |
| Node.js / npm | 24.11.1 / 11.6.2 | Matches `.nvmrc` (24) |
| Docker / Compose | 29.3.0 / v5.1.0 | **Daemon not running** during EP-00 |
| actionlint | installed | |
| gitleaks, zizmor | not installed | gitleaks runs only in CI (not executing); zizmor is release blocker RB-4 |

## Orca capabilities used

Verified in the command schema and the runtime's capability list:

- **Orchestration:** Runs (`run-create`, `run-show`, `run-use`), tasks with dependencies
  (`task-create --deps`, `task-list --ready`, `task-update`), decision gates
  (`gate-create`, `gate-list`, `gate-resolve`), supervised workers (`worker-start`,
  `worker-show`, `worker-read`, `worker-stop`, `worker-abandon`, `worker-release`,
  `worker-keep-open`), mail (`send`, `ask`, `reply`, `check`, `inbox`), and
  `worker_done` reports with outcome, modified files and report path.
- **Workspaces:** `worktree create`, `worktree ps`, and `worker-start --worktree new-child
  --base-branch <ref>`, which creates a child worktree for a worker.
- **Agents:** `agent installed` lists `claude` (default) and `codex`; `agent launch` and
  `worker-start --agent` start either.
- **Status hooks:** Orca-managed hooks are installed for Claude Code and Codex. For Codex,
  Orca reports them "approved by Orca; not yet confirmed by Codex".
- **Guides:** version-matched skill guides (`orca skills get orchestration --full`,
  `orca skills get orca-cli --full`) document the intended use of the commands above.

Not used, and why:

- **No `approve` command exists**, only `orchestration deny`; approving a worker's
  permission prompt is done by the human in Orca.
- **`orca.yaml` setup scripts.** The guides mention `scripts.setup` but do not document
  its schema; per-worktree setup stays manual (`make setup`).
- **Agent-launch permission settings** have no CLI; the mode Orca uses to launch Claude
  sessions cannot be read or changed from a script.
- **`orca claude-teams`** (Claude Code Agent Teams in Orca panes) is Claude-only and has no
  task graph or gates ([ADR-0033](../../adr/0033-multi-agent-engineering-on-orca.md)).

## Claude Code

- Project configuration: none before EP-00. The documented locations used now are
  `.claude/agents/*.md` (subagents), `.claude/rules/*.md` (rules loaded at session start),
  `.claude/settings.json` (shared settings) and `.claude/settings.local.json` (personal,
  git-ignored).
- `AGENTS.md` is read by Claude Code only when no `CLAUDE.md` exists; Pulse has one, so
  `AGENTS.md` serves Codex.
- User-scope settings contain Orca's status hooks and allow rules that predate this
  project (AER-09).
- **The coordinator session that produced EP-00 was launched by Orca with permission
  bypass active.** This is an Orca launch setting, not a repository setting (AER-02).

## Codex

- No project configuration. Codex reads `AGENTS.md`, which did not exist.
- The repository is not in Codex's list of trusted projects.
- `codex review --base <branch>` provides a non-interactive review of the current branch.

## Accounts and billing

Verified read-only ([validation](validation.md), section 6). The framework runs on these
subscriptions and no others ([ADR-0036](../../adr/0036-agents-run-on-existing-subscriptions-only.md)).

| | Claude Code | Codex |
| --- | --- | --- |
| Sign-in | claude.ai (`authMethod: claude.ai`, `apiProvider: firstParty`) | ChatGPT ("Logged in using ChatGPT"; Orca: `authKind: oauth`) |
| Plan | **Max 5x** | **ChatGPT Plus** |
| API key in use | None (`apiKeySource: none` in every EP-00 session) | None |
| Paid usage beyond the plan | Extra usage off: `overageStatus: rejected`, `overageDisabledReason: org_level_disabled`, `isUsingOverage: false` | Credits: `has_credits: false`, balance 0 |
| Service tier | n/a | `service_tier = "default"` |
| Accounts in Orca | None managed; the system sign-in is used | None managed; the system sign-in is used |

API-key and provider variables (`ANTHROPIC_*`, `CLAUDE_CODE_USE_*`, `OPENAI_*`) are absent
from the environment, and no settings scope sets `apiKeyHelper` or a cloud credential
helper. Both providers offer a limit reset, shown by Orca; none has been used.

## How Orca launches agents

Orca's permission presets map to Claude Code's modes as follows (read from Orca's own
code): `ask` → `default`, `accept-edits` → `acceptEdits`, `auto` → `auto`,
`full-access` → `--dangerously-skip-permissions`, `own` → Claude's settings decide. On
2026-12-17 Orca was set to **`full-access`** for agents and chats
(`agentPermissionDefault`, `nativeChatPermissionMode`). In this repository that request is
refused and the session runs in `default` mode ([ADR-0034](../../adr/0034-least-privilege-agent-permissions.md)).

## Claude Code sandbox (2.1.341, macOS)

Observed defaults, before any project setting: sandboxed commands can write the working
directories, `$TMPDIR` and a few Claude folders; they can read most of the disk except
credential locations (SSH, AWS, Google Cloud, Azure, Okta, Vault, Terraform, GnuPG,
Claude sign-in), which are hidden; Unix sockets are blocked; network goes through a
filtering proxy. Writes to `.claude/` directories are refused.

## Plugins with repository footprint

| Plugin | Version | Footprint |
| --- | --- | --- |
| Cartographer | 1.4.0 (user scope) | Generated `docs/CODEBASE_MAP.md` (`last_mapped` 2026-12-14, Phase 03). When run, it also rewrites the summary in `CLAUDE.md`, and in `AGENTS.md` if present |
| Unslop | `8091f22` (user scope) | No project configuration. When run, writes `unslop/` and `unslop-story/` working folders (now git-ignored) and stops for approval of a design direction |

## EP-00.1 update (2026-12-17)

| Item | State |
| --- | --- |
| Claude Code | **2.1.352** (2.1.341 earlier the same day). In `auto` mode, `autoAllowBashIfSandboxed` no longer approves commands; a sandboxed command without an allow rule goes to the classifier |
| Orca | 1.4.312, set by the owner to **Approve for me**: Claude launches with `--permission-mode auto`, Codex with `--approve-for-me`. 440 CLI commands (`orca agent-context --json`), among them `terminal`, `exec`, `browser`, `computer`, `automations`, `plugin` and `bot` groups; no `orchestration approve` yet, though `orchestration deny` refers to one |
| Codex CLI | 0.178.0-alpha.5. `--approve-for-me`: "Route approval requests through automatic review using the workspace-write sandbox". Observed in a worker: `workspace-write`, `approvals_reviewer: auto_review`, restricted network, writable roots including `/private/tmp`; it cannot reach Orca's socket without an escalation |
| Owner prerequisite | `allowRead` for `~/.local/share/uv` still absent from user settings: sandboxed Python gates fail; `make check` (outside the sandbox) runs them |
| Docker | No socket at `/var/run/docker.sock` from the sandbox; the shared stack was not running |
| Sandbox network | TCP to localhost refused (EPERM); HTTP(S) only to the three package registries |
| Worktrees | `ep00-codex-review` is missing on disk (prunable). From inside the sandbox, `git worktree list` marks every worktree it cannot read as prunable, live ones included |

## Shared resources outside git

- `compose.yaml` pins the Compose project name to `pulse`: every worktree drives the same
  containers, volumes and host ports (5432, 6379, 8000, 3000). Setting
  `COMPOSE_PROJECT_NAME` and the `*_PORT` variables gives a worktree its own project,
  volumes and ports without changing the file (checked with `docker compose config`).
- Integration tests create a uniquely named database per run; every run shares Redis
  database 15 by default.

## Documentation found

- 27 ADRs on `main` (0001 to 0027); Phase 04 proposes 0028 to 0032. EP-00 adds 0033 to 0035.
- On `main`, the ADR index lists 0023 to 0027 as *Proposed* while the records say
  *Accepted*, and the roadmap shows Phase 03 in review after its merge. The Phase 04 branch
  corrects both.
- The threat model covers the product and CI (B1 to B9) but not agent-driven engineering;
  the [risk register](risk-register.md) covers it until it can be folded in.
