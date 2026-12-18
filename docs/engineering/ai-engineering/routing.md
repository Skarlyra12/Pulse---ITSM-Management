# Adaptive routing

Which roles and skills a task gets ([ADR-0037](../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md);
the routing policy was accepted at the EP-02/03 review). Code: `scripts/agent_routing.py
TASK.md`, which prints the tier, the roles, each role's retrieval stage and skills, the
ADRs the spec names, and the reasons.

| Tier | Roles | When |
| --- | --- | --- |
| low | Engineer | Documentation, tests or experiments that no architecture decision governs |
| medium | Engineer, independent Reviewer | Product code in one module, or a task governed by architecture decisions (the spec names an ADR or says the decisions govern it) |
| high | Architect, Engineer, Reviewer | Two or more product areas, a new or changed ADR or architecture document, or `Complexity: high` in the spec |
| critical | high, plus Security Auditor and/or QA Engineer | Security-sensitive paths (agent policy, CI, containers, threat model), migrations, contracts or dependencies, or `Critical: yes` |

The highest tier any rule gives wins, and a spec without a *May edit* list is at least
medium. The Reviewer is the Claude `independent-reviewer`, run as a guarded subagent or in
its own worker worktree; Codex is not used autonomously until S-07 is resolved, and the
routing output says when ADR-0036 would call for it.

## Steps for the coordinator

1. Name the sources the task relies on: its governing ADRs (`Governed by: ADR-0014`), or
   a statement that none applies, and the documents for other kinds of question (the
   codebase map for where code lives, the roadmap or the glossary for functional
   behaviour, a standard). This is the default control: on the EP-03.2 held-out set the
   named sources held the governing passage for every ADR, navigation and functional
   question. A plan-stage pack (`engineering_rag.py pack --spec TASK.md --stage plan`)
   can help find them.
2. Run `agent_routing.py TASK.md`. It reports the tier, the roles, each role's skills and
   the rules that come with them, the ADRs the spec names, and follow-ups (it warns when a
   spec says "architecture decisions" without naming any).
3. Every role reads the named sources whole. For a kind of question the spec names nothing
   for, knowledge routing (below) gives the documents to read; the Reviewer always has the
   review template and its role file. A retrieval pack for the role's stage may be
   appended (`--stage implement` for the Engineer, `--stage review` for the Reviewer); it
   is experimental and never replaces the named sources ([retrieval](rag.md)).
4. Start the workers. Before the review, the runner the route names (`verification`: the
   QA engineer when the route includes one, otherwise the coordinator) runs the gates on
   the commit under review and gives the reviewer the commands and results; the reviewer
   runs nothing. One fix round after the review, more only for a blocker.
5. After the merge, when the route asked for it: `engineering_rag.py map-status`; if the
   map is stale, the owner decides on a Cartographer update.

## Knowledge routing

Which source answers which kind of question (EP-03.2). The same deterministic rules drive
the retriever's routing (`Analyzer.route` in `scripts/engineering_rag.py`) and the default
reading when a spec names nothing (`CANONICAL`):

| Kind of question | Sources | Read whole when the spec names nothing |
| --- | --- | --- |
| Code navigation: where code lives, what owns what | The Cartographer map, then the source files | `docs/CODEBASE_MAP.md` |
| Architectural decisions | Accepted ADRs (proposed ones are not binding) | none: an ADR must be named, or found and then named |
| Functional behaviour, terms, metrics | `docs/roadmap.md`, `docs/architecture/` | the roadmap, the glossary, the domain modules |
| Engineering standards | `docs/engineering/`, `docs/security/` | release blockers, licence compliance, threat model |
| Review findings | Review checklists: `templates/`, `.claude/agents/` | the review report template, the reviewer's role |

A question may match several kinds, or none: then every source stays in play, and the
retriever keeps one slot for the best passage outside the routed sources. An ADR named in
the question is read directly. The rules are deliberately simple and miss many standards
and review questions (four of four held-out misses), which is why named sources come
first.

## Skills

User-level skills are assigned per role only where they apply, never installed or updated
by an agent.

| Skill | Verified (2026-12-18) | Applies to | Never |
| --- | --- | --- | --- |
| **Unslop** (`unslop:unslop`) | Publisher Damir Sokolovsky (`heydamir/unslop` on GitHub), installed from its own marketplace at git `8091f22aaf30` (no version number), licence CC-BY-4.0. A skill only: instructions, references and three Node scripts; no hooks, MCP servers or settings, so it adds no permission | The Engineer, for tasks that change files rendering the web UI (`apps/web/src/**/*.tsx`, `.jsx`, `.css`; not tests and not the API proxy), or that ask for visual design and touch the web app. The Reviewer may use its checklist, read-only | Backend, data, contract or infrastructure work, even when the spec mentions "UI" |

What Unslop does: an audit of AI-looking UI against its list of signs, a five-line design
direction, then nine passes in order (spacing, colour, icons, copy, type, layout, details,
visuals, motion) and a checklist. When it applies, the route adds four rules:

- **Checkpoint:** the Engineer writes the audit and the direction and stops for the owner
  before editing (Unslop's own step 4), unless the spec carries an approved direction.
- No generated images and no sample or plausible data in the UI: Pulse shows real data only
  (`CLAUDE.md`), and Unslop's own rule is not to invent data.
- The accessibility checks (axe in `make e2e`, RB-9) and the existing tests stay green.
- Its snapshot and story scripts need Playwright, Chrome and ffmpeg and start a local
  server: not used unless the owner asks.

Cartographer stays the architectural mapping tool, run by the owner (see
[knowledge sources](knowledge-sources.md), "Retrieval and the knowledge lifecycle"); routing
only reminds the coordinator to check the map after structural changes.

## Why not route on retrieval scores

Measured on this corpus: an ungoverned task ("add a `--version` flag") scored 33.7 against
the ADRs, above a governed one ("how duplicates are reported", 28.2). BM25 scores grow with
query length and are not probabilities. A named ADR in the spec is a decision someone
made; a score threshold is not.

## Validation

`--self-test` checks 11 specs across the tiers. The EP-01 specs route to *low* because
they name no decision, although ADR-0018 governs their task: the rule depends on step 2.
The EP-03 specs route to *medium* (Engineer + Reviewer), the workflow both of its arms ran.
EP-03.1 adds skill cases: UI components, styles and pages get Unslop; web logic, tests, the
API proxy and backend work with "UI" in the text do not (self-test 22 of 22).
