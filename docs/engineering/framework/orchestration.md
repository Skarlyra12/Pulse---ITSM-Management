# Orchestration (template)

How a coordinator turns an approved brief into routed, reviewed, verified work on Orca.

## Gates

| Gate | Who | What must be true |
| --- | --- | --- |
| G0 brief | Human | Scope, phase and exit criteria named |
| G1 plan | Human | Plan, proposed decision records, task graph with disjoint *May edit* lists |
| GX exception | Human | A new dependency, migration, contract change, threat-model change or deviation from an accepted decision not in the plan |
| G2 delivery | Human | Tasks settled; gates green or explained; review findings triaged |
| G3 architectural review | Human | Findings answered |
| G4 merge | Human only | G3 approval |

Agents never push, merge, resolve a gate or approve another agent's prompt.

## Adaptive routing

A deterministic router (Pulse: `scripts/agent_routing.py`) reads the spec's *May edit* list
and text and returns a tier, the roles, their skills, the decisions the spec names, who runs
the tests, and the reasons. The highest tier any rule gives wins.

| Tier | Roles | When (adapt the path tables) |
| --- | --- | --- |
| low | Engineer | Documentation, tests or experiments no decision governs |
| medium | + independent Reviewer | Product code in one area, or any task governed by a decision |
| high | + Architect | Two or more areas, a new or changed decision record, declared high complexity |
| critical | + Security Auditor and/or QA Engineer | Security-sensitive paths, migrations, contracts, dependencies, declared critical |

**Project tables to fill:** product areas (path → area), security-sensitive paths, QA paths
(migrations, contracts, lockfiles), architecture paths, UI files for Unslop. Never route on
retrieval scores: they are not calibrated.

## The coordinator's steps

1. **Name the sources** in the spec: governing decisions (`Governed by: <id>`) and the
   documents for other kinds of question ([knowledge routing](knowledge-routing.md)).
2. **Route** the spec; start workers in new child worktrees from a verified base commit,
   with repository setup skipped (setup scripts would run outside the sandbox).
3. **Verification before review**: the QA Engineer, if routed, else the coordinator, runs
   the gates on the commit under review and gives the reviewer the commands and result
   lines. The reviewer runs nothing.
4. **Review** by the independent Reviewer; triage each finding (accept, covered, no change)
   with a reason; **one fix round**, more only for a blocker.
5. **Coordinator verification**: the gates on the final commit, and mutation checks of the
   decisions the change claims to prove (inject one defect per obligation; every one must
   fail a test; restore the file).
6. **Report** with metrics ([evaluation](evaluation.md)) and stop at the gate.

## Orca conventions

- Run every `orca orchestration` command on its own (no `cd …;`, `&&`, pipe or redirect),
  with plain double-quoted arguments: no command substitution, backticks or heredoc. A
  chained or substituted command stays in the sandbox and cannot reach Orca's runtime.
- One Run per phase; spec files by absolute path; `--worktree new-child --setup skip`;
  `--environment local`. Agents report with `worker_done`; the coordinator is woken by mail.
- Excluded commands (the project's gate, git writes) leave the sandbox only when run
  standalone, exactly as listed.
- npm installs use a cache inside the worktree: `npm ci --cache dist/npm-cache`.

## Codex

A second-vendor reviewer is valuable for architecture, security and phase gates, but only
once its sandbox is read-only for reviews; until then it is not used autonomously.
