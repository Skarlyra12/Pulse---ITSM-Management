# Phase 05: pull request text (draft)

For the owner, after G2. No agent pushes, opens or merges it.

**Title:** Phase 05: Process variant explorer

**Body:**

```markdown
Pulse can now answer "in which ways does this process run?"

- **Variants:** the sequences of completed activities that cases followed, ranked by cases, with filters by period and by first or last step.
- **Comparison** of two periods or filters: which variants are new, gone or in both. A variant is called undetermined when
  the unrecorded order of simultaneous events could explain the difference.
- **Similar variants:** at most one, two or three steps from a representative, with the difference step by step.

Counts open onto their cases, and cases onto their events.

**Architecture.** One new module, nine tables in three additive migrations, eighteen new API paths, no new dependency. ADR-0039 to ADR-0042.
Existing tables, paths and stored results are unchanged.

**Evidence.** Hand-calculated fixtures, an independent reference, benchmarks at one million events (every budget met), an independent
review and a security audit: docs/engineering/ai-engineering/phase-05/acceptance-report.md. The gates of the final commit are in the G2 report.
CI does not run at the moment (EX-1), so all evidence is local.

**Upgrade.** `docker compose up --build` applies the migrations. Older code does not start on a migrated database; the
migrations can be reversed, which removes only variant results.

**Merge with a merge commit.** The secret-scan exceptions name commits, so do not squash or rebase.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

**Commands**, from the coordinator's worktree:

```sh
git push -u origin phase-05/variant-explorer
gh pr create --base main --head phase-05/variant-explorer --title "Phase 05: Process variant explorer" --body-file <file with the body above>
```

Then review and merge on GitHub with "Create a merge commit".
