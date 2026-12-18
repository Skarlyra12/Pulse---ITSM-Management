# Adaptive routing

Which roles a task gets ([ADR-0037](../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md)).
Code: `scripts/agent_routing.py TASK.md`, which prints the tier, the roles, each role's
retrieval stage and the reasons.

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

1. Run `engineering_rag.py pack --spec TASK.md --stage plan` and read it.
2. Name the governing ADRs in the spec (`Governed by: ADR-0014`) or state that none
   applies.
3. Run `agent_routing.py TASK.md`.
4. For each role, append its stage's pack to its spec (`pack --stage implement` for the
   Engineer, `--stage review` for the Reviewer), then start the workers.
5. One fix round after the review; more only when the review finds a blocker.

## Why not route on retrieval scores

Measured on this corpus: an ungoverned task ("add a `--version` flag") scored 33.7 against
the ADRs, above a governed one ("how duplicates are reported", 28.2). BM25 scores grow with
query length and are not probabilities. A named ADR in the spec is a decision someone
made; a score threshold is not.

## Validation

`--self-test` checks 11 specs across the tiers. The EP-01 specs route to *low* because
they name no decision, although ADR-0018 governs their task: the rule depends on step 2.
The EP-03 specs route to *medium* (Engineer + Reviewer), the workflow both of its arms ran.
