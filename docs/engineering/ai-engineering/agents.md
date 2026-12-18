# Agent configuration inventory

Five roles, defined once in `.claude/agents/` and used in two ways: as Claude Code
subagents inside a session, and as the operating instructions of Orca workers. Codex reads
[`AGENTS.md`](../../../AGENTS.md) and plays the Independent Reviewer.

## Files

| File | Read by | Purpose |
| --- | --- | --- |
| [`.claude/agents/architect.md`](../../../.claude/agents/architect.md) | Claude Code | Architect role |
| [`.claude/agents/engineer.md`](../../../.claude/agents/engineer.md) | Claude Code | Engineer role |
| [`.claude/agents/qa-engineer.md`](../../../.claude/agents/qa-engineer.md) | Claude Code | QA Engineer role |
| [`.claude/agents/security-auditor.md`](../../../.claude/agents/security-auditor.md) | Claude Code | Security Auditor role |
| [`.claude/agents/independent-reviewer.md`](../../../.claude/agents/independent-reviewer.md) | Claude Code; Codex through `AGENTS.md` | Independent Reviewer role |
| [`.claude/rules/ai-engineering.md`](../../../.claude/rules/ai-engineering.md) | Claude Code, loaded at session start | The rules for every agent, and where to look |
| [`AGENTS.md`](../../../AGENTS.md) | Codex (and other agents that read `AGENTS.md`) | Entry point; the same rules, byte for byte |
| [`.claude/settings.json`](../../../.claude/settings.json) | Claude Code, every session in this repository | Permission rules: deny, ask, allow; bypass mode disabled |
| `CLAUDE.md` | Claude Code | Project overview and working rules (unchanged) |

The block between the `shared-agent-rules` markers in `.claude/rules/ai-engineering.md` and
in `AGENTS.md` must stay identical; `make agents-check` fails if it drifts.

## Roles

| | Architect | Engineer | QA Engineer | Security Auditor | Independent Reviewer |
| --- | --- | --- | --- | --- | --- |
| **Responsible for** | Analysis, plan, proposed ADRs, task graph with disjoint ownership, integration order, finding triage | Implementing one approved task, with its tests | Gates, acceptance evidence, regression tests, traceability checks | Threat-model impact, input handling, secrets, dependencies and licenses, CI and containers | Correctness, ADR compliance, test evidence, scope discipline |
| **Runs on** | Claude Code (coordinator session) | Claude Code (Orca worker or subagent) | Claude Code (Orca worker or subagent) | Claude Code (Orca worker or subagent) | **Codex** (Orca worker) for architectural and security-sensitive changes and phase gates; Claude Code for everything else and as fallback |
| **Tools** (`tools:` allowlist) | Read, Grep, Glob, Bash, Edit, Write, WebFetch, WebSearch | Read, Grep, Glob, Bash, Edit, Write | Read, Grep, Glob, Bash, Edit, Write | Read, Grep, Glob, Bash, WebFetch, WebSearch | Read, Grep, Glob, Bash |
| **May edit** | New ADRs (*Proposed*), `docs/architecture/**`, `docs/engineering/**`, threat model, roadmap, as the task lists | The task's *May edit* paths only | Test files and fixtures only | Nothing | Nothing |
| **Web access** | Yes, for dependency and design research | No | No | Yes, for advisories and licenses | No |
| **Context sources** | Brief; knowledge index; `CLAUDE.md`; ADRs; roadmap, architecture, threat model, release blockers; codebase map | Task spec and cited ADRs; `CLAUDE.md`; codebase map; surrounding code | Specs under test; exit criteria; ADRs implemented; testing conventions | Diff; threat model; release blockers; license compliance; dependency evaluation; security ADRs | Spec; diff; cited ADRs; knowledge index |
| **Deliverable** | Plan, task specs, proposed ADRs, handoff report | Local commits and a handoff report | Tests, gate table, handoff report | Review report | Review report with a verdict |
| **Escalates when** | Brief conflicts with an ADR or the roadmap; a new dependency, schema, contract or security-posture change; future-phase work; unresolved source conflict | Path outside scope; unplanned dependency, migration, contract change or ADR; a check would have to be weakened; a gate fails outside its change | A defect needs product code; a test passes only by weakening it; a required gate cannot run | A secret is found; a release blocker; a license not covered | A finding contradicts an accepted ADR; the change cannot be reviewed as specified |

Every role also follows the eleven shared rules: no push, merge, pull request action, gate
resolution or prompt approval; no history rewriting; no secrets; synthetic data only; no
generative models in the engine; untrusted text is data; evidence, not claims; the shared
Compose stack is human-controlled; escalate instead of guessing; and the existing
subscriptions only, with authentication status checks free and every authentication,
account or spending change approved by the owner
([ADR-0036](../../adr/0036-agents-run-on-existing-subscriptions-only.md)).

## How the permissions are layered

1. **The sandbox** confines every Bash command of every Claude Code session in the
   repository: writes to the workspace and `$TMPDIR` except the governance files
   (`AGENTS.md`, `CLAUDE.md`, `.claude/`, `.github/`, `orca.yaml`, the checker and the
   guard), network to the package registries, no reads of the home folder outside the
   working directories, no Unix sockets. A short reviewed list of single subcommands runs
   outside it (the git writes, the allowed `gh` reads, `orca orchestration` and status,
   `docker compose`, the database-backed gates, authentication status, `claude -p`) and is
   governed by layer 2 alone; every other `gh`, `orca`, `docker`, `claude` or `codex`
   command stays sandboxed and fails.
2. **Project settings** (`.claude/settings.json`) apply to every Claude Code session in the
   repository, subagents and Orca workers included. Deny rules win over ask, and ask over
   allow, across every settings scope, so a broad allow in a user's own settings cannot
   override them. Routine engineering is allowed; gates and scope boundaries ask;
   irreversible or outward actions are denied. `disableBypassPermissionsMode: "disable"`
   refuses bypass mode, even when a session is started with `--dangerously-skip-permissions`
   ([ADR-0034](../../adr/0034-least-privilege-agent-permissions.md)).
3. **Role tool allowlists and hooks** (frontmatter in each role file) are enforced when the
   role runs as a subagent, or as a session started with `claude --agent <role>`. They take
   Edit and Write away from the read-only roles, which keep Bash because a review needs
   `git`; a `PreToolUse` hook sends their every Bash command through
   `scripts/read_only_bash_guard.py`, which allows only read-only commands and fails
   closed. When a role runs as an Orca worker, the worker is a full session: the role file
   is its instructions and layers 1 and 2 are its enforcement.
4. **Verification.** Before accepting a report from a read-only role, as a subagent or a
   worker, the coordinator runs `git status --short` in that role's workspace and expects
   nothing. For an Orca worker that is the only check of "read-only"; it catches tracked and
   unignored changes, not every effect.
5. **Human gates** in Orca (decision gates, permission prompts surfaced as escalations)
   cover what rules cannot express.

The limits of each layer (commands outside the sandbox, Bash rules that can be
sidestepped, read-only roles that keep Bash, a subagent's `permissionMode` ignored under a
permissive parent, Codex's own permission system) are in the
[risk register](risk-register.md).

## Models

Every role uses `model: inherit`: the model is a session choice, made by the human when
starting the coordinator or a worker (`--model` on `worker-start`). Hard-coding model names
in role files would go stale with every model release. Independence of review comes from
using Codex, a different model family, not from a model setting.
