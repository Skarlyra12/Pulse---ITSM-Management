# AI-assisted engineering

Pulse is built by a human working with AI coding agents: Claude Code plans, implements and
reviews independently, and Orca coordinates them across isolated git worktrees. Codex
reviews are optional and deferred (owner, 2026-12-18). The human approves every gate and
performs every outward action. This directory is the operating manual for that setup: Pulse's
instance of the Personal AI Engineering Framework v0.1, a neutral working name for an
independent personal initiative that is not associated with any company or AI provider.

> The engineering track has its own phases, written **EP-00**, **EP-01**, ... They are
> separate from the product roadmap phases 00 to 10 in [`docs/roadmap.md`](../../roadmap.md).
> EP-00 (this directory) established the environment; it changes no product code.

| Document | Answers |
| --- | --- |
| [Workflow](workflow.md) | Who owns what, where agents work, gates G0 to G4, handoffs, reviews, conflict detection, the Orca commands |
| [Agents](agents.md) | The five roles: responsibilities, tools, permissions, context sources, deliverables, escalation |
| [Knowledge sources](knowledge-sources.md) | What is authoritative, which source wins a conflict, and how the repository is prepared for retrieval |
| [Risk register](risk-register.md) | Risks of agent-driven work, AER-01 to AER-26, and their controls |
| [Routing](routing.md) | Which roles and skills a task gets (low, medium, high, critical; Unslop for UI work), which source answers which kind of question, and the coordinator's steps |
| [Retrieval](rag.md) | The local engineering retriever (experimental): what it indexes and excludes, the codebase map, knowledge routing, its CLI, its measured quality, the semantic experiments and limits |
| [EP-01 benchmark](benchmarks/ep01/README.md) | Single agent against Architect, Engineer and Reviewer on one task: results, evidence, lessons, Engineering RAG recommendations |
| [EP-03 benchmark](benchmarks/ep03/README.md) | The routed workflow with and without retrieval packs, held-out compliance checks, retrieval relevance and cost |
| [EP-03.1 report](benchmarks/ep031/README.md) | Retrieval v3, the Cartographer map as a source, Unslop routing, a fresh held-out evaluation (explicit ADR references, lexical, LSA hybrid) and the embedding candidates |
| [EP-03.2 report](benchmarks/ep032/README.md) | The Cartographer map refresh, knowledge routing, a local embedding experiment (potion-base-8M), and explicit references against lexical and hybrid retrieval on a fresh held-out set, by question category |
| [EP-04 pilot](benchmarks/ep04/README.md) | One governed task through the whole framework: routing, explicit references, Engineer, independent review, mutation-checked compliance, metrics, the Phase 04 map conflict, and the adoption recommendation |
| [EP-05 report](benchmarks/ep05/README.md) | Targeted framework improvements, the integration-ready package validated against Phase 04, report hygiene, open risks and owner-only requirements |
| [Future phases](future-phases.md) | How a product phase runs with the framework, from brief to merge: commands, review, delivery gates |
| [Readiness report](readiness/README.md) | The final integration and readiness pass: repository review, secret scanning, the `main` ruleset (active since 2026-12-18), the Phase 04 integration procedure and [final review of PR #10](readiness/phase-04-review.md), environment readiness, cleanup and owner-only actions |
| [Reusable framework](../framework/README.md) | Personal AI Engineering Framework v0.1, the project-independent kit: templates for roles, orchestration, knowledge routing, governance, handoffs, review, evaluation, Cartographer, Unslop and optional retrieval, and the GhostShift rollout plan |
| [Security assessment](security-assessment.md) | EP-00.1: indirect ways around the sandbox and the rules, what was fixed, the effective permission matrix, the owner's open actions |
| [Environment baseline](environment-baseline.md) | Tool versions and capabilities, and what was found before EP-00 |
| [Validation](validation.md) | Evidence that the configuration works with the installed tools, and its limits |
| [Templates](templates/task-spec.md) | [Task spec](templates/task-spec.md), [handoff report](templates/handoff-report.md), [review report](templates/review-report.md) |

Decisions: [ADR-0033](../../adr/0033-multi-agent-engineering-on-orca.md) (orchestration,
roles, review, gates), [ADR-0034](../../adr/0034-least-privilege-agent-permissions.md)
(permissions), [ADR-0035](../../adr/0035-repository-knowledge-sources-and-rag-readiness.md)
(knowledge sources and retrieval readiness),
[ADR-0036](../../adr/0036-agents-run-on-existing-subscriptions-only.md) (existing
subscriptions only),
[ADR-0037](../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md) (adaptive
routing and engineering retrieval; accepted, retrieval experimental and optional).

Agents run on the owner's Claude Max 5x and ChatGPT Plus subscriptions. Checking
authentication status is autonomous; changing authentication, accounts or billing needs the
owner every time.

**Permission model: autonomous engineering with governance.** Routine work inside a task's
workspace (editing, building, testing, linting, local commits, orchestration) runs without
prompts, with Bash in Claude Code's sandbox; only a short reviewed list of single
subcommands leaves it. Pushing to `main`, force pushes, merges, secrets, printing tokens,
approving another agent's prompt and erasing shared data are denied. The owner is asked at
gates and scope boundaries: pushes, GitHub writes, the shared stack, rewriting history,
nested agent sessions, authentication, and changes to the agents' own rules, which Bash
cannot write at all. The read-only roles' Bash is limited to read-only commands by a hook.
Owner settings: Orca's *Approve for me* preset (set), one user-level line that lets the
sandbox run the project's Python, and, only if Codex reviews are enabled again, a read-only preset for them
([security assessment](security-assessment.md), "Owner-only actions"; [readiness](readiness/README.md)).

## Configuration files

- `.claude/agents/`: the five role definitions.
- `.claude/rules/ai-engineering.md`: the rules every agent follows, loaded by Claude Code at
  session start.
- `.claude/settings.json`: project permission rules and sandbox; bypass mode disabled.
- `AGENTS.md`: the entry point for Codex, with the same rules.
- `scripts/read_only_bash_guard.py`: the read-only guard of the reviewer and auditor roles.
- `scripts/git_option_guard.py`: the project hook that asks before a git write runs a
  program or reads a file outside the project; commit messages never prompt.
- `make agents-check`, the first step of `make check`: fails if any of the above drifts (see
  [validation](validation.md)).

## Starting a phase

1. The human approves a brief (G0) and opens a Claude Code session in an Orca worktree for
   the phase, as the Architect.
2. The Architect produces the plan and task specs, creates the Orca Run, the tasks and a G1
   gate, and stops.
3. After the human resolves G1, the Architect starts workers for the ready tasks and ends
   its turn; Orca wakes it as workers report.
4. When every task has settled and the integrated branch has had its independent review
   (the Claude independent reviewer while Codex is deferred), the Architect asks for G2
   with the evidence ([future phases](future-phases.md)). The human pushes, opens the pull request and runs the
   architectural review.
