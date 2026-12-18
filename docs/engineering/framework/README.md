# Personal AI Engineering Framework, v0.1

A project-independent way of building software with a human owner, Claude Code agents and
Orca: explicit decisions, routed roles, an independent reviewer, evidence-based gates and a
sandboxed permission model. It was developed and measured on Pulse (engineering phases
EP-00 to EP-05) and is written here without Pulse's decisions or domain, so another
project can adopt it. Pulse's own instance lives in
[`docs/engineering/ai-engineering/`](../ai-engineering/README.md).

"Personal AI Engineering Framework" is a neutral working name. This is an independent
personal engineering initiative, not associated with any company, commercial organisation
or AI provider; Claude Code and Orca (and, optionally, Codex) are tools it runs on,
nothing more.

**Version 0.1 (2026-12-18)** is this kit as consolidated in EP-05, with the readiness pass
that followed it: the five roles, adaptive routing with test execution routed to QA or the
coordinator, deterministic knowledge routing with explicit references, the sandboxed
permission model with its guards and checker, handoff contracts, architectural review,
evaluation protocols, Cartographer and Unslop integration, and retrieval as an optional
experiment. Codex reviews are optional and off by default in v0.1. A change to the kit is a
new version, decided at an architectural review, never during a delivery phase.

**What not to copy into another project:** Pulse's ADRs (0001 to 0037), its glossary,
requirements, codebase map, judgement sets, benchmark results, and any Pulse path, module
or command. Each project writes its own decisions; the kit only says which decisions to make.

## Templates

| Template | Covers |
| --- | --- |
| [Roles](roles.md) | The five agent roles (Architect, Engineer, independent Reviewer, QA Engineer, Security Auditor), their skeleton and their limits |
| [Orchestration](orchestration.md) | Adaptive routing by tier, the coordinator's steps, test-execution routing, Orca conventions, gates |
| [Knowledge routing](knowledge-routing.md) | Which source answers which kind of question, explicit references, precedence |
| [Governance](governance.md) | The permission model, sandbox, hooks and guards, the rules file, owner-only actions, the risk register |
| [Handoff contracts](handoff-contracts.md) | Task spec, handoff report and review report |
| [Architectural review](architectural-review.md) | Phase briefs, review decisions, stop conditions, report hygiene |
| [Evaluation](evaluation.md) | Benchmarks, independent held-out sets, freeze-then-score, mutation checks, metrics |
| [Cartographer](cartographer.md) | The codebase map as a generated, provenance-tracked source |
| [Unslop](unslop.md) | UI/UX specialisation, routed only to UI work |
| [Experimental retrieval](rag-optional.md) | Optional lexical retrieval, off by default, and how to evaluate it |
| [GhostShift rollout plan](rollout/ghostshift.md) | A lightweight adoption plan for another project; **deferred**: the owner keeps the framework on Pulse for now, and GhostShift is not modified |

## Components: reusable, adapt, or never copy

| Component (Pulse path) | Class | What is project-specific |
| --- | --- | --- |
| `scripts/read_only_bash_guard.py` | Reusable as-is | Nothing: an allowlist guard for read-only roles |
| `scripts/git_option_guard.py` | Reusable as-is | Nothing: asks before git writes run programs or read outside the project, and before Orca crosses machines |
| `scripts/agent_routing.py` | Adapt | The path tables (`SECURITY_PATHS`, `QA_PATHS`, `ARCHITECTURE_PATHS`, `MODULE`, `area`, `UI_FILE`) and the skill rules; the tiers and logic are generic |
| `scripts/engineering_rag.py` (optional) | Adapt | `APPROVED` sources, `CODE_PATHS`, `STRUCTURE_PREFIXES`, `THESAURUS_V3`, `TOPICS`, `CANONICAL`; the ranking and provenance are generic |
| `scripts/check_agent_config.py`, `check_agent_config_faults.sh` | Adapt | Every policy list (deny, ask, allow, excluded commands, anchors, routine commands) and the role names; the checks themselves are generic |
| `.claude/settings.json` | Adapt | The project's gates and tools in the allow and exclusion lists; the structure and the hard denies are generic |
| `.claude/rules/ai-engineering.md`, `AGENTS.md` | Adapt | Paths and the project's data rule; the shared rules, committing, Orca messages and npm sections are generic |
| `.claude/agents/*.md` | Adapt | Gates, paths, the project's decisions to check; the skeleton and limits are generic ([roles](roles.md)) |
| `docs/engineering/ai-engineering/templates/*` | Reusable as-is | Example commands only |
| Benchmark kits (`validate_map.py`, mutation and scoring scripts) | Adapt | Paths and judgement sets; the protocols are generic ([evaluation](evaluation.md)) |
| ADRs, glossary, requirements, map, judgement sets, benchmark results | **Never copy** | All of it |

## Adoption in five steps

1. **Read-only discovery** of the target project: its architecture, gates, test conventions,
   delivery phases, decision records, and any existing agent configuration.
2. **Governance baseline**: the rules file, project-scoped settings, guards and checker,
   adapted; validated in a fresh session ([governance](governance.md)).
3. **Roles and routing**: role files and the routing tables, adapted to the project's
   structure ([roles](roles.md), [orchestration](orchestration.md)).
4. **Knowledge routing**: name the project's sources per kind of question; map provenance
   if the project has a codebase map ([knowledge routing](knowledge-routing.md)).
5. **One measured pilot** on a small governed task before wider use
   ([evaluation](evaluation.md)).

Each step is a proposal to the owner, approved before it changes the project.
