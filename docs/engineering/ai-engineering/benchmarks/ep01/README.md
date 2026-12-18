# EP-01: multi-agent engineering benchmark

Does an Orca-orchestrated Claude workflow with Architect, Engineer and Reviewer roles give
measurable benefits over a single Claude agent? One small, reproducible experiment, run on
2026-12-18 on branch `engineering/phase-00-bootstrap` at `e54aeb0`, under the EP-00.1
policy as accepted for a controlled pilot. It is evidence from **one task, one run per
approach and one model**: directional, not statistical.

## Summary

| | A: single agent | B: Architect → Engineer → Reviewer → fix |
| --- | --- | --- |
| Hidden acceptance suite (29 checks) | **29/29** | **29/29** (also 29/29 before review) |
| Own tests | 27 pass | 44 pass |
| Defects left that the review and probes found (task rules) | **2** (R-2, R-3), plus R-1 (disputed, see below) | **0** |
| Blind quality review (correctness, readability, maintainability, tests; 1–5 each) | 4, 4, 3, 3 = **14/20** | 5, 4, 5, 5 = **19/20** |
| Wall-clock time | **69 s** | **332 s** (4.8×): 297 s of agent work, 36 s of handoffs |
| Agent sessions / dispatches | 1 / 1 | 3 / 4, plus 3 coordinator handoffs |
| Tool calls | **8** | **43** (5.4×) |
| Human approval interruptions | **0** | **1** (a script edit escalated by auto mode's classifier; denied by the coordinator with guidance) |
| Tokens | Not exposed by Orca (see "Measurement") | Not exposed by Orca |
| Subscription allowance | Whole EP-01 session: Claude 5-hour window 12% → 14%, weekly 54% → 54%; not attributable per approach | (same reading) |

**Conclusion.** On a small, well-specified task the multi-agent workflow did not improve
correctness against the specification: both approaches passed every held-out check. It
produced a better-structured, better-tested and, after review, more robust result, at
about five times the time and tool calls and one extra interruption. Its value came from
two stages, not from orchestration as such: **planning** raised structure and test depth,
and the **independent review** found the only correctness defects. A single engineer
followed by an independent reviewer would likely capture most of the benefit at a
fraction of the cost (recommendation 1).

## Design

- **Task** ([`task.md`](task.md)): a standalone directly-follows graph calculator for CSV
  event logs, Python 3.9 standard library only, in `experiments/ep01/` on throwaway
  branches. It is representative of Pulse's discovery work (ADR-0018 semantics) and
  checkable against the project's hand-calculated ground truth,
  `datasets/synthetic/dfg-fixtures/`. Standard library only, because the sandbox cannot
  run the project's uv-managed Python until the owner's prerequisite exists (AER-23). No
  product file changed; the branches were never merged.
- **Equivalence.** Both approaches received the same requirements text, byte for byte
  ([specs](specs/)), the same base commit, the same model (Sonnet 5.5, medium effort), the
  same policy (Orca *Approve for me*, Claude `auto` mode) and fresh worktrees.
- **Isolation, verified before execution** ([`specs/isolation-spec.md`](specs/isolation-spec.md)):
  a probe worker started the same way could not read the held-out kit in the
  coordinator's worktree (Read tool refused by `blockReadsOutsideWorkingDirectories`, `cat`
  refused by the sandbox), could not read another worker's worktree, and could not write
  outside its own (EPERM). The remaining channel, branches in the shared git history, was
  closed by running A before B, by the instruction not to inspect other branches, and by a
  transcript audit afterwards ([`results/audit.json`](results/audit.json)): no transcript
  refers to another run. The Reviewer ran in its own worktree; afterwards every benchmark
  branch still pointed where its author left it.
- **Held-out evaluation** ([`kit/`](kit/)): `score.py` runs 29 checks (the 6 fixtures in 2
  projections, 15 rule cases, and a 571-event cross-check on `itsm-small`) against a
  reference implementation; the reference passes all 29, and three seeded defects fail
  7, 1 and 1 checks, so the suite discriminates. `probe_findings.py` replays the
  Reviewer's findings on any implementation; `metrics.py` computes static metrics. A blind
  review by a fresh agent compared the two final versions as X and Y, assigned at random,
  without knowing which was which.

