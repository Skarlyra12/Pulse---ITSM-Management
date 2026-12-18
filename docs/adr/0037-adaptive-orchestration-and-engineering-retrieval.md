# ADR-0037: Adaptive orchestration and engineering retrieval

- Status: Proposed (revised 2026-12-18 for EP-03.1; the EP-02/03 architectural review
  accepted the adaptive routing, gave the lexical retrieval experimental acceptance and did
  not approve production readiness)
- Date: 2026-12-18

## Context

The EP-01 benchmark ([report](../engineering/ai-engineering/benchmarks/ep01/README.md))
showed that a full Architect → Engineer → Reviewer workflow costs about five times the
time and tool calls of a single agent on a small task. Its benefit came from the
independent review (every defect) and planning (structure and tests). Neither approach
consulted the ADRs that already decided the task's open questions (ADR-0014, ADR-0018).
The architectural review asked for adaptive routing and a retrieval prototype, lexical
first, embeddings only if lexical retrieval proves insufficient, with no paid API, no
external vector service, and no new permission exception.

EP-03 ([report](../engineering/ai-engineering/benchmarks/ep03/README.md)) found that
retrieval packs made no measurable difference once the spec said decisions governed the
task. EP-03.1 ([report](../engineering/ai-engineering/benchmarks/ep031/README.md)) improved
the retriever, added the Cartographer map as a source and the Unslop skill to routing, and
measured retrieval on 30 fresh held-out questions written by an independent author.

## Decision

1. **Route each task by tier** with `scripts/agent_routing.py`, from its spec: *low*
   (Engineer) for documentation, tests or experiments that no decision governs; *medium*
   (+ independent Reviewer) for product code in one module or any task governed by
   architecture decisions; *high* (+ Architect) for several product areas, ADR or
   architecture changes, or a declared high complexity; *critical* (+ Security Auditor
   and/or QA Engineer) for security-sensitive paths, migrations, contracts, dependencies
   or a declared critical task. Rules are deterministic and give their reasons. Retrieval
   scores are **not** a routing signal: they are uncalibrated and did not separate
   governed from ungoverned tasks (measured).
2. **Explicit ADR references are the default.** The coordinator names a task's governing
   ADRs in its spec (`Governed by: ADR-NNNN`), and every role reads them whole. On the
   EP-03.1 held-out set this held the governing passage for every ADR-governed question,
   at about 1,100 tokens per ADR.
3. **Retrieval is an experimental supplement** with `scripts/engineering_rag.py`: a pack
   for the role's stage may be appended to a spec, never in place of the named ADRs. Every
   passage carries its path, lines, blob and commit, proposed ADRs are labelled "not
   binding", and map passages carry the map's staleness.
4. **Index only approved documentation, read from git objects at `HEAD` or an ancestor of
   it**: ADRs, architecture, the Cartographer map (as a generated source), security and
   engineering standards, the roadmap, review checklists and role files, the
   AI-engineering process and `CLAUDE.md`. A commit on another branch is refused. Never
   the working tree, other worktrees, datasets, benchmark kits and evaluation sets,
   `dist/`, session transcripts, or files whose names look like secrets.
5. **Authority follows the precedence of the knowledge sources**: accepted decisions
   first; proposed ADRs and the generated map ranked lower (×0.9 and ×0.85); the code and
   the accepted ADRs win over the map. Cartographer generates the map on the owner's
   request, the retriever indexes it once committed, and `map-status` reports its
   provenance and the code changed since.
6. **Lexical retrieval, v3**: BM25 over structure-aware passages that keep their lead or
   table header as context, the authority prior, whole-document evidence with a slot for
   the best document, a boost and two reserved slots for named ADRs, topic metadata, and a
   documented domain thesaurus. Standard library only; it runs inside the sandbox.
7. **Skills by route**: the Unslop skill is assigned to the Engineer only for UI work in
   the web app, with an owner checkpoint on its design direction, no generated images or
   sample data, and the accessibility checks kept; never for backend work. No agent
   installs or updates a plugin.
8. **Embeddings are not adopted without the owner.** A standard-library latent semantic
   hybrid was measured and did not help. Pretrained local models need a dependency, a
   download from `huggingface.co` (outside the sandbox allowlist) and a Python environment
   the sandbox can run (AER-23): an owner decision and a further ADR. The candidates and a
   recommended first trial are in [retrieval](../engineering/ai-engineering/rag.md).
9. **Retrieval quality is measured, not asserted**: development and held-out judgement
   sets, a held-out set written by an author who has not seen the retriever and scored
   once, and acceptance targets of Governing@1 ≥ 0.80 and Governing@5 ≥ 0.90.

## Alternatives considered

- **Embeddings first.** Rejected by the review's order, and blocked by the constraints
  (dependencies, model download, new network domain).
- **An external vector database or hosted embedding API.** Excluded: paid services and
  data leaving the machine.
- **Whole-document retrieval.** Its top five held the governing document for 0.83 of the
  held-out questions, but at about 52,000 characters, and it does not point at the rule.
- **Routing on retrieval scores.** Tried: an ungoverned task outscored a governed one.
- **Retrieval as the primary source of decisions.** Rejected on the EP-03.1 held-out
  result (Governing@1 0.43, Governing@5 0.57 with the named ADRs).
- **Pseudo-relevance feedback.** Measured on development data; it lowered Governing@1.
- **Agents search on demand only.** Kept as an option (the CLI is available in every
  worktree), but EP-01 showed agents did not look unless told the decisions exist.

## Consequences

- Small, governed tasks run as Engineer + Reviewer; the Architect stage is reserved for
  cross-cutting work, which removes most of EP-01's overhead where it bought nothing.
- The quality of a task's architectural context depends on the coordinator naming the
  right ADRs; routing warns when a spec mentions decisions without naming them.
- Every pack is reproducible from its commit; a passage can be traced to its source line.
- A pack can miss the governing passage (held-out Governing@5 0.57), and location
  questions do not reach the map. Reviewers check against the ADRs and the code.
- The map can be stale (24 code files changed since its last commit at the time of
  writing); packs say so, and a refresh is the owner's Cartographer run.
- The routing and retrieval scripts, the allowlist and the judgement sets are reviewed
  like code; changing the allowlist changes what agents see.

## References

- [Retrieval](../engineering/ai-engineering/rag.md): sources, exclusions, ranking, CLI,
  evaluation results, embedding candidates and limits.
- [Routing](../engineering/ai-engineering/routing.md): tiers, skills and the coordinator's
  steps.
- [Knowledge sources](../engineering/ai-engineering/knowledge-sources.md): precedence and
  the knowledge lifecycle.
- [EP-03 benchmark](../engineering/ai-engineering/benchmarks/ep03/README.md) and
  [EP-03.1 report](../engineering/ai-engineering/benchmarks/ep031/README.md).
