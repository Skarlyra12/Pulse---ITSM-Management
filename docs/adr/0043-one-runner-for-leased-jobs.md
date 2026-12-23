# ADR-0043: The leased job pipelines share one runner

- Status: Accepted (owner, 2026-12-23; merged with TB-13 as pull request #18)
- Date: 2026-12-23
- Amends: ADR-0021 (the consequence "Runner duplication") and the notes on the copied job code in ADR-0030 and ADR-0040

## Context

ADR-0021 put the lease protocol into `pulse.leasing` and kept the `run()` skeleton of each job pipeline in its module. Its
consequence "Runner duplication" gave the reason: two callers, whose failure handling differs, and a shared runner "would need
callbacks for claim, process, fail and logging: a workflow framework for two callers. Not extracted; revisit if a third job type
repeats the same shape."

There are four now: ingestion, discovery, analytics (ADR-0030) and variants (ADR-0040, one pipeline for three computations). Three
of them repeat the same `run()`, the same lease helpers and the same stopwatch line for line; all four repeat the retry options of
the task. A fix to the lease handling has to be made four times (backlog TB-13). The owner accepted the fourth copy for Phase 05
(G0 decision D8) on the condition that the copies are merged before Phase 06.

## Decision

`pulse.leasing` gets a base class, `LeasedPipeline`, with what the copies repeat: the claim in its own transaction, the busy and
skipped outcomes, the attempt limit, the handling of classified, transient and unexpected errors, the renewal, the heartbeat, the
fenced failure and the release after a transient error. It also holds the stopwatch and the retry options of a job task.

Each module keeps what differs in behaviour:

- how a job is claimed (its `jobs.claim`) and everything it reads, checks, computes and publishes (`_process`), with its own order
  of checks, stage names and transactions;
- ingestion's failure handling (report, staging data, rejections, staged file) and its two drifted behaviours after an unexpected
  error and after a failed release, as overrides;
- its task module, its reconcile task and its settings. `pulse.leasing` imports no module and no settings.

The lease protocol of ADR-0021 is unchanged: states, claim, fencing, reconciliation and the order of renewal, lock, publication and
completion. Task names, log events, failure codes and texts, stage names and retry options are unchanged. No table and no API
response changes.

This replaces the consequence "Runner duplication" of ADR-0021 and the notes on the copied machinery in ADR-0030 and ADR-0040. The
rest of those records stands.

## Alternatives considered

- **A function with callbacks.** The form ADR-0021 warned about. The tests of all four modules replace and override methods of the
  pipeline classes (`_heartbeat`, `_publish`, `_process`, `run`); a base class keeps those names, a function would not.
- **Merging `_process` as well.** The three analytical pipelines look alike there, but they check in different orders, time
  different spans and write different stage names. A template would change stored timings and which failure code wins.
- **A generic job table.** Rejected in ADR-0021; nothing has changed that.
- **Leaving four copies.** The condition of decision D8 forbids it.

## Consequences

- A lease fix is made once.
- What a pipeline logs and stores was pinned by no test. A parity test file, written against the old code first, now pins the log
  events, the failure texts and the task options of all four modules, and the stage names of the three that store timings (for
  variants, of the grouping). A second file pins that the last allowed attempt still runs and the exact set of task options.
- The base class holds the heartbeat's logic but not its name: two existing tests override `_heartbeat` with different arguments,
  so each pipeline keeps a one-line `_heartbeat` of its own.
- A base class invites more sharing. Merging `_process`, the timings, the engines or the reconcile tasks is a separate decision.
- Ingestion still differs in two logged behaviours from the other three; unifying them is a visible change and was not made here.
- The boundary between analytics and discovery (analytics receives discovery's types through return values) is not touched; it
  has its own backlog row.
