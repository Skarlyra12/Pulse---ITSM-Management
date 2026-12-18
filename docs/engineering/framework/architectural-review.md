# Architectural review (template)

The owner (with an external architect) reviews each engineering phase before the next
starts. The phase ends at a stop condition; nothing proceeds on silence.

## Phase brief (from the owner)

```markdown
<FRAMEWORK> <PHASE-ID> — <title>
ARCHITECTURAL DECISION (on the previous phase): <accepted | conditionally accepted | ...>
OBJECTIVES: numbered, each with its acceptance evidence
CONSTRAINTS: subscriptions, spending, autonomy limits, data, sandbox, push and merge
DELIVERABLES: what must exist at the end
STOP CONDITION: return the report for review
```

## The report (from the coordinator)

1. **Outcome first**, in one or two sentences, including what was not achieved.
2. **Per objective**: what was done and the evidence (commands, results, files).
3. **Measured results** in tables, with their limits (sample size, what was not measured).
4. **Decisions for the owner**: each action named with its target.
5. **Commits**, local only, and the integration status.
6. Stop.

## Review checklist

- Does each claim cite the command that produced it, and was every gate actually run?
- Were evaluation sets written independently and scored once, before any tuning on them?
- Did any change widen permissions, add a dependency or touch another delivery branch?
- Are decisions recorded where they belong (a decision record, the risk register)?
- Are unresolved risks and owner-only actions listed?
- Do reports and commits contain no account identifiers, email addresses, credentials,
  personal paths or corporate data?

## Recording the decision

The owner's decision goes into the affected decision record's status line (accepted,
accepted in part, proposed) with the date and the review that made it, and into the phase
status note; production readiness is stated separately and never implied.
