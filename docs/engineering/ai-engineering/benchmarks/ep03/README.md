# EP-02/03: adaptive orchestration and retrieval benchmark

Does injecting retrieved project knowledge improve an agent workflow's architectural
compliance? One small, reproducible experiment, run on 2026-12-18 on branch
`engineering/phase-00-bootstrap` at `5556b4b` under the EP-00.1 pilot policy. It is
evidence from **one task, one run per arm and one model**: directional, not statistical.
The retriever and the routing policy it tests are described in [rag](../../rag.md) and
[routing](../../routing.md) ([ADR-0037](../../../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md)).

## Summary

| | R0: routed workflow, no retrieval | R1: same, with retrieval packs |
| --- | --- | --- |
| Roles (routing tier *medium*) | Engineer → Reviewer → one fix round | same |
| Held-out functional checks | **6/6** | **6/6** |
| Held-out ADR-0014 compliance checks | **12/12** (also before review) | **12/12** (also before review) |
| Own tests | 50 pass | 62 pass |
| Review findings | 1 major, 1 minor, 1 nit; 2 fixed, 1 rejected | 1 minor, 2 nits; 1 fixed, 2 rejected |
| Retrieval relevance (pack) | n/a | Implement pack: 5 of 8 governing ADR-0014 rows (+ ADR-0018 *Order*), 6/8 relevant; review pack: 3 of 8, half process text |
| Injected context | 0 | about 1,160 tokens (Engineer) + 1,320 (Reviewer) |
| ADR files read by the agents themselves | 2 | 4 |
| Product-code files read by the agents | 7 | 7 |
| Tool calls | 36 | 29 |
| Wall-clock time | 296 s | 279 s |
| Approval interruptions | **0** | **0** |
| Sandbox refusals (agents chaining commands) | 1 | 2 |

**Conclusion.** Retrieval made no measurable difference to correctness or compliance on
this task: both arms met every functional and every ADR-0014 check, before review. The
reason is the task's single pointer: *"follow Pulse's established event semantics, as
recorded in the project's architecture decisions"*. With it, the agent without retrieval
found ADR-0014 and the product's ingestion code on its own. In EP-01, where the task did
not say decisions existed, neither approach looked. The lever is **naming the governing
decisions in the spec**; the pack makes them visible without relying on the agent to
look, at a cost of about 2,500 tokens per task, but here it neither replaced the agents'
own reading (R1 read ADR files twice as often) nor changed the outcome. Time and tool
calls differ by less than this experiment can resolve.

## Design

- **Task** ([`task.md`](task.md)): an event-log quality report (rejections with reason
  codes, ambiguous orderings, duplicate candidates, canonical order) in
  `experiments/ep03/`, standard-library Python, on throwaway branches. Its correct
  behaviour is decided in ADR-0014, which the task cites only as "the project's
  architecture decisions". No product file changed.
- **Routing**: `agent_routing.py` routed the spec to *medium* (Engineer + independent
  Reviewer) because it says architecture decisions govern it; both arms ran exactly that,
  plus one fix round relaying the review verbatim.
- **The arms differ only by the packs**: R1's specs are R0's plus the pack, checked byte
  for byte ([`specs/`](specs/), kept as `.txt` exactly as sent: the packs quote ADR
  passages whose relative links resolve only from `docs/adr/`). Packs were generated from the same spec text at the base
  commit (`pack --stage implement` and `--stage review`, 8 passages, at most 8,000
  characters, parameters fixed before the run) and were not tuned after their relevance
  was measured.
- **Equivalence and isolation** as in EP-01: same base, model (Sonnet 5.5, medium
  effort), policy (Orca *Approve for me*) and fresh worktrees; R0 ran before R1; the
  transcript audit ([`results/audit.json`](results/audit.json)) found no reference to the
  other arm; every Reviewer left its worktree clean and its branch unchanged.
- **Held-out checks** ([`kit/score.py`](kit/score.py)): 6 functional checks from the task
  and 12 compliance checks from ADR-0014's rows (source provenance, timestamp,
  missing timezone with DST, unstorable text, ties, duplicates, repeated activities,
  canonical byte order). They were kept outside every worktree and outside the retrieval
  index. A reference implementation passes all 18; four seeded defects (a wrong reason
  code, locale-insensitive sorting, ties grouped by minute, deduplication) each fail
  their checks ([`results/mutants.txt`](results/mutants.txt)); the minute-ties mutant
  first passed, and A8 was strengthened before any arm ran.

## Retrieval evaluation (ADR-0014 and ADR-0018)

