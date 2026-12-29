# Phase 07: task specifications

One file per task of the [plan](../plan.md), section 1, in the framework's
[template](../../templates/task-spec.md). They bind once the owner has approved the
[design package](../design-package.md). The rules below hold for every task; a spec only adds to them.

| Task | Spec |
| --- | --- |
| T1 | [Fixtures and hand-written expectations](t1-ground-truth.md) |
| T2 | [Pseudonymised resource views on the existing surfaces](t2-pseudonymised-views.md) |
| T3 | [The two engines and the rule document](t3-engines.md) |
| T4 | [Store, job and API](t4-store-job-api.md) |
| T5 | [Pages and end-to-end specs](t5-pages.md) |
| T6 | [Verification, in two stages](t6-verification.md) |
| T7 | [Final review](t7-final-review.md) |

## Rules for every task

1. **Read** the records that your spec names, whole. Their status line says *Proposed* until the end of the phase;
   the owner approved their text at G1, and it binds this phase.
2. **Stay in your list.** *May edit* is complete. A file that you need and that is missing from it is a question for
   the coordinator. A path in backticks exists today; a file or folder that does not exist yet is named in plain
   words after the existing folder it goes into.
3. **No new dependency,** no change to an existing table, API path or schema member, no change of a limit or target,
   no second migration, no framework, permission or sandbox change. Each of these is an owner decision.
4. **Independence.** If your spec says "do not open" a file, do not open it, and say in the handoff that you did
   not. A failing check is described to you in terms of the record, never with the other side's code.
5. **Correct in two ways.** Test expected values that were worked out by hand, not values copied from the program's
   own output.
6. **If a rule of a record is ambiguous or wrong, stop and ask.** Do not choose. The plan, section 1, says how a
   disagreement is settled.
7. **Data.** Only `datasets/synthetic/` and generated logs. No resource name, activity name, case ID, attribute
   value or other value of a log or a rule in an error, a failure text, a log line or a metric.
8. **Tests.** Run what your spec names under "Tests you run", and nothing else. In your sandbox the project's
   Python cannot be executed, so no command that goes through `uv run` starts: not `make lint`, `make typecheck`,
   `make test-unit` or `make contracts`, and no `pytest` on a file. That is the setting as it stands, not a fault
   to work around. Web tests run in the sandbox. A task that changes API code runs the whole `make check` before
   its handoff, as a command of its own, **in a turn that the coordinator gives:** only one can run at a time, and
   it takes more than 20 minutes. `make e2e` is the coordinator's. A test that did not run is reported as not run,
   with the reason. If a test fails that you did not touch, keep the whole output and report its name (TB-28); do
   not run it again to make it pass.
9. **The stack.** `make app-refresh`, `make app-stop` and `make db-report` need no approval. Everything else that
   starts, migrates or stops the stack is the owner's or the coordinator's. No volume is ever removed.
10. **Worktrees.** Start in the worktree that the coordinator names, on a new branch from the head of the phase
    branch after the gate that your spec names. Do not create a worktree of your own.
11. **Commits.** `git add` and `git commit` alone, the message in quoted `-m` arguments. No push, no merge, no
    rebase and no other rewriting.
12. **Protected files.** No task edits `compose.yaml`, the `Makefile`, `infrastructure/docker/`, `scripts/stack/`,
    `.claude/` or `CLAUDE.md`. The eight lines of `compose.yaml` are the coordinator's, at gate B: seven in the
    shared environment, and the key's line under the `api` service alone.
13. **Secrets.** `PULSE_RESOURCE_PSEUDONYM_KEY` is a secret. Tests use a made-up key of their own, **put together
    when the test runs** from short parts (a word repeated, a counter), never written out as one literal of 32 or
    more characters: such a literal can stop the secret scan, and a new exemption of the scan is a stop for the
    owner. No key, real or made up, is printed, logged or written into a fixture, a recorded answer or a report,
    and no `.env` file is read.
14. **Before a sentence of an existing page changes,** search `tests/e2e/specs/` and the component tests for the
    sentences of that page, and name in the handoff every test that reads one.
15. **Route.** The coordinator runs `scripts/agent_routing.py` on your spec when the task starts and records the
    result in it. Until then the section "Route" is empty on purpose.

## The fixed interface of the engines

So that T3, T4 and the reference of T6 can be written without waiting for each other. Names of rows and columns are
those of the [data model](../data-and-api.md).

```python
# organization/engine/network.py (T3)
def analyse(events: pl.DataFrame, limits: NetworkLimits,
            progress: Callable[[], None]) -> Network: ...
# events: case_id, activity, lifecycle, timestamp, source_sequence, resource
# Network: the totals of organization_result, and the frames resources, pairs, cases, handovers; checksum()
# raises TooManyResources or TooManyResourcePairs before a pair or a row is built

# organization/engine/rule.py (T3)
def read_rule(body: bytes, limits: RuleLimits) -> Rule: ...      # raises RuleRefused(rule, limit, count, position)
def read_canonical(document: bytes, name: str) -> Rule: ...      # stored bytes only, under no limit
# Rule: name, canonical (bytes), checksum, conditions, start, end, within_seconds

# organization/engine/sla.py (T3)
def evaluate(events: pl.DataFrame, rule: Rule, progress: Callable[[], None]) -> Evaluation: ...
# events: the columns above without resource, and for condition i the columns value_i (text or null)
# and recorded_i (boolean). The engine receives text: a value that was a number or a boolean in the file
# arrives in its text form, and a list or an object as recorded without a text (data model, section 2)
# Evaluation: the totals of sla_result, and the frame cases; checksum()

# organization/engine/invariants.py (T3)
def network_violations(network: Network, *, events: int, cases: int) -> list[str]: ...
def evaluation_violations(evaluation: Evaluation, *, events: int, cases: int) -> list[str]: ...
```

`progress` is called at least once for every 100,000 events read through, so that the pipeline can renew its lease.
The pipeline stores nothing while a `violations` function returns a line.

## Who may not see what

| Task | Does not open |
| --- | --- |
| T1 | `docs/engineering/ai-engineering/phase-07/evidence/`: the script and both outputs. The engines do not exist yet |
| T3 | The script `evidence/p07_measurements.py`; the reference and its tests, once T6 has written them. It may read T1's fixtures and the two saved outputs |
| T6 | `apps/api/src/pulse/modules/organization/engine/` until its reference is committed; afterwards it reads everything and edits tests only |
| T7 | The handoff reports of the tasks, until its own findings are written |
