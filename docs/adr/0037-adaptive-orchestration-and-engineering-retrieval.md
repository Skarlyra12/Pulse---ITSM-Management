# ADR-0037: Adaptive orchestration and engineering retrieval

- Status: Proposed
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

## Decision

1. **Route each task by tier** with `scripts/agent_routing.py`, from its spec: *low*
   (Engineer) for documentation, tests or experiments that no decision governs; *medium*
   (+ independent Reviewer) for product code in one module or any task governed by
   architecture decisions; *high* (+ Architect) for several product areas, ADR or
   architecture changes, or a declared high complexity; *critical* (+ Security Auditor
   and/or QA Engineer) for security-sensitive paths, migrations, contracts, dependencies
   or a declared critical task. Rules are deterministic and give their reasons. Retrieval
   scores are **not** a routing signal: they are uncalibrated and did not separate
   governed from ungoverned tasks (measured). The coordinator names a task's governing
   ADRs in its spec after reading the plan-stage retrieval; routing reads that.
2. **Retrieve approved project knowledge before each stage** with
   `scripts/engineering_rag.py`, and inject it into the role's spec as a pack whose every
   passage carries its path, lines, blob and commit. Stages: plan (ADRs, architecture,
   standards, requirements), implement (ADRs, architecture, standards), review (plus review
   checklists and process).
3. **Index only approved documentation, read from git objects at one commit**: ADRs,
   architecture, security and engineering standards, the AI-engineering process and
   templates, role and rule files, the roadmap and `CLAUDE.md`. Never the working tree,
   other worktrees, datasets, benchmark kits, `dist/`, session transcripts, or files whose
   names look like secrets.
4. **Lexical retrieval** (BM25) over **structure-aware passages** (a decision table's
   rows, bold-led paragraphs, list items under their introduction), with an **authority
   prior** fixed before evaluation (decision sections up, context down, rejected
   alternatives and non-accepted records down) and a small documented **domain
   thesaurus**. Standard library only; it runs inside the sandbox.
5. **Embeddings are not adopted now.** The lexical prototype is below the bar set before
   evaluation (Governing@1 ≥ 0.8, Recall@5 ≥ 0.9 on held-out questions), so the review's
   condition for evaluating embeddings is met; a local model needs new dependencies and
   model weights from a domain outside the sandbox allowlist, which this phase may not add.
   The owner decides; the evaluation harness scores any retriever on the same judgements.
6. **Retrieval quality is measured, not asserted**: development and held-out judgement
   sets on ADR-0014, ADR-0018 and process documents (`docs/engineering/ai-engineering/rag-qrels*.json`),
   scored by `engineering_rag.py eval` against document-level and fixed-window baselines.

## Alternatives considered

- **Embeddings first.** Rejected by the review's order, and blocked by the constraints
  (dependencies, model download, new network domain).
- **An external vector database or hosted embedding API.** Excluded: paid services and
  data leaving the machine.
- **Whole-document retrieval.** Simple, and its recall looks good, but it injects about
  30 times more text per question and buries the deciding rule.
- **Routing on retrieval scores.** Tried: an ungoverned task outscored a governed one.
- **Agents search on demand only.** Kept as an option (the CLI is available in every
  worktree), but a pack makes the relevant decisions visible without relying on the agent
  to look; EP-01 showed agents did not look unless told the decisions exist.

## Consequences

- Small, governed tasks run as Engineer + Reviewer; the Architect stage is reserved for
  cross-cutting work, which removes most of EP-01's overhead where it bought nothing.
- Every pack is reproducible from its commit; a passage can be traced to its source line.
- The prototype misses some vocabulary (held-out Recall@5 0.79): a pack can lack a
  governing passage, so specs must still name the governing ADRs, and reviewers check
  against the ADR itself.
- The routing and retrieval scripts, the allowlist and the judgement sets are reviewed
  like code; changing the allowlist changes what agents see.
- Measured benefit so far is small: in the EP-03 benchmark the routed workflow met every
  held-out ADR-0014 check with and without packs, because the spec said decisions govern
  the task. Packs are a safety net for specs that forget to say so; the primary control is
  naming the governing ADRs in the spec (decision 1). One task and one run per arm, so
  this is directional.

## References

- [Retrieval](../engineering/ai-engineering/rag.md): sources, exclusions, ranking, CLI,
  evaluation results and limits.
- [Routing](../engineering/ai-engineering/routing.md): tiers and the coordinator's steps.
- [EP-03 benchmark](../engineering/ai-engineering/benchmarks/ep03/README.md): routed
  workflow with and without retrieval packs.