The retriever was evaluated before the benchmark on 20 development and 14 held-out
questions ([rag](../../rag.md), "How good it is"; raw results in
[`results/`](results/)). Held-out: Governing@1 0.43, Recall@5 0.79 with about 1,200
characters per query, against whole-document BM25 at 0.50 and 0.93 with 37,600
characters. It returns the governing decision rather than a document with similar words
more often than any baseline per unit of context, but it is below the bar set before
evaluation (0.8 and 0.9), so semantic embeddings are warranted; they need dependencies and
a model download that this phase may not add, and are left to the owner.

The benchmark packs confirm the held-out picture: the implement pack held 5 of the 8
ADR-0014 rows the task depends on, and missed *Missing timezone*, *Unstorable text* and
*Repeated activities*; the review pack, pulled by the reviewer role's wording, held 3,
with four process passages. R1 complied with all eight rules anyway, by reading the ADR.

## Lessons

1. **Point the spec at its governing decisions.** One sentence moved compliance from
   "not looked up" (EP-01) to 12/12 without retrieval.
2. **Retrieval packs are a safety net, not a substitute for reading.** They show the
   decisions a spec forgot to name; when the spec names them, agents read the source.
3. **Pack composition depends on spec wording.** Role boilerplate in the review spec drew
   process documents into the review pack. Build packs from the task's requirements, not
   the whole spec (recommendation 2).
4. **Routing removed overhead where it bought nothing.** The *medium* tier (no Architect)
   reached full compliance in under five minutes per arm, against EP-01's 5.5 minutes for
   the three-role workflow on a simpler task.
5. **Chained commands remain the main friction**: three of six dispatches lost a step to a
   compound command staying in the sandbox, one of them a report that only reached the
   coordinator after a resend. No prompt reached the owner.
6. **Workspace side effects**: stray `.claude/` folders, created when a session's shell
   moves into a subfolder, broke a product unit test's fixture listing in the
   coordinator's worktree (`test_dfg_engine.py`). Each held only an empty `.cc-writes`
   folder; at the owner's request they were removed with `rmdir` inside the sandbox
   (2026-12-18), after which every unit test passed. Agents should use absolute paths
   instead of changing directory into fixture or data folders.

## Recommendations

1. Make "Governed by: ADR-NNNN" a required spec field, filled by the coordinator from the
   plan-stage pack (routing step 2); keep routing on that field.
2. Build packs from the spec's requirements and semantics sections only, and give the
   review pack the same ADR passages as the implement pack plus the review checklist,
   instead of a fresh query over the reviewer's spec.
3. Before investing in embeddings, measure a cheaper step: packs keyed by the ADRs named in
   the spec (all decision passages of those ADRs), which would have held all eight rows
   here.
4. Keep the benchmark kits as regression harnesses: `kit/score.py` and the judgement sets
   run in seconds.
5. Repeat with two or three runs per arm, and with a spec that does **not** name the
   decisions, to measure what the pack adds when the pointer is missing.

## Measurement limits

- Tokens are not exposed by Orca; the session IDs in [`results/audit.json`](results/audit.json)
  allow the owner to extract them (command in the EP-01 report). Injected context is
  measured from the packs (characters / 4).
- Transcripts are clipped by Orca; counts may be low.
- One run per arm: a 6% time difference is not a result.
- Subscription allowance was not recorded per arm: Orca's readings are cached whole
  percentages (EP-01).

## Reproducing

From the repository root, for each arm's commit:
`git show <commit>:experiments/ep03/quality.py > /tmp/q.py`, then
`python3 -I docs/engineering/ai-engineering/benchmarks/ep03/kit/score.py /tmp/q.py`.
Arms' final commits: R0 `970ddfe` (before review `703b88b`), R1 `7714f54` (before review
`36ce3c8`), on local branches `Skarlyra12/ep03-r0-eng` and `Skarlyra12/ep03-r1-eng`.
Packs, from the repository root (both regenerate the stored packs byte for byte; the review
pack was built once from the reviewer template, before each arm's commit was filled in):

```sh
python3 -I scripts/engineering_rag.py --commit 5556b4b pack --stage implement --k 8 --max-chars 8000 \
  --spec docs/engineering/ai-engineering/benchmarks/ep03/specs/spec-eng-R0.txt
python3 -I scripts/engineering_rag.py --commit 5556b4b pack --stage review --k 8 --max-chars 8000 \
  --spec docs/engineering/ai-engineering/benchmarks/ep03/specs/spec-rev-template.txt
```
