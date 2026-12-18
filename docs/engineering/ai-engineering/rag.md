# Engineering retrieval (RAG prototype)

A local, repository-scoped retriever that gives agents the project's governing decisions
before they plan, implement or review ([ADR-0037](../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md)).
It builds on the knowledge-source rules of
[ADR-0035](../../adr/0035-repository-knowledge-sources-and-rag-readiness.md) and
[knowledge sources](knowledge-sources.md). Code: `scripts/engineering_rag.py`
(standard library, Python 3.9, runs inside the sandbox).

## What it indexes

Only **approved documentation, read from the git objects of one commit** (default `HEAD`),
so uncommitted files, other worktrees and anything outside the repository cannot enter.

| Kind | Sources |
| --- | --- |
| `adr` | `docs/adr/NNNN-*.md` |
| `architecture` | `docs/architecture/*.md` |
| `standard` | `docs/engineering/*.md`, `docs/security/*.md` |
| `process` | `docs/engineering/ai-engineering/*.md`, `.claude/rules/*.md`, `CLAUDE.md` |
| `checklist` | `docs/engineering/ai-engineering/templates/*.md`, `.claude/agents/*.md` |
| `requirements` | `docs/roadmap.md` |

**Never indexed**, whatever the allowlist says: `docs/engineering/ai-engineering/benchmarks/`
(held-out kits), `datasets/`, `dist/`, and any file whose name looks like a secret
(`.env*`, `*.pem`, `*.key`, `*secret*`, `*credential*`, `*token*`). Product code, session
transcripts and the codebase map are not in the allowlist. At `5556b4b`: 60 files, 1,831
passages.

## How it retrieves

- **Passages follow the document's structure**: each row of a decision table (ADR-0014's
  *Ties* row is one passage), each paragraph that opens with a bold lead (ADR-0018's
  **Order.**), each item of a list of three or more under its introduction, and other
  blocks under their heading path. Every passage records its path, first and last line,
  blob, section (decision, context, consequences, alternatives) and the ADR's status.
- **Ranking**: BM25 (k1 1.2, b 0.75) with titles counted twice, times an **authority
  prior fixed before evaluation**: decision ×1.3, consequences and other ×1.0, context
  ×0.8, rejected alternatives ×0.5; accepted ADRs ×1.15, proposed ×0.9, superseded or
  deprecated ×0.3.
- **Domain thesaurus**: ten groups of equivalent project vocabulary (offset/timezone,
  DST/daylight saving, duplicate/identical/copy, delete/remove/drop, order/sort,
  duration/how long, invariant/consistency, cause/causality, review/reviewer,
  instant/timestamp) expand a query at half weight.
- **Packs** for a role: `pack --spec TASK.md --stage plan|implement|review` searches the
  spec's text in the stage's kinds and renders the top passages as Markdown, each with
  `path`, lines, blob, kind, status and score, under the commit they came from.

```sh
python3 -I scripts/engineering_rag.py stats
python3 -I scripts/engineering_rag.py query "what happens to a timestamp without an offset"
python3 -I scripts/engineering_rag.py pack --spec TASK.md --stage implement --k 8 --max-chars 8000
python3 -I scripts/engineering_rag.py eval docs/engineering/ai-engineering/rag-qrels-test.json
python3 -I scripts/engineering_rag.py --self-test
```

## How good it is

Judgements: 20 development questions (`rag-qrels.json`) and 14 held-out questions
(`rag-qrels-test.json`, written after the first run and before any ranker change, scored
once per version), on ADR-0014, ADR-0018 and process documents. Grade 2 marks the passage
that decides a question; grade 1, related text such as a rejected alternative.

| Held-out (14 questions) | Governing@1 | Recall@5 | MRR | Characters (top 5) |
| --- | --- | --- | --- | --- |
| Whole-document BM25 | 0.50 | 0.93 | 0.64 | 37,579 |
| Fixed 12-line windows | 0.21 | 0.64 | 0.37 | 4,211 |
| Prototype v1 (passages + prior) | **0.64** | 0.71 | **0.68** | 1,711 |
| Prototype v2 (+ list items, thesaurus): shipped | 0.43 | **0.79** | 0.57 | 1,215 |

- The prototype retrieves the deciding passage rather than a document that mentions the
  words: with under a third of the windows' text and about a thirtieth of whole
  documents', it puts the governing rule in the top five for 11 of 14 held-out questions.
- **It does not meet the bar set before evaluation** (Governing@1 ≥ 0.8, Recall@5 ≥ 0.9
  held-out). Misses are vocabulary (a question about "rows deleted when a log is loaded"
  against ADR-0014's *Duplicates*) and fragmentation (short list items winning on generic
  words). v2 was chosen on the development set; its held-out top-1 fell while recall rose,
  and recall is what a pack of eight needs.
- Two development judgements were added after the first run, because the top result was
  found to govern its question; both are marked in the file.
- **The held-out set is spent.** It is committed with this prototype, and its results
  shaped the embeddings decision, so it is development data from now on. Comparing a
  future retriever (embeddings, ADR-keyed packs) needs a new held-out set, written before
  that retriever is tuned and kept outside the repository until it is scored.

## Embeddings

Warranted by the numbers, not adopted: a local embedding model needs new dependencies
(licence review, an ADR, and a Python environment the sandbox can run, AER-23) and model
weights from a domain outside the sandbox allowlist, which would be a new permission
exception. The owner decides. Any retriever can be scored on the same judgements with
the `eval` harness.

## Limits

- Lexical: synonyms outside the thesaurus are missed; the thesaurus is small on purpose.
- Scores are not calibrated: do not threshold them (routing does not).
- The allowlist decides what agents see: treat changes to it as reviewed changes.
- A pack can omit a governing passage; the spec names the governing ADRs, and reviewers
  check against the ADR itself, not only the pack.
