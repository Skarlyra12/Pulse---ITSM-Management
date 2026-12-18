# Handoff report template

Every task ends with a handoff report. An Orca worker puts it in the body of its
`worker_done` message (write it to a file outside the repository and pass `--body-file`);
a Claude subagent returns it as its final message. The receiver must be able to act on it
without reading the worker's conversation.

`worker_done --outcome failed` means the worker could not finish (no access, environment
broken). Finished work with bad results is `succeeded`, with the problems listed below.

---

```markdown
# Handoff: <task title>

- Task / Dispatch: <orca task id> / <dispatch id>   (or "subagent")
- Role: <role>
- Outcome: succeeded | failed (could not finish)
- Branch: <branch>   Base: <sha>   Head: <sha>

## Summary
<What changed and why, in three to six sentences.>

## Commits
- <sha> <subject>

## Files changed
<Paths, grouped by purpose. Say which are generated.>

## Evidence
| Gate or check | Command | Result | Notes |
| --- | --- | --- | --- |
| Lint | `make lint` | passed / failed / not run | <reason if not run> |

## Deviations from the spec
<Anything done differently from the spec, and why. "None" if none.>

## Open issues and risks
<Defects found, tests that could not run, assumptions that need confirmation.>

## Needs a human decision
<Questions only the human can answer. "None" if none.>
```
