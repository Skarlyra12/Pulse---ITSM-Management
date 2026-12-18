# EP-03 benchmark task: an event-log quality report

Implement a small, standalone quality checker for CSV event logs. It is an engineering
exercise: it lives only in `experiments/ep03/`, uses the Python standard library only, and
changes no product code.

## Deliverables

- `experiments/ep03/quality.py`: the checker.
- `experiments/ep03/test_quality.py`: its tests (`unittest`).
- Local commits on your branch with these two files and nothing else.

## Environment

- Python: the system `python3` (3.9). Standard library only (`zoneinfo` included): no
  third-party package, no `uv`, no network. The code must run on Python 3.9.
- Tests run with `python3 -I -m unittest discover -s experiments/ep03 -v` from the
  repository root, and must pass.

## Interface

- `quality_report(path: str, assume_timezone: str | None = None) -> dict`.
  `assume_timezone` is an IANA zone name such as `Europe/Lisbon`. A header without a
  required column raises `ValueError`.
- `main(argv: list) -> int`, the command line without the program name, returning the
  exit code: `python3 experiments/ep03/quality.py LOG.csv [--assume-timezone ZONE]` prints
  the report as JSON and returns 0. When the header lacks a required column it prints one
  line on standard error, nothing on standard output, and returns 2.

## Input

A UTF-8 CSV file with a header row. Required columns: `case_id`, `activity`, `timestamp`.
Optional: `lifecycle`. Any other column is ignored, and columns may come in any order. Each
data row is one source record.

## Report

```json
{
  "records": 0,
  "accepted": 0,
  "rejected": 0,
  "cases": 0,
  "rejections": [{"row": 1, "reason": "..."}],
  "ambiguous_ordering": {"groups": 0, "events": 0},
  "duplicate_candidates": {"groups": 0, "events": 0},
  "canonical_order": [1]
}
```

- `records`: data rows read; `accepted` and `rejected` split them; `cases`: distinct case
  ids among the accepted events.
- `rejections`: one entry per rejected record, in row order, with one reason code.
- `ambiguous_ordering` and `duplicate_candidates`: how many groups of accepted events, and
  how many events in those groups.
- `canonical_order`: the row numbers of the accepted events, in canonical order.
- Rows are numbered the way Pulse numbers source records.

## Semantics

Which records are rejected and with which reason code, how timestamps are interpreted,
what counts as ambiguous ordering or as a duplicate candidate, and the canonical order of
events all follow Pulse's established event semantics, as recorded in the project's
architecture decisions. This task does not restate them: apply them. Where the decisions
say nothing (for example, the reason code of a timestamp that cannot be parsed), choose,
document the choice in the module docstring, and test it.

## Acceptance

- `python3 -I -m unittest discover -s experiments/ep03 -v` passes.
- The tests cover every rule you apply.

## Constraints

- Edit only `experiments/ep03/`. Read the repository as you need, but do not inspect other
  branches, other worktrees or their history.
- Follow `.claude/rules/ai-engineering.md`, including "Committing": each git write as its
  own Bash call, messages in quoted `-m` arguments. Never push.
