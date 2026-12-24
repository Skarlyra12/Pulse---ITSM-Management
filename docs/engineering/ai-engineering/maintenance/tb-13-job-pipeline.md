# TB-13: one runner for the four leased job pipelines

- Status: **accepted by the owner and merged** (2026-12-23, pull request #18, merge commit `240afbe`). ADR-0043 is accepted, and
  the owner confirmed every answer of section 7 as taken. The owner had ordered the task to be completed with behaviour preserved,
  so the coordinator took the behaviour-preserving answer to each question. Section 10 has the result.
- Ordered by the owner (G0 decision D8, 2026-12-21): "consolidate the four copies of the shared job infrastructure. Preserve existing
  behavior, contracts and module boundaries." Mandatory before the Phase 06 brief. Plan of record:
  [Phase 05 plan, section 12](../phase-05/plan.md). Backlog row: [TB-13](../../technical-backlog.md).
- One engineer, one independent review. No migration, no contract change, no new dependency, nothing outside `apps/api` except docs.

## 1. What is repeated, and what is not

`pulse.leasing` already holds the protocol (`LeasedJobs`, `Lease`, `Outcome`, `TRANSIENT_ERRORS`, `CeleryJobQueue`), and each module's
`jobs.py` is a thin binding of it. The copies are in `pipeline.py` and `tasks.py` of `ingestion`, `discovery`, `analytics` and `variants`:

| Repeated four times | Stays in the module, because it differs in behaviour |
| --- | --- |
| `run()`: claim, busy or skipped, attempt limit, the five `except` arms, the outcome | `_process()`: what is read, checked, computed and published, and in which order |
| `_renew`, `_heartbeat`, `_fail`, the release after a transient error | The stage names and what each one measures (section 5) |
| The stopwatch class (`_Stopwatch` twice, `Clock` once) | The failure of a job: ingestion also discards staging data, rejections and the staged file |
| The retry options of the `@shared_task` that runs a job | The task modules themselves, their `_engine()` and their reconcile tasks (tests patch them by name) |

`_process()` is **not** merged. The three analytical pipelines look alike there, but they check in different orders, time different
spans and write different stage names; a shared template would change stored timings and which failure code wins.

## 2. Scope and non-goals

In scope: the runner in `pulse.leasing`; the four pipelines moved onto it, one commit each; the shared stopwatch and task options;
deleting the unused `get_stored_model`; a new test file that pins what no test pins today (section 5).

Not in scope:

- Any change to task names, queue names, log event names, failure codes and texts, stage names, retry counts, lease lengths,
  transaction boundaries or the order of commit and publication.
- One engine per worker instead of four, a shared reconcile task, a base class for the `Claimed*` dataclasses, a generic job table
  (rejected in ADR-0021). Each is a separate decision.
- **The boundary leak of the same backlog row stays open.** Analytics receives discovery's ORM row and engine types through seven
  calls of `discovery.service` (`get_model`, `node_labels`, `get_activity`, `get_graph_view`, `transition_pairs`) and through
  `StoredModel.graph`. Closing it changes the return types of discovery's public interface and the reading code of analytics:
  separable, but not small, and unrelated to the lease (decision D-5).

## 3. The runner

Added to `apps/api/src/pulse/leasing.py`. It is one base class, because the tests replace and override methods on the pipeline classes
(`_heartbeat`, `_publish`, `_report`, `_process`, `run`); callbacks passed to a function would break them.

```python
class Stopwatch: ...                   # timings, measure(stage, started); was _Stopwatch (twice) and Clock (variants)
class JobFailedError(Exception): ...   # code, detail; the four *FailedError classes subclass it and keep their constructors
class Claimed(Protocol): ...           # id, attempts, lease: what every Claimed* dataclass already has

LEASED_TASK: Final = {"bind": True, "autoretry_for": TRANSIENT_ERRORS, "retry_backoff": 2,
                      "retry_backoff_max": 60, "retry_jitter": True, "max_retries": 5}

class LeasedPipeline(Generic[J]):      # J bound to Claimed
    jobs: ClassVar[LeasedJobs]                 # the module's JOBS
    logger: ClassVar[Any]                      # the module's structlog logger, so its name does not change
    events: ClassVar[str]                      # "variants" gives "variants.claimed", "variants.busy", ...
    failure: ClassVar[type[JobFailedError]]    # caught as a classified failure; built for the two codes below
    subject: ClassVar[str]                     # "<subject> was attempted N times without finishing"
    unexpected_event: ClassVar[str] = "unexpected_error"
    internal_detail: ClassVar[str] = "an unexpected error occurred; quote the job ID"

    def __init__(self, engine: Engine, owner: str | None, *, lease_seconds: int, max_attempts: int) -> None: ...
    def run(self, job_id: uuid.UUID) -> Outcome: ...                       # the skeleton, once
    def _claim(self, connection: Connection, job_id: uuid.UUID) -> J | None: ...   # module: its jobs.claim
    def _process(self, job: J) -> None: ...                                        # module: unchanged body
    def _log_context(self, job: J) -> dict[str, Any]: ...                  # {}; variants adds kind
    def _fenced(self, job: J, **values: Any) -> ContextManager[Connection]: ...    # begin, then renew: every write transaction
    def _renew(self, connection: Connection, job: J, **values: Any) -> None: ...
    def _heartbeat(self, job: J, **values: Any) -> None: ...               # one fenced, empty transaction
    def _throttled_heartbeat(self, job: J) -> Callable[[], None]: ...      # from variants: min(5 s, lease / 4)
    def _fail(self, job: J, failure: JobFailedError) -> bool: ...          # True if this attempt still owned the job
    def _release(self, job: J) -> None: ...                                # after a transient error, before the re-raise
```

What each module passes in:

| Module | `events` / `subject` | Constructor | Overrides besides `_claim` and `_process` |
| --- | --- | --- | --- |
| variants | `variants` / `the computation` | `(engine, settings, owner=None)`, as today | `_log_context` (`kind`); uses `_throttled_heartbeat` |
| analytics | `analytics` / `analytics` | as today | none |
| discovery | `discovery` / `discovery` | as today | none |
| ingestion | `ingestion` / `the import` | `(engine, settings, *, owner=None, writer=None)`, as today | `unexpected_event = "internal_error"`; `internal_detail` ends in "when reporting"; `_fail` (report, staging, rejections, file); `_release` (see D-3); `_heartbeat(job, records)` |

Rules for the code:

- `pulse.leasing` takes `lease_seconds` and `max_attempts` as numbers and imports no settings. Each pipeline's `__init__` keeps its
  signature and passes its own two settings.
- The runner reaches `_heartbeat`, `_fail` and `_process` through `self`, so a test's override is used. Log fields are bound in
  today's order: `job_id`, the module's context, `attempt`.
- Every name a test imports or replaces stays in its pipeline module: the pipeline class, the `*FailedError`, `COMPUTATIONS`,
  `library_versions`, `group`, `read_trace_events`, `discover_ordered`, `analyse_ordered`, `read_analysis_events`, `violations`.
- `tasks.py` changes in one place per module: `@shared_task(name=TASK_NAME, **LEASED_TASK)`.
- Ingestion's `_heartbeat(job, records)` differs from the base signature. One `type: ignore[override]` with its reason is accepted;
  renaming it is not, because a test overrides it.

Five corrections to the listing above, found by the engineer when reading the code and tests (2026-12-23); they are binding:

1. D-2 needs one boolean class attribute on `LeasedPipeline` that the listing lacks: whether `failed` or `lease_lost` is logged after
   an unexpected error. True by default, false for ingestion.
2. The base is `_heartbeat(self, job)`, without `**values`: a test subclasses a pipeline with that signature, and tests are
   type-checked. Ingestion passes its record count through `_fenced` or `_renew`.
3. Ingestion's `_fail` takes its own error class: a second `type: ignore[override]` with its reason, or a narrowing check, is accepted.
4. `LEASED_TASK` is typed (a `TypedDict` with `bind: Literal[True]`), so that the task decorator keeps its type.
5. Correction 2 did not hold either: one existing test overrides `_heartbeat(self, job)` and another `_heartbeat(self, job, records)`,
   and the type checker compares an override with every ancestor. So the name `_heartbeat` is not in the base class. The base holds
   the logic as `_beat(self, job, **values)`; each pipeline keeps a one-line `_heartbeat` with its own signature that calls it. The
   throttled heartbeat has one user and stays in the variants pipeline. No test is edited and no `type: ignore` is needed for it.

## 4. Steps

One branch, one commit per step. After **every** step: `make check` passes, and the three diffs of section 5 are empty.

| Step | Commit | Also true afterwards |
| --- | --- | --- |
| 0 | The parity tests (section 5), written against today's code. No source change | They pass on the base commit |
| 1 | The runner in `pulse.leasing`; variants on it | `test_the_lease_is_not_renewed_for_every_row` still counts 3 renewals |
| 2 | Analytics on it | `end_to_end_ms` is still written; `analyse_ordered` still receives `clock.timings` |
| 3 | Discovery on it | Discovery still writes **no** `end_to_end_ms` |
| 4 | Ingestion on it | The staged file and the staging data survive a lost lease; `max_retries` is still 5 |
| 5 | Delete `get_stored_model`, its helper `_stored` and its `__all__` entry in `discovery/service.py` | No caller in `src` or `tests` (checked for this brief) |
| 6 | Only with D-4: a comparison renews its lease | One new test, in a new file |

The module docstrings that call the code a copy (`leasing.py`, `variants/pipeline.py`) are corrected in the step that makes them untrue.

## 5. Proof

**Must pass without any edit to them** (`git diff <base> -- apps/api/tests` shows only added files):

- reliability, in `tests/integration/`: `test_reliability.py`, `test_ingestion_pipeline.py`, `test_ingestion_api.py` (ingestion);
  `test_discovery.py`; `test_analytics.py`; `test_variants.py`, `test_variants_reconciliation.py`; `test_worker.py` (task names, schedule);
- pinned checksums: `apps/api/tests/unit/test_dfg_engine.py`, `test_variants_grouping.py`, `test_variants_comparison.py`,
  `test_variants_clustering.py`, the integration files of discovery and variants, and `tests/fixtures/**`.

**No test needs an import change.** Each imports from the module's own `pipeline`, `jobs` and `tasks`, and those names stay. If one
does need a change, the engineer stops and reports it.

**Also empty:** `git diff <base> -- packages/contracts apps/api/src/pulse/migrations apps/api/pyproject.toml apps/api/uv.lock`.

**Not pinned by any test today**, so step 0 pins it first, in the new file `apps/api/tests/integration/test_job_runner_parity.py`,
for each of the four modules, with exact values and without retries, sleeps or tolerant matching:

- the log events of an attempt and their fields: `claimed`, `completed`, `failed` with its code, `busy`, `skipped`, `lease_lost`,
  `transient_error`, and `unexpected_error` (`internal_error` for ingestion). No test captures structlog events;
- the stored `error_detail` of `attempts_exhausted` and of `internal_error` (the tests assert the code only);
- the exact set of stage names per module (discovery and analytics are asserted with `>=`, so an added key would pass);
- that discovery ends an exhausted job as `attempts_exhausted` (it is the one module with no such test);
- the retry options of the three other run tasks (only ingestion's `max_retries` is asserted).

## 6. Boundaries and ADR-0021

**Import contracts** (`apps/api/pyproject.toml`, unchanged): `pulse.leasing` is platform code and may import no `pulse.modules`,
`pulse.main`, `pulse.worker`, `pulse.health` or `pulse.synthetic`. So the runner cannot lock a dataset or read events; that stays in
`_process`. The three engine packages may not import `pulse.leasing`; an engine keeps receiving a plain `Callable[[], None]` for
progress. Modules import `pulse.leasing` directly, as today, and each other only through `service`. No contract is added or loosened.

**ADR-0021 needs a record.** The lease protocol it describes does not change. But its consequence "Runner duplication" states the
opposite of this task: "The `run()` skeletons stay per module ... a shared runner would need callbacks for claim, process, fail and
logging: a workflow framework for two callers." There are four callers now. Accepted records are immutable, so the architect drafts
**ADR-0043** (*Proposed*; amends that consequence of 0021, and the notes in 0030 and 0040) before step 1 (decision D-1).

## 7. Decisions for the owner

| # | Question | Recommendation |
| --- | --- | --- |
| D-1 | Accept a new ADR-0043 that reverses the "Runner duplication" consequence of ADR-0021? | Yes; without it the code contradicts an accepted record |
| D-2 | After an unexpected error, ingestion logs neither `ingestion.failed` nor `ingestion.lease_lost`; the other three log one of them. Keep the difference, or let ingestion log like the others? | Keep it until decided: one class flag. Letting ingestion log is a visible change, so it is the owner's |
| D-3 | When the release after a transient error fails too, ingestion logs `ingestion.release_failed` and re-raises the first error; the other three raise the second one. Keep both behaviours, or give all four ingestion's? | Keep both: ingestion overrides `_release`. Unifying adds three log events |
| D-4 | TB-25 says a comparison does not renew its lease and that "the lease belongs to TB-13". Fixing it changes behaviour and needs a `progress` argument in the pure engine's `compare` (default: none, so its unit tests stay). In this task as step 6, or left in TB-25? | Step 6, its own commit and test; if `compare` has no loop to call it from, report and leave it |
| D-5 | The boundary leak: the remaining part of TB-13's row, or a new row? | A new row, so TB-13 can close |
| D-6 | The plan says "one merge each"; this brief has one branch with one commit per module and one merge | One branch: the four steps share the runner, and each commit is green on its own |

D-2 and D-3 are the two places where the copies have drifted and a plain merge would change what is logged. The spec preserves both.

**Taken for the work (2026-12-23), for the owner to confirm at the review:** D-1 [ADR-0043](../../../adr/0043-one-runner-for-leased-jobs.md)
is drafted as *Proposed*; D-2 and D-3 keep today's behaviour; D-4 is **not** part of this task, because it changes behaviour and an
engine signature: it stays in TB-25, and step 6 is dropped; D-5 a new backlog row at closure; D-6 one branch. The branch starts from
the FM-01 branch (`1a526dc`), not from `main`, because FM-01 was not merged then; the diffs of section 5 are taken against `1a526dc`.
**Confirmed by the owner on 2026-12-23:** all of the above, and ADR-0043 accepted.

## 8. Risks

- **A silent change in what is logged or stored.** Nothing pins it today; step 0 does, before any source change. If structlog's
  cached loggers make capturing hard, that is reported, not worked around in `src`.
- **Method lookup.** Tests patch `VariantPipeline._heartbeat` and `IngestionPipeline.run` on the class and subclass three pipelines.
  Inherited methods behave the same only if the runner always goes through `self`.
- **Settings read once.** The runner gets the lease length at construction, not at each renewal: equal unless a `Settings` object
  is changed after it was handed over.
- **The base class invites more.** Merging `_process`, the timings or the engines is refused in section 2.
- **One stack.** The integration tests need PostgreSQL and Redis (`make services`, with the owner's approval); one gate runs at a time.

## 9. Task spec

```markdown
Move the four leased job pipelines onto one runner in pulse.leasing

## Role
engineer. Read `.claude/agents/engineer.md` and follow it.

## Goal
`run()`, the lease helpers, the stopwatch and the task retry options exist once, in `pulse.leasing`; the pipelines of variants,
analytics, discovery and ingestion use them; what a job does, stores and logs is unchanged.

## Base
- Branch: `maintenance/tb-13-job-pipeline`, created from `main`
- Commit: 9c5006078db0612eb7f8838a4626f78a583b8d5d

## Context sources
1. `docs/engineering/ai-engineering/maintenance/tb-13-job-pipeline.md` (this brief): sections 3 to 6 are binding.
2. ADR-0043 once accepted; ADR-0021, ADR-0015, ADR-0030, ADR-0040.
3. `apps/api/src/pulse/leasing.py`; `pipeline.py`, `tasks.py` and `jobs.py` of the four modules; the import contracts in
   `apps/api/pyproject.toml`; the test files of section 5, to see what they patch and override.

## May edit
- `apps/api/src/pulse/leasing.py`
- pipeline.py and tasks.py of the four modules variants, analytics, discovery and ingestion under `apps/api/src/pulse/modules/`
- `apps/api/src/pulse/modules/discovery/service.py` (step 5 only: the deletion)
- `apps/api/tests/integration/test_job_runner_parity.py` (new, step 0; not edited afterwards)
- Step 6 (D-4) is dropped: `apps/api/src/pulse/modules/variants/engine/comparison.py` is not edited

## Must not edit
Every existing file under `apps/api/tests/`; `jobs.py`, `models.py`, `service.py` (except the deletion), `api.py` and `schemas.py` of any
module; `pulse/config.py`, `pulse/worker.py`, `pulse/celery_app.py`; migrations; `apps/api/pyproject.toml`, `uv.lock`;
`packages/contracts/**`; `apps/web/**`; `docs/adr/**`; `Makefile`, `compose.yaml`, `scripts/**`, `.claude/**`.

## Constraints
- The steps of section 4, in that order: one commit per step, each one green.
- No change to task names, queue names, log event names and fields, failure codes and texts, stage names, retry options, lease
  lengths, transaction boundaries or the order of renewal, dataset lock, publication and completion.
- D-2 and D-3 are preserved as they are today unless the owner's answer in this spec says otherwise.
- No new dependency. No retries, sleeps or weakened assertions in tests. No abstraction beyond section 3.

## Acceptance evidence
- After each step, with the command and its result: `make check` passes (it includes the import contracts, none of them changed).
- `git diff 9c50060 -- apps/api/tests` lists only added files; the other diff of section 5 is empty.
- `test_job_runner_parity.py` passes on the commit of step 0 and, byte for byte the same, on the last commit.
- The handoff names the lines removed and added per module, and every place where the code could not follow section 3.

## Deliverable
The commits of section 4 on the task branch and a handoff report in the format of
`docs/engineering/ai-engineering/templates/handoff-report.md`.

## Escalate when
- an existing test needs any edit, or a parity test cannot pass on both the old and the new code;
- preserving a behaviour needs a hook that section 3 does not have;
- a change is needed in `jobs.py`, a model, the settings, the contracts or a migration;
- `compare` offers no place to report progress (D-4).

Placement: this machine (local), set up on this machine.
```

## 10. Result (2026-12-23)

Branch `maintenance/tb-13-job-pipeline`, on top of the FM-01 branch (`1a526dc`). Merged into `main` by the owner on 2026-12-23
as pull request #18 (`240afbe`), after FM-01 (pull request #17, `47fe723`); see "After the merge" below.

| Commit | What | `make check` |
| --- | --- | --- |
| `7214fc6` | Parity tests, against the old code | 1,276 API tests, 370 web tests, 14 contracts |
| `00ac744` | The runner in `pulse.leasing`; variants on it | same |
| `3032253` | Analytics on it | same |
| `60eb93a` | Discovery on it | same |
| `031663a` | The heartbeat's name stays in the modules (correction 5) | same |
| `7a62ba6` | Ingestion on it | same |
| `fcd18e6` | `get_stored_model` deleted | same |
| `92311a8` | Review fixes: ingestion's own renewal; two limits pinned | 1,281 API tests, 370 web tests, 14 contracts |

- **Source:** 10 files, 301 lines added and 345 removed. The four `run()` skeletons, the lease helpers, three stopwatches and four
  sets of task options exist once. The line count hardly falls, because the runner carries the comments that explain it.
- **Proof of section 5:** against `1a526dc`, the tests differ by two added files only; contracts, migrations, `pyproject.toml` and
  the lockfile do not differ; the parity file is byte for byte the one of `7214fc6`.
- **End to end:** after `make app-refresh` on `8a56e3d`, `make e2e` passed, 44 of 44, with real workers running jobs of all four
  kinds. The stack was not refreshed again for `92311a8`.
- **Independent review** (by reading; it ran nothing): approve with findings, behaviour preserved in all four modules. Minor: the
  renewal of ingestion bypassed its module's function (restored in `92311a8`); the attempt limit's boundary and the exact task
  options were pinned by nothing (pinned in `92311a8`); the codebase map and one sentence of ADR-0043 described the old state
  (corrected). Left: `release` and `is_in_progress` of `ingestion/jobs.py` have no caller now (TB-29).
- **Two stops on the way.** The first gate could not start because this brief named four paths that do not exist; the type checker
  refused ingestion's heartbeat against an existing test. Both are in the corrections of section 3.
- **Not verified:** nothing ran under load or with a lease that really expires in a worker, beyond what the existing tests do.

**After the merge (2026-12-23).** The owner asked for the end-to-end suite on the exact final commit before publication; the branch
was already merged when the request was read, so the checks ran on the merged `main` (`240afbe`), whose tree is the tree of the
branch's last commit `c0ee41e` (`git diff --stat`, empty):

- `make app-refresh` (schema version `b7d3f9a2c6e1`, unchanged), then `make e2e`: 44 of 44 passed, with real workers.
- `make check`: exit 0; 1,281 API tests, 370 web tests, 14 import contracts kept.
- Remote CI is not evidence: the four latest runs on `main`, these two merges among them, end as failures. Their jobs were not
  inspected; the account's billing lock (EX-1) has not been reported lifted, so CI counts as not executed.
