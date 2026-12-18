# Handoff contracts (template)

Three documents carry work between the coordinator, workers and the owner. A worker sees
only its spec and the repository, so the spec must be self-contained. Pulse's copies in
[`docs/engineering/ai-engineering/templates/`](../ai-engineering/templates/task-spec.md) are
project-independent apart from example commands; copy them and replace the examples.

## Task spec

| Section | Content |
| --- | --- |
| Title (first line) | An imperative sentence; it becomes the task title |
| Role | The role file the worker follows |
| Goal | What must be true when done, in one or two sentences |
| Base | Branch and full commit id, verified before the start |
| `Governed by:` | The decision ids, or "none applies" |
| Context sources | Explicit references, most important first, read whole |
| May edit / Must not edit | Exact paths; one owner per path |
| Constraints | Dependencies, compatibility, decisions that must not change |
| Acceptance evidence | Each item checkable by a command or an inspection |
| Deliverable | Commits, and the report format |
| Escalate when | Task-specific stop conditions |
| Placement line | The machine the work runs on |

## Handoff report (Engineer, QA)

Summary; commits; files changed; evidence (each command with its last lines); deviations
from the spec; open issues and risks; what needs a human decision; `git status --short`.

## Review report (Reviewer, Auditor)

Verdict (approve, approve with findings, request changes); each finding with severity
(blocker, major, minor, nit), location, a concrete failing case or mutation, and the
requirement or decision it breaks; a test-to-mutation map; what was checked and found
sound; what was not checked, and why.

## Sending them

Workers send the report as the body of `worker_done`, one standalone Orca command with
plain double-quoted arguments ([orchestration](orchestration.md)).
