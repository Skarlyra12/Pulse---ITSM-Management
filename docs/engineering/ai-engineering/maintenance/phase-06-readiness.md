# Readiness for Phase 06 (conformance checking)

- Date: 2026-12-23. Written by the coordinator after FM-01, TB-13 and TB-28. Phase 06 has **not** started; it starts with the owner's
  brief and a G0, as every phase.
- The roadmap's exit criterion for Phase 06: on noisy synthetic logs, the flagged cases equal the injected-deviation ground truth
  exactly, in all three scenarios.

## 1. The owner's conditions

| Condition (G2 of Phase 05, G3) | State | Evidence |
| --- | --- | --- |
| Phase 05 merged and closed | Done | Pull requests #15 and #16 on `main` |
| FM-01, routine stack commands | Built, validated, enabled. **Not merged:** local branch | [Design and results](fm-01-routine-stack-commands.md) |
| TB-13, one copy of the job code, own reviewed task | Built and reviewed. **Not accepted, not merged:** local branch; ADR-0043 is *Proposed* | [Brief and result](tb-13-job-pipeline.md) |
| TB-28, the intermittent web test | Cause found by reading, test corrected. One part open: an integration failure whose name was never captured | Backlog row TB-28 |
| Resource cleanup | Databases, container backup and npm cache removed. **26 finished worktrees wait** for the owner's script | Closure report of Phase 05 |

Phase 06 is ready to be briefed once the two branches are merged and ADR-0043 is accepted. Nothing else blocks a G0.

## 2. What Phase 06 will meet in the code

- **A fifth job type costs less now.** A conformance run is a leased job like the other four: it provides its claim and its
  `_process` and inherits the runner of `pulse.leasing` (ADR-0043). Its events, failure texts and stage names should be added to
  the parity test file with its first commit.
- **The boundary between analytics and discovery is still loose** (TB-29): analytics receives discovery's own types. Conformance
  will read stored models too. Deciding the transfer objects at G0, before a second reader copies the pattern, is cheaper than
  after.
- **Source order** (TB-17, ADR-0038, ADR-0039): replay and alignments depend on the order of events inside a case. Events with
  equal timestamps keep their source order today, and the variant explorer says so on every row. Phase 06 needs the same decision
  stated at G0: which order a replay uses, and how a case whose order is not recorded is flagged, so that "deviation" never means
  "unrecorded order".
- **Imported models** are new input (the roadmap names them). That is a new trust boundary: format, size limits and a threat-model
  entry belong in the brief.
- **The exit criterion needs new synthetic data:** three noisy scenarios with injected deviations and their ground truth. The
  generator and the hand-checked truth should come first and be written by another agent than the engine, as in Phase 05.

## 3. Open backlog that touches Phase 06

| Row | Why it matters now |
| --- | --- |
| TB-22 | Mandatory before a public demo. Not a condition of Phase 06 |
| TB-27 | One gate at a time, 7 to 8 minutes each. TB-13 needed eight green gates in a row, about an hour of waiting. A phase with parallel workers will wait on this |
| TB-28 (b) | Capture the test's name at the next failure; do not run two gates at once |
| TB-06 | Nothing removes old results; conformance results will add to it |
| TB-25 | A variants comparison does not renew its lease. Unchanged by TB-13 on purpose (it changes behaviour) |
| TB-29 | See section 2 |

## 4. The environment

- **Stack commands:** `make app-refresh`, `make app-stop` and `make db-report` run without a question; the rehearsal of a migration
  is one approval (`make migration-rehearsal`). Phase 06 will add tables, so the rehearsal gets its first real use there. The full
  benchmark waits for its first authorized use.
- **Disk:** 21 GiB free of 460. The 26 finished worktrees are the largest thing left to remove. New workers should reuse finished
  worktrees until then.
- **CI:** still refused by the account's billing lock; evidence stays local, on the exact commit.
- **Codebase map:** two sections were corrected by hand for TB-13; a regular refresh is due at the start of Phase 06.
- **Framework:** frozen by the owner after FM-01. No change is planned.

## 5. Order proposed

1. The owner merges FM-01, then TB-13 (which is built on it), each with a merge commit.
2. The owner accepts ADR-0043 and confirms the answers taken in TB-13.
3. The owner writes or orders the Phase 06 brief; G0 decides the three points of section 2 (order in a replay, imported models,
   transfer objects).
