# ADR-0035: The repository is the knowledge base; retrieval is prepared for, not built

- Status: Proposed
- Date: 2026-12-17

## Context

Agents need the same authoritative knowledge a human contributor uses: decisions,
architecture, scope, conventions, testing rules. That knowledge already lives in the
repository as Markdown under `docs/`, in `CLAUDE.md`, and in configuration files that encode
the standards (`pyproject.toml`, ESLint and TypeScript configuration). Some of it lags:
on `main`, the ADR index and the roadmap disagree with the records they summarise.

The EP-00 brief asks for authoritative knowledge sources and a foundation for later
retrieval-augmented generation, and rules out embeddings, vector databases and external
retrieval services for now. ADR-0012 already requires every number in the product to trace
to source events, and forbids generative models in the engine.

## Decision

1. **The repository is the single knowledge base.** Agents read sources directly. The
   registered sources, their owners and a precedence order for conflicts are listed in
   [knowledge-sources.md](../engineering/ai-engineering/knowledge-sources.md). A conflict
   between sources is reported, never silently resolved.
2. **No retrieval infrastructure in EP-00**: no embeddings, vector store, index or
   external service.
3. **Retrieval-ready conventions** apply from now on, so that an index can be built later
   without reorganising the documents: stable identifiers (ADR-NNNN, EX-n, RB-n, F-nn,
   AER-nn, B1 to B9), one decision per ADR with a parseable `- Status:` line, documents
   split by `##` headings, and a defined corpus with exclusions (data, generated files,
   binaries, secrets, everything outside the repository).
4. **A future retrieval layer** must cite path, heading and commit for every passage, index
   only committed content of `main`, serve engineering agents only, and never enter the
   product.

## Alternatives considered

- **Build a vector index now.** Premature: the corpus is about 300 files that agents read
  directly within their context, and the brief excludes it.
- **A separate knowledge wiki.** Splits the source of truth from the code it describes
  and from the review process that keeps it correct.
- **Rely on the generated codebase map alone.** It is navigation, generated and dated;
  it does not carry decisions or their status.

## Consequences

- Nothing new to run or secure; agents keep reading files.
- Writers of documents now have conventions to follow (identifiers, status lines,
  headings), checked in part by `make agents-check`.
- When the corpus outgrows direct reading, a retrieval layer can be added under a new ADR
  that inherits the citation and scope rules above.
