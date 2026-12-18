# ADR-0033: Multi-agent engineering on Orca's native orchestration, with cross-vendor review and human gates

- Status: Proposed
- Date: 2026-12-17

## Context

Pulse is built in reviewed phases by one human working with AI coding agents. Until now a
single agent session did each phase end to end. Phases have grown (Phase 04 changed 130
files), and the brief for engineering phase EP-00 asks for parallel work, explicit task
ownership, worktree isolation, structured handoffs, independent reviews, human approval
gates and conflict detection, preferring verified native Orca capabilities to custom
orchestration.

Verified on this machine (EP-00 [environment baseline](../engineering/ai-engineering/environment-baseline.md)):

- Orca 1.4.312 ships an orchestration layer: Runs, tasks with dependencies, decision gates,
  dispatch to supervised workers, mail between agents (`ask`, `reply`, `send`,
  `worker_done` with outcome, modified files and a report path), worker inspection, and
  worker creation in a new child worktree with a chosen agent and base branch.
- Orca lists two installed agents, `claude` (Claude Code 2.1.341) and `codex` (Codex CLI
  0.178.0-alpha.5).
- Claude Code loads project subagents from `.claude/agents/` and project rules from
  `.claude/rules/`; Codex reads `AGENTS.md`.
- Phase 04 is open (PR #10) and edits `CLAUDE.md`, the ADR index, the threat model and the
  roadmap.

## Decision

1. **Orchestration is Orca's.** One Orca Run per phase or feature, tasks with
   dependencies, workers started with `orca orchestration worker-start`, decision gates
   for human approvals. No custom orchestration code, queue or scheduler is written.
2. **Five roles**, defined once in `.claude/agents/`: Architect, Engineer, QA Engineer,
   Security Auditor, Independent Reviewer. A role runs as a Claude Code subagent for short
   work inside a session, or as an Orca worker for parallel, long or isolated work.
3. **Claude Code plans and implements; Codex reviews what matters most.** Codex, a
   different model family from the implementer, started as an Orca worker on the
   committed branch, reviews substantive architectural changes, security-sensitive changes
   and every phase acceptance gate (G2). Other changes are reviewed by the Claude
   Independent Reviewer, which is also the fallback. The scope is set by the plans'
   allowance ([ADR-0036](0036-agents-run-on-existing-subscriptions-only.md)).
   **Deferred by the owner (2026-12-18):** Codex is not required for Pulse. Until a
   Codex-based review is actually needed, the Claude Independent Reviewer reviews every
   change, including the three cases above, and autonomous Codex stays disabled. Making
   Codex reviews read-only (S-07, AER-07) is deferred with it and must be resolved before
   Codex is used again.
4. **One task, one owner, one worktree.** Each task has a single Dispatch, its own Orca
   child worktree and branch, and an explicit *May edit* list. Parallel tasks have
   disjoint lists and never both regenerate a serialised artefact (contracts, notices,
   lockfiles, migrations, the ADR index, the codebase map).
5. **Handoffs are structured.** Task specs, handoff reports and review reports follow the
   templates in `docs/engineering/ai-engineering/templates/`.
6. **Gates G0 to G4 belong to the human**: brief, plan, exceptions, delivery,
   architectural review, merge. Agents never push, merge, act on pull requests or
   resolve gates ([ADR-0034](0034-least-privilege-agent-permissions.md)).
7. **Conflicts are detected before integration**: disjoint ownership at planning,
   `git merge-tree` before each merge and against other open delivery branches, gates after
   each merge, `make agents-check` for ADR numbering and configuration drift.

The procedure is in [workflow.md](../engineering/ai-engineering/workflow.md).

## Alternatives considered

- **Keep a single agent per phase.** Simple and proven here, but it serialises
  independent work and reviews its own output with the same model and context.
- **Claude Code Agent Teams** (`orca claude-teams`). Native panes in Orca, but
  Claude-only: no Codex reviewer, and no Orca task graph or decision gates.
- **Claude Code subagents only, with `isolation: worktree`.** Subagent worktrees branch
  from the default branch, not from the phase branch, and subagents end with their
  parent session; neither fits multi-day phases.
- **Custom orchestration** (scripts around `git worktree` and the agent CLIs).
  Re-implements what Orca provides, with none of its supervision, recovery or human-gate
  handling, and would need its own maintenance and review.

## Consequences

- Independent tasks run in parallel, and every architectural or security-sensitive change,
  and every phase at its acceptance gate, gets a review from a different model family
  before the human sees it. Two Codex reviews in EP-00 used about 18% of the Plus
  five-hour allowance, which is why the scope is not wider.
- The human approves more often, at defined points, and owns every outward action.
- The workflow depends on Orca and on two fast-moving agent CLIs (one an alpha build);
  their versions are recorded and the validation is re-run after upgrades (AER-15).
- Role tool restrictions are enforced for subagents only; Orca workers are bounded by
  project settings instead (AER-05).
- The ADR index row for this record is added when this branch is integrated, after
  Phase 04, to avoid a conflict with PR #10.
