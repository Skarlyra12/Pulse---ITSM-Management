# ADR-0037: Adaptive orchestration and engineering retrieval

- Status: Accepted (architectural review of EP-03.2, 2026-12-18), with these decisions:
  explicit authoritative references are the default; deterministic knowledge routing is
  adopted; Cartographer remains the codebase mapping tool; Unslop remains the UI/UX
  specialization tool; lexical retrieval remains experimental and optional; potion
  embeddings and LSA are not adopted; no further retrieval optimization cycle is
  authorized. Production readiness of retrieval is not approved.
- Date: 2026-12-18

## Context

The EP-01 benchmark ([report](../engineering/ai-engineering/benchmarks/ep01/README.md))
showed that a full Architect → Engineer → Reviewer workflow costs about five times the
time and tool calls of a single agent on a small task, and that neither approach consulted
the ADRs that already decided the task's open questions. The review asked for adaptive
routing and a retrieval prototype, lexical first, embeddings only if lexical retrieval
proved insufficient, with no paid API, no external vector service and no new permission
exception.

EP-03 found that retrieval packs made no measurable difference once the spec said decisions
governed the task. EP-03.1 improved the retriever and measured it on 30 fresh held-out
questions: below target. EP-03.2 ([report](../engineering/ai-engineering/benchmarks/ep032/README.md))
refreshed the Cartographer map, added routing by knowledge type, ran a local embedding
experiment, and compared explicit references, lexical routing and a hybrid on 36 new
held-out questions, by category.

## Decision

1. **Route each task by tier** with `scripts/agent_routing.py`, from its spec: *low*
   (Engineer); *medium* (+ independent Reviewer) for product code in one module or any task
   governed by architecture decisions; *high* (+ Architect) for several product areas, ADR
   or architecture changes, or a declared high complexity; *critical* (+ Security Auditor
   and/or QA Engineer) for security-sensitive paths, migrations, contracts, dependencies or
   a declared critical task. Rules are deterministic and give their reasons; retrieval
   scores are not a routing signal.
2. **Explicit references are the default, with knowledge routing for the rest.** A spec
   names its governing ADRs and the documents it relies on; every role reads them whole.
   For a kind of question the spec names nothing for, deterministic knowledge routing gives
   the documents: the map for code navigation, the roadmap and architecture for functional
   behaviour, the standards, the review checklists; decisions need a named ADR. On the
   EP-03.2 held-out set the named sources held the governing passage for all 32 ADR,
   navigation and functional questions; the rules alone missed the four standards and
   review questions.
3. **Retrieval is an experimental supplement** with `scripts/engineering_rag.py`: a pack
   may be appended to a spec, never in place of the named sources. Every passage carries
   its path, lines, blob and commit; proposed ADRs are labelled "not binding"; map passages
   carry the map's staleness; source files appear by path only.
4. **Index only approved documentation, read from git objects at `HEAD` or an ancestor of
   it**, plus the paths (never the contents) of tracked code files for navigation. A commit
   on another branch is refused. Never the working tree, other worktrees, datasets,
   benchmark kits and evaluation sets, `dist/`, session transcripts, or files whose names
   look like secrets.
5. **Authority follows the precedence of the knowledge sources**: accepted decisions
   first; proposed ADRs, the generated map and source paths ranked lower; the code and the
   accepted ADRs win over the map. Cartographer refreshes the map incrementally on the
   owner's approval, against the approved source commit (`mapped_commit`), without editing
   protected files; `map-status` reports its staleness.
6. **Lexical retrieval, v4**: BM25 over structure-aware passages with their lead or table
   header as context, the authority prior, document evidence, knowledge routing (×1.5 with a
   fallback slot elsewhere), ADRs named in the question resolved directly, reserved slots
   for named sources, topic metadata and a documented thesaurus. Standard library only;
   runs inside the sandbox. No further tuning cycle: the targets were missed twice on fresh
   questions.
7. **Skills by route**: the Unslop skill only for UI work in the web app, with an owner
   checkpoint on its design direction, no generated images or sample data, and the
   accessibility checks kept; never for backend work. No agent installs or updates a
   plugin.
8. **Semantic retrieval is not adopted.** The LSA hybrid did not help (EP-03.1). A local
   embedding model, `minishlab/potion-base-8M` through `model2vec` 0.7.0, pinned and
   verified and run offline in the sandbox, changed 6 of 36 held-out results, 3 for the
   better and 3 for the worse: no meaningful improvement for six new packages and a model.
   The experiment kit stays in its benchmark folder; nothing is added to the product or the
   project's dependencies.
9. **Retrieval quality is measured, not asserted**: development and held-out judgement
   sets, held-out sets written by an author who has not seen the retriever, frozen
   candidates, a single scoring run, results by question category, and acceptance targets
   of Governing@1 ≥ 0.80 and Governing@5 ≥ 0.90.

## Alternatives considered

- **Embeddings first, or a hosted embedding API or vector database.** Rejected by the
  review's order and by the constraints (paid services, data leaving the machine).
- **A semantic hybrid as the default.** Measured in EP-03.2: held-out 0.50 / 0.83 with
  references, against 0.53 / 0.81 lexical; no meaningful difference.
- **Whole-document retrieval.** Its top five held the governing document for 0.83 of the
  EP-03.2 questions, at about 50,000 characters, and it does not point at the rule.
- **Routing on retrieval scores.** Tried: an ungoverned task outscored a governed one.
- **Retrieval as the primary source of decisions.** Rejected: best held-out Governing@1
  0.53.
- **Pseudo-relevance feedback.** Lowered Governing@1 on development data.

## Consequences

- Small, governed tasks run as Engineer + Reviewer; the Architect stage is reserved for
  cross-cutting work.
- The quality of a task's architectural context depends on the coordinator naming the
  right sources; routing warns when a spec mentions decisions without naming them, and
  standards and review questions need a named source.
- Reading named sources whole costs context: about 1,100 tokens for an ADR, about 6,100 for
  the map.
- Every pack is reproducible from its commit; a passage can be traced to its source line.
- The map can drift from the code; `map-status` shows it, and a refresh needs the owner.
- The routing and retrieval scripts, the allowlist, the canonical documents and the
  judgement sets are reviewed like code.

## References

- [Retrieval](../engineering/ai-engineering/rag.md),
  [routing](../engineering/ai-engineering/routing.md),
  [knowledge sources](../engineering/ai-engineering/knowledge-sources.md).
- [EP-03 benchmark](../engineering/ai-engineering/benchmarks/ep03/README.md),
  [EP-03.1 report](../engineering/ai-engineering/benchmarks/ep031/README.md),
  [EP-03.2 report](../engineering/ai-engineering/benchmarks/ep032/README.md).
