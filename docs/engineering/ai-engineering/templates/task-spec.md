# Task spec template

Copy this file for each task, fill every section, and pass it to Orca with
`orca orchestration task-create --spec-file <file>` or `worker-start --spec-file <file>`.
The first line becomes the task title in Orca, so write it as an imperative sentence.
A worker sees only this spec and the repository, so the spec must be self-contained.

---

```markdown
<Imperative title, e.g. "Add the variant ranking endpoint">

## Role
<architect | engineer | qa-engineer | security-auditor | independent-reviewer>.
Read `.claude/agents/<role>.md` (Claude) or `AGENTS.md` (Codex) and follow it.

## Goal
<What must be true when this task is done, in one or two sentences.>

## Base
- Branch: <phase or integration branch the worktree starts from>
- Commit: <full SHA the task starts from>

## Context sources
<The ADRs, documents and code paths the worker must read, most important first.>

## May edit
<Exact paths or globs. Everything else is read-only for this task.>

## Must not edit
<Paths another open task owns, and generated artefacts this task does not own.>

## Constraints
<Rules beyond the shared agent rules: budgets, compatibility, ADRs that must not change.>

## Acceptance evidence
<Each item checkable by command or inspection, e.g. "make lint passes",
"GET /api/v1/... returns ... for datasets/synthetic/itsm-small", "test X fails before the change">

## Deliverable
<Commits on the task branch and a handoff report in the format of
docs/engineering/ai-engineering/templates/handoff-report.md (or review-report.md).>

## Escalate when
<Task-specific stop conditions, in addition to the role's.>

Placement: this machine (local), set up on this machine.
```

The last line is the placement line the Orca orchestration guide asks for when the machine
is fixed. Keep it as the final line of the spec.
