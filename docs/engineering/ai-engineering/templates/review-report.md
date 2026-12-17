# Review report template

Used by the Independent Reviewer (Codex or Claude) and the Security Auditor. The Architect
triages every finding as **fixed** (with the commit), **rejected** (with the reason, shown
to the human) or **deferred** (with an owner and a tracking reference). No finding is
dropped silently.

Severity:

- **blocker:** must be fixed before delivery (wrong results, data loss, security hole,
  broken accepted ADR, failing gate).
- **major:** should be fixed in this phase; delivery needs the human's explicit acceptance
  otherwise.
- **minor:** a real defect with limited impact.
- **nit:** optional; clarity or consistency. Never presented as a defect.

---

```markdown
# Review: <task or branch>

- Reviewer: <codex | independent-reviewer | security-auditor>
- Range: <base sha>..<head sha>   Spec: <task id or path>
- Verdict: approve | approve with findings | request changes

## Findings
### <ID, e.g. R-1> <one-line statement> (<severity>)
- Location: <path>:<line>
- Scenario: <concrete input or state, and the wrong outcome it produces>
- Rule: <ADR, working rule, spec item or invariant it breaks>
- Suggestion: <smallest fix, optional>

## Checked and found sound
<Areas reviewed with no findings, so the reader knows they were covered.>

## Not checked
<What was out of reach (gates not run, paths not read), and why.>
```