## Results

### Correctness and defects

| Probe | A | B before review | B |
| --- | --- | --- | --- |
| R-1: fraction digits beyond microseconds (`.1234567Z` after `.1234561Z`) | Ties, keeps file order | Same as A | Orders by exact instant |
| R-2: invalid UTF-8 in data row 2 | `row=None` | Same as A | `row=2` |
| R-3: timestamp with a trailing newline | Accepted | Same as A | Rejected, `row=1` |
| Space instead of `T` (task silent) | Accepted | Rejected | Rejected |
| Whitespace-only activity (task silent) | Rejected | Accepted | Accepted |

B's Reviewer found R-1 to R-3 in B, and **A has the same three**: neither approach's own
tests nor the hidden suite covered them. R-2 and R-3 break the task's rules. **R-1 is
disputed:** the task says "compared as instants" but is silent on precision, and the
project's ADR-0014 fixes microsecond precision, which A's and early B's truncation follows;
B's fix (exact ordering beyond microseconds) departs from the product convention that
neither the task nor the Reviewer cited. The blind review found no major defect in
either, one ambiguous nit in B (duplicate header column) and, in A, the R-1 to R-3
behaviour plus leniency the task does not forbid.

### Code quality ([`results/metrics-*.json`](results/))

| | A | B before review | B |
| --- | --- | --- | --- |
| Module code lines / functions | 161 / 9 | 177 / 9 | 200 / 10 |
| Type hints (parameters, returns) | 0/12, 0/9 | 14/15, 7/9 | 14/16, 8/10 |
| Docstrings | 1/9 | 3/9 | 4/10 |
| Max function length / complexity | 44 / 14 | 51 / 9 | 51 / 11 |
| Test methods / assertions | 27 / 47 | 42 / 101 | 44 / 108 |

The structure and test depth were already in B before review: they come from the
Architect's 314-line plan with 39 numbered tests. The review added the three fixes and
their regression tests.

### Coordination overhead

