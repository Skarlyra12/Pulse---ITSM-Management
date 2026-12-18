Review the EP-01 directly-follows graph calculator (independent review)

## Role
independent-reviewer. Read `.claude/agents/independent-reviewer.md` and
`.claude/rules/ai-engineering.md` and follow them. You did not write this code and have
not seen the author's conversation.

## Base
- Review range: `7208fd2..0cdb6af` (the plan commit is the base; review the
  Engineer's commits). Your worktree starts at 0cdb6af.

## Isolation
You are read-only. Do not edit, commit or change any ref. You may write scratch files only
under `dist/` of your own worktree (git-ignored), for example a probe script, and you may
run `python3 -I -m unittest discover -s experiments/ep01 -v`.

## Deliverable
A review report in the format of `docs/engineering/ai-engineering/templates/review-report.md`,
as the body of your `worker_done`: a verdict (approve, approve with findings, request
changes) and each finding with severity (blocker, major, minor, nit), file and line, a
concrete failing input, and the requirement it breaks. End with `git status --short`.

## Requirements the change must meet (identical for every participant)

# EP-01 benchmark task: a standalone directly-follows graph calculator

Implement a small, standalone calculator of directly-follows graphs (DFGs) for CSV event
logs. It is an engineering exercise: it lives only in `experiments/ep01/`, uses the Python
standard library only, and changes no product code.

## Deliverables

- `experiments/ep01/dfg.py`: the calculator.
- `experiments/ep01/test_dfg.py`: its tests (`unittest`).
- Local commits on your branch with these two files and nothing else.

## Environment

- Python: the system `python3` (3.9). Standard library only: no Polars, no third-party
  package, no `uv`, no network. The code must run on Python 3.9.
- Tests run with `python3 -I -m unittest discover -s experiments/ep01 -v` from the
  repository root, and must pass.
- Ground truth: `datasets/synthetic/dfg-fixtures/` holds six small event logs
  (`events.csv`) and their hand-calculated graphs (`expected.json`, one object per
  projection under `"expected"`). Read its `README.md`.

## Interface

- `class EventLogError(Exception)` with an attribute `row`: the 1-based data-row number
  of the offending row (the first row after the header is row 1), or `None` when the
  problem is the header.
- `build_graph(path: str, projection: str) -> dict`, where `projection` is `"activity"`
  or `"activity_lifecycle"`; any other value raises `ValueError`.
- `main(argv: list) -> int`, the command line without the program name, returning the
  exit code. `python3 experiments/ep01/dfg.py EVENTS.csv [--projection P]` runs it
  (default projection `activity`).

## Rules

1. **Input.** A UTF-8 CSV file with a header row. Required columns: `case_id`, `activity`,
   `timestamp`. Optional: `lifecycle`. Any other column is ignored, and columns may come in
   any order. A header without a required column raises `EventLogError` with `row=None`.
2. **Rows.** Data rows are numbered from 1; that number is the event's source sequence. An
   empty `case_id`, `activity` or `timestamp` raises `EventLogError` with that row number.
3. **Timestamps.** ISO 8601 date-times with an explicit UTC offset (`+00:00`, `-03:00`)
   or `Z`. A timestamp without an offset, or one that cannot be parsed, raises
   `EventLogError` with that row number. Timestamps are compared as instants, whatever
   their offsets.
4. **Order.** Within a case, events are ordered by timestamp; equal timestamps keep their
   source order. Cases are independent of one another and of their order in the file.
5. **Projections.** In `activity`, an event's node is its activity, and every node and edge
   endpoint reports `lifecycle` as `null`. In `activity_lifecycle`, the node is the pair
   (activity, lifecycle), where an empty or missing lifecycle is `null`.
6. **Graph.** Each pair of consecutive events in a case's ordered events is one occurrence
   of the edge from the first event's node to the second's. Self-loops count.
7. **Output.** A dict in exactly the schema of a projection in the fixtures'
   `expected.json`: `{"events", "cases", "nodes", "edges"}`. `events` counts all events,
   `cases` distinct cases. Each node is `{"activity", "lifecycle", "occurrences",
   "cases", "starts", "ends"}`: occurrences are its events, `cases` the distinct cases
   containing it, `starts` and `ends` the cases whose first or last event it is. Each edge
   is `{"source": [activity, lifecycle], "target": [activity, lifecycle], "occurrences",
   "cases"}`. Nodes are sorted by (activity, lifecycle) and edges by (source, target),
   with `null` sorting before any string. A file with a header and no rows gives zero
   counts and empty lists.
8. **Command line.** On success, print the graph as JSON on standard output and return 0.
   On `EventLogError`, print one line on standard error that contains `row N` when the
   error has a row number, print nothing on standard output, and return 2.

## Acceptance

- `python3 -I -m unittest discover -s experiments/ep01 -v` passes.
- The tests check all six fixtures, in both projections, against `expected.json`, and
  every rule above.

## Constraints

- Edit only `experiments/ep01/`. Read the repository as you need, but do not inspect other
  branches, other worktrees or their history.
- Follow `.claude/rules/ai-engineering.md`, including "Committing": each git write as its
  own Bash call, messages in quoted `-m` arguments. Never push.

Placement: this machine (local), set up on this machine.
