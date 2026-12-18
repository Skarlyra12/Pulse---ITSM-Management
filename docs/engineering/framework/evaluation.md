# Evaluation and benchmarking (template)

How to measure a framework change, a workflow or a retriever honestly, at small scale.

## Benchmarks of a workflow

- **One small, genuine task** with a known correct behaviour, run by each arm (for example
  a single agent against a routed team) from the same base, model and policy, in fresh
  worktrees, with no access to each other or to the grader.
- **Held-out checks** written before the run and kept outside every worktree; a reference
  implementation passes them all, and seeded defects each fail at least one.
- **Measure**: correctness, compliance with the named decisions, review findings, agent
  time (message timestamps), tool calls, approval interruptions, sandbox refusals, context
  given, subscription readings (coarse), and what could not be measured.
- **Audit** the transcripts for contamination and for the reads the spec required.

## Proving compliance: mutation checks

For each obligation a change claims to prove, inject one defect into the code under test,
run the tests, and restore the file. Every mutant must be caught. Ask the reviewer for a
test-to-mutation map, then check it: in the Pulse pilot the reviewer predicted exactly the
two mutants that survived before the fix.

## Evaluating retrieval (only if retrieval is used)

1. **Development sets** may be tuned against; say so.
2. **A held-out set** is written by an independent author (a separate agent) that never sees
   the retriever, its vocabulary or earlier judgements, from a brief committed afterwards.
   It returns only counts and a hash. The set stays outside the repository and the index.
3. **Freeze** every candidate in a commit before scoring.
4. **Score once**, after checking the hash; report overall and by kind of question. The set
   is then spent and becomes development data.
5. Judgements name a file and an exact marker string from the deciding passage (grade 2)
   or related text (grade 1); Governing@1 and Governing@5 are the headline metrics; report
   characters read alongside.
6. Fix targets before evaluating, and keep the result whatever it is: Pulse missed its
   targets twice and kept retrieval experimental.

## Reporting limits

Single runs are directional. Subscription readings are cached whole percentages that
include the coordinator. State every check that did not run, and why.