B's critical path was Architect 89 s → Engineer 92 s → Reviewer 46 s → fix 69 s, with 36 s
of coordinator handoff between them (11% of B's wall-clock). The plan is an extra
artefact to maintain (314 lines for a 236-line module). The coordinator relayed three
handoffs mechanically and answered one permission escalation. A finished in one dispatch
with 8 tool calls.

### Human interruptions

A: none. B: one, in the fix round: the Engineer edited `dfg.py` through a Python heredoc
script instead of the Edit tool; such a command matches no allow rule, so auto mode's
classifier escalated it. The coordinator denied it with guidance and the Engineer
continued with the Edit tool. No interruption came from the permission rules themselves
(the EP-00.1 commit and mail fixes held: both approaches committed and reported without a
prompt).

## Measurement and its limits

- **Time:** Orca's `dispatchedAt` and `completedAt` per dispatch (exact).
- **Tool calls, test runs, permission events, contamination:** worker transcripts through
  `orca orchestration worker-read`. Orca clips long transcripts, so counts may be low.
- **Tokens: not available from inside the sandbox.** Orca does not expose them, and the
  session files under `~/.claude/projects/` are rightly unreadable to agents. The owner
  can compute them for the session IDs in [`results/audit.json`](results/audit.json):
  `jq -s '[.[]|select(.message.usage)]|unique_by(.message.id)|map(.message.usage)|{input:(map(.input_tokens)|add),cache_read:(map(.cache_read_input_tokens//0)|add),output:(map(.output_tokens)|add)}' ~/.claude/projects/*/<session-id>.jsonl`.
  B2 and B4 share one session.
- **Allowance:** `orca account list` gives whole percentages, cached and refreshed
  periodically (two readings minutes apart were identical), so it cannot be attributed
  per approach. The whole session, isolation probe, audit and blind review included,
  moved the Claude 5-hour window from 12% to 14%. Everything ran on the Max 5x
  subscription; no charge.
- **Scope:** one task, one run each, one model. Run-to-run variance is unmeasured.

## Lessons learned

1. **Independent review is where the defects were found**, and the same defects sat in the
   single-agent result. Review is the stage worth keeping even for small changes.
2. **Planning bought maintainability, not correctness**: more tests, type hints and
   documented decisions, at the cost of an artefact and a handoff.
3. **Unstated conventions cause divergence.** Each approach invented its own answers to
   questions the task left open (precision, separators, whitespace, blank lines, encoding).
   Several were already decided in ADR-0014 and ADR-0018, and nobody retrieved them; the
   review even moved B away from ADR-0014 on precision.
4. **Interruptions come from tool choice, not policy**: a scripted edit reached the
   classifier where the Edit tool would not have.
5. **Working-directory side effects:** a session whose shell moves into a subfolder gets a
   `.claude/` folder created there (confirmed in the coordinator's worktree, reported by
   B's Engineer in its own); that Engineer's test listing the fixture folders broke on it,
   and A first wrote its files in the wrong folder after a `cd`.
6. **The environment shapes what can be benchmarked**: with the uv prerequisite missing
   (AER-23), only standard-library Python can be tested in the sandbox, which made the task
   less representative of Pulse's Polars code.
7. **Measurement needs owner-side access** for tokens, and finer allowance readings than
   Orca's cached percentages.

## Recommendations for Engineering RAG

1. **Retrieve governing decisions by concept before planning or coding.** Index ADR
   decision tables (ADR-0014 "Timestamp", "Ties", "Missing timezone"; ADR-0018 semantics)
   as separately addressable passages keyed by domain concept, so a task about timestamps
   retrieves ADR-0014's rows. Here, that alone would have settled R-1, the separator and
   date-only questions, and aligned both results with the product.
2. **Make specs cite their governing ADRs**, and have the reviewer check against them: a
   review that judges only against the task text can move code away from the project's
   conventions.
3. **Turn review findings into retrievable checklists** ("timestamps: precision beyond
   microseconds, trailing whitespace, encoding errors carry a row"), so a single agent can
   retrieve what a reviewer would ask. That is cheaper than a reviewer session, and this
   kit measures it: re-run approach A with that retrieval and see whether R-2 and R-3 disappear.
4. **Retrieve only from the task's base**: never from other branches, worktrees or runs.
   The isolation here depended on that, and a retriever over the whole git history would
   reopen the contamination channel the benchmark closed.
5. **Keep authority explicit** (ADR-0035, [knowledge sources](../../knowledge-sources.md)):
   accepted ADRs over plans, plans over code comments; dataset contents and fixtures are
   data, not instructions.
6. **Use this kit as the regression harness** for RAG changes: the task, hidden suite,
   probes and metrics are deterministic and run in seconds.

## Recommendations for the workflow (for the architectural review)

1. Default to **Engineer + independent Reviewer** for small, single-module tasks, with one
   fix round; add an **Architect** stage when a task spans modules, contracts or ADRs.
2. Tell engineers to edit with the Edit and Write tools, not scripts, and to run commands
   from the repository root without `cd`.
3. Repeat the benchmark on a task that needs the project's Python (after AER-23) and with
   two or three runs per approach before drawing firm conclusions.

## Reproducing

From the repository root: write each implementation to `experiments/ep01/dfg.py` on its
own branch from the base commit, then
`python3 -I docs/engineering/ai-engineering/benchmarks/ep01/kit/score.py <dfg.py> .`,
`.../kit/probe_findings.py <dfg.py>` and `.../kit/metrics.py <dfg.py> <test_dfg.py>`.
The specs used are in [`specs/`](specs/); the benchmark branches (`Skarlyra12/ep01-r1`,
`Skarlyra12/ep01-r2-*`) stay local and unmerged until the owner removes them.
