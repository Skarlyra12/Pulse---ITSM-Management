# Phase 04.1: orchestration facts

Recorded by the coordinator for the acceptance report (T10) and the G2 report. Orca Run
`run_dbab6ba98de7`. Phase base `f31b7d3` (`origin/main`). Times are local commit times.

## Tasks, routes and outcomes

| Task | Role | Route (model, effort) | Ran as | Result |
| --- | --- | --- | --- | --- |
| T1 ADR-0038 | architect | Sonnet, medium | Orca worker | `594ccf0`, merged `198c70e` |
| T2 engine (TB-02) | engineer | Opus, high | Orca worker | `178f276`, `8c59849`, merged `9a25a79` |
| T3 error (TB-03) | engineer | Sonnet, medium | Orca worker, one fix round | `7150dc6`, `6ff33ba`, `bc609b2`, `3421fb8`, merged `491928c` |
| T4 web (TB-08, TB-10) | engineer | Sonnet, medium | Orca worker | `3c3d0fe`, `9ad1adc`, merged `3cb720b` |
| T5 bounds (TB-05, TB-07) | engineer | Sonnet, medium | Orca worker | `339d848`, `b1bba96`, `910631d`, `e731c22`, `20cf8ea`, merged `6cb4f2a` |
| T6 threat model | architect | Sonnet, medium | Orca worker | `d6a36ee`, merged `8b291d8` |
| T7 QA | qa-engineer | Sonnet, medium | Orca worker | `0c71e00`, `e2f9eb6`, `079e1ff`, merged `a33501a` |
| T8 security audit | security-auditor | Sonnet | guarded read-only subagent | conditional pass on `a33501a` |
| T9 independent review | independent-reviewer | Opus, high | guarded read-only subagent | request changes on `a33501a` |
| T4b fix round (R-1, R-4, axe) | engineer | Sonnet, medium | Orca worker | `74b741c`, `f7e4526`, merged `a817e96` |
| T6b fix round (M2, R-3, m4) | architect | Sonnet, medium | Orca worker | `211ac12`, merged `c44b75b` |
| T10 acceptance report | architect | Sonnet, medium | Orca worker | `cf06bdb`, corrected in `15f5237` |
| T1b ADR-0038, option C | architect | Sonnet, medium | Orca worker | `4b3983d`, merged `220991f` |
| T2b engine, option C | engineer | Opus, high | Orca worker | `852b0bb`, `3a2f992`, `082c141`, `1a60f14`, merged `2ec632e` |
| T7b real 1.0.0 compatibility | qa-engineer | Sonnet, medium | Orca worker | `f1ee165`, `3f485c6`, `0f0515d`, `7b9eec3`, merged `0f5b374` |
| T9 second review | independent-reviewer | Opus, high | fresh guarded read-only subagent | approve with findings on `0f5b374` |
| T10b documents | architect | Sonnet, medium | Orca worker | `cb38615` |
| T7c test fixes | qa-engineer | Sonnet, medium | Orca worker | `a09f41b`, `26dd1d2` |

The first T6 task was cancelled before it started, because it lacked its dependency on T5, and
was created again.

## Gates run by the coordinator

| Commit | Command | Result |
| --- | --- | --- |
| `7150dc6`, then its final form `3421fb8` on the old code (T3 tests) | `make test` | 1 failed, 389 passed: the new test fails without the fix. The first run failed for the wrong reason (a 5,000-character name was refused earlier), so it was repeated with 4,096 |
| `b1bba96` (T5 tests, no fix) | `make test` | 10 failed, 394 passed (`integer out of range`) |
| `20cf8ea` (T5) | `make check` | exit 0: 404 API, 158 web |
| `178f276` (T2 tests, no fix) | `make test` | 5 failed, 403 passed |
| `8c59849` (T2) | `make check` | exit 0: 408 API, 158 web |
| `0c71e00` (T7, first commit) | `make check` | invalid: stopped at its 30-minute limit. The coordinator ran it while T7 ran its own tests; both use Redis database 15 as the queue |
| `a33501a` (T7 merged) | `make check` | exit 0: 414 API, 158 web |
| `a33501a` | `make e2e` | **failed**: 30 passed, 1 failed, 2 not run. axe `scrollable-region-focusable` on the executions table at 1440 px, introduced by TB-08 |
| `a817e96` (fix round merged) | `make check` | exit 0: 414 API, 159 web, import contracts 11 kept |
| `a817e96` | `make e2e` | 33 passed, no axe violation |
| `15f5237` (first G2 report) | `make check`, `npm run build`, `make e2e` | exit 0: 414 API, 159 web; build passed; 33 of 33 |
| `0f5b374` (T2b and T7b merged) | `make check` | **failed**: 1 failed, 435 passed. An unreliable test (evidence/reviews.md), not the product |

The gates on the final commit are in the G2 report.

## Interruptions of the owner

| # | What | Cause |
| --- | --- | --- |
| 1 | GX-1 decision on ADR-0038 | Planned governance gate |
| 2 | GX-1 could not be entered in Orca by the owner | Orca limitation; resolved by the one-time exception in `g1-decision.md` |
| 3 | Docker had stopped (2026-12-20) | Environment; the owner restarted it |
| 4 | T4 worker permission prompt (python heredoc) | The coordinator denied it with instructions |
| 5 | T4b worker permission prompt (python heredoc) | Approved by a person in Orca |
| 6 | ADR-0038 determinism under `disambiguate` (options A, B, C) | Contradiction found by T2; option C chosen at G2 |
| 7 | TB-08: whether the API fills the earlier execution's activity | Plan premise found false by T9; accepted as partial delivery at G2 |
| 8 | G2: conditional go, with option C, TB-08 as partial and a real 1.0.0 compatibility proof | Planned governance gate |
| 9 | T7b and T2b permission prompts (heredocs) | The coordinator denied both with instructions |
| 10 | Whether to exempt six false findings of the secret scan | Found by the coordinator before the T7b merge; the owner authorized six exact exceptions (`4c66973`) |

## Where the framework had to be adapted, or fell short

- **The plan's premise for TB-08 was wrong.** The plan and the T4 spec said the data was
  "already in the contract". The field exists, but the API never fills it. T4, its tests and
  T7 used mock data the API does not produce, so the false label reached the G2 review. The
  independent review found it.
- **The end-to-end suite ran late.** T4 changed the UI on 2026-12-18; `make e2e` first ran on
  2026-12-21 and found the accessibility failure at once. Running it when a UI task merges
  would have found it three days earlier.
- **Shared test queue.** Two API test sessions cannot run at the same time. The coordinator
  broke this once and lost about 30 minutes and one worker run.
- **Sandbox and `uv`.** `make lint`, `make typecheck` and any chained `make` command fail in a
  worker's sandbox; only `make check` and `make test`, run alone, work (AER-23).
- **Stale local `main`.** The review specs said `git merge-base main HEAD`, but the local
  `main` still points at PR #8. The reviewers were given `f31b7d3` explicitly.
- **Not reproduced live.** The sandbox blocks connections to the local API, so the audit's
  cursor findings on the event and rejection lists (M1, m3) are confirmed by reading the code
  only.
- **Leftovers.** Five `pulse_test_*` databases from stopped runs remain in the shared
  PostgreSQL. They are harmless and were not removed.
- **Worktrees.** The worker worktrees and branches of this phase are kept for the owner's
  review.

No Codex, paid API, retrieval or embeddings were used. Nothing was pushed.
