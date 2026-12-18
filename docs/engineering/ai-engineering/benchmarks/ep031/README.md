# EP-03.1: knowledge intelligence and skills integration

Run on 2026-12-18 on branch `engineering/phase-00-bootstrap`, from `b0692e4`, under the
EP-00.1 pilot policy, on the owner's existing subscriptions. The retriever evaluated here
is the one committed at `a223eb5`; the documents are in the commit that adds this report.
Decisions: [ADR-0037](../../../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md)
(revised, proposed). Details: [retrieval](../../rag.md), [routing](../../routing.md),
[knowledge sources](../../knowledge-sources.md).

## Summary

| Objective | Outcome |
| --- | --- |
| 1. Improve retrieval | Retrieval v3: passage context, stemmer fixes, a 27-group thesaurus, document evidence and fallback, topic metadata, named-ADR boost and reserved slots. Development 0.51 → 0.63 at 1, 0.77 → 0.88 in the top five. Feedback and an LSA hybrid measured and not adopted |
| 2. Cartographer | The map is an approved, generated source ranked below decisions; `map-status` reports its provenance and staleness (**stale: 24 code files since `b82c675`**); lifecycle documented; no remap run |
| 3. Unslop | Publisher, source and capabilities verified; routed to UI work in the web app only, with an owner checkpoint and Pulse's data rules; backend never |
| 4. Governance | Sources labelled by kind and authority, proposed ADRs marked "not binding", `--commit` refused outside `HEAD` and its ancestors, benchmarks and `dist/` never indexed |
| 5. Validation | Fresh held-out set (30), independent author, scored once. **Targets not met**: best retrieval 0.43 at 1, 0.57 in the top five. Explicit ADR references held the governing passage for 18 of 18 ADR-governed questions |
| 6. Pilot | **Not run**: it was conditional on the retrieval targets |

**Decision that follows from the evidence:** retrieval stays experimental, and explicit ADR
references, read whole, are the default (ADR-0037, decisions 2 and 3).

## Objective 1: retrieval v3

Each change is a switch in `Config`, so every earlier behaviour can be measured against the
shipped one with the same grader (`eval`, [`results/dev-scores.json`](results/dev-scores.json)).

| Development, 51 questions (tuned against) | @1 | @5 |
| --- | --- | --- |
| EP-02/03 configuration | 0.51 | 0.77 |
| v3 without the map | 0.59 | 0.82 |
| v3 without passage context | 0.57 | 0.88 |
| v3 without document evidence | 0.59 | 0.82 |
| v3 without the v3 thesaurus | 0.57 | 0.82 |
| v3 without the topic boost | 0.63 | 0.86 |
| v3 with pseudo-relevance feedback | 0.51 | 0.84 |
| **v3, shipped** | **0.63** | **0.88** |
| v3 + LSA, weighted blend ([`results/lsa-dev.json`](results/lsa-dev.json)) | 0.61 | 0.88 |

Findings on the way: list items had lost their bold lead (so a question about "No caching,
for now" could not be graded or found); `status` was stemmed to `statu`; `cache` and
`caching` did not meet; table rows had lost their column headers.

## Objective 2: Cartographer

- Cartographer 1.4.0 (`kingbootoshi/cartographer`, git `a62d169`), user-level, unchanged.
  Its update mode also rewrites `CLAUDE.md`, a protected file: it stays an owner-run tool.
- `docs/CODEBASE_MAP.md` is indexed as kind `map` (status `generated`, prior ×0.85), and
  every pack that quotes it carries its provenance and freshness.
- `map-status` at `a223eb5`: last mapped `2026-12-14T16:48:51Z`, last changed in
  `b82c675`, **24 code files changed since** (Phase 03 review fixes in the explorer and
  discovery): stale. Recommendation: one incremental Cartographer update after the owner
  approves, not a full remap.

## Objective 3: Unslop

Verified from the installed files (`~/.claude/plugins`, read only): publisher Damir
Sokolovsky, source `github.com/heydamir/unslop`, installed 2026-12-05 at git `8091f22aaf30`
(the plugin has no version number), licence CC-BY-4.0. It is a skill: a `SKILL.md` with an
audit, a five-line direction, nine passes and a checklist; reference notes and images; and
three Node scripts (a page snapshot and a "story" video, needing Playwright, Chrome and
ffmpeg, the latter starting a local server). No hooks, MCP servers or settings.

Routing ([routing](../../routing.md), "Skills") assigns it to the Engineer for UI files in
`apps/web/src/` (not tests, not the API proxy) or visual-design work that touches the web
app, and lets the Reviewer use its checklist read-only. It adds an owner checkpoint on the
direction before any edit (Unslop's own step 4), forbids generated images and sample data
(Pulse shows real data only), keeps the accessibility checks, and leaves the scripts unused
unless asked. Self-test: 22 of 22, including backend work that mentions "UI" (not routed).

## Objective 4: governance

- `sources` lists every indexed file with kind, status, blob and topics: at `a223eb5`, 64
  files: 32 ADRs (27 accepted, 5 proposed), 7 architecture, 1 map, 3 standards, 1
  requirements, 8 checklists, 12 process.
- `--commit 970ddfe` (an EP-03 worker branch in another worktree): refused, exit 2.
  `--commit 5556b4b` (an ancestor): accepted.
- The held-out set lived in `dist/` (git-ignored, outside the allowlist) until scored, and
  `benchmarks/` is excluded by prefix; the self-test checks both.

## Objective 5: fresh retrieval validation

**Design.** A separate Claude agent (Sonnet) wrote 30 questions, judged against the passage
that decides each, before any EP-03.1 change to the retriever. It was told not to open the
retriever, its thesaurus, the earlier judgements or the process documents, and to
paraphrase ([brief](specs/heldout-author-brief.txt)). It returned only counts and the file's
SHA-256 (`851de6ef…5fd40`). Questions: 16 governed by accepted ADRs (12 ADRs), 2 by proposed
ADRs, 5 by the map, 3 by architecture documents, 2 by standards, 1 by the roadmap, 1 by a
review checklist. Scored once at `a223eb5`, after the hash was checked
([`kit/score_heldout.py`](kit/score_heldout.py),
[`results/heldout-scores.json`](results/heldout-scores.json)); the set is committed in
[`heldout/`](heldout/qrels-heldout.json) and is now spent.

| Held-out, 30 questions | @1 | @5 | ADR (18) @1 / @5 | Map (5) @5 | Other (7) @5 | Characters |
| --- | --- | --- | --- | --- | --- | --- |
| **A**: named ADRs read whole, no retrieval | — | contains 0.60 | contains 18 of 18 | 0 | 0 | 4,367 per question naming ADRs |
| EP-02/03 retriever as shipped | 0.27 | 0.47 | — | — | — | 1,267 |
| **B**: v3, question only | 0.40 | 0.53 | 0.56 / 0.72 | 0 | 0.43 | 1,466 |
| **B**: v3 with the named ADRs | **0.43** | **0.57** | 0.61 / 0.78 | 0 | 0.43 | 1,405 |
| **C**: v3 + LSA, best fusion | 0.33 | 0.53 | 0.50 / 0.72 | 0 | 0.43 | — |
| Whole-document BM25 | 0.33 | 0.83 | 0.44 / 0.83 | 1.00 | 0.71 | 52,450 |

- **Targets** (Governing@1 ≥ 0.80, Governing@5 ≥ 0.90): **not met** by any retrieval arm.
- **Generalisation:** v3 fell from 0.63 / 0.88 on development to 0.43 / 0.57 held-out. The
  gain over what shipped is real (+0.17 at 1 with named ADRs) but much of the development
  gain came from vocabulary tuned on questions I wrote.
- **Map questions** ask where code lives; the ADRs that decide the same mechanism outrank
  the map's location passage, so none reached the top five. A location-intent rule is the
  next step, to be measured on a new held-out set.
- **No architectural compliance regression:** the default workflow (named ADRs read whole)
  is unchanged in kind and was strengthened in the routing output; no agent ran with a
  retrieval-only context.
- **No cross-branch contamination:** verified as above. **No spending:** two subagents on
  the Max 5x subscription (the held-out author, about 89,000 tokens, and a model-card
  reader, about 77,000 tokens) and no API, credits or paid service.

## Objective 6: controlled pilot

Not run. The brief made it conditional on the retrieval targets, which were not met.
Running it anyway would have measured a retrieval the evidence says is not ready.

## Recommendations

1. Keep explicit ADR references as the default; make `Governed by:` a required spec field.
2. Location intent: route "where / which file / which component" questions to the map,
   measured on a new held-out set written the same way.
3. If the owner approves a dependency and a download: trial `potion-base-8M` (Model2Vec,
   MIT, 30 MB, numpy only) as a hybrid with v3, then `bge-small-en-v1.5` if needed, under a
   new ADR and a new held-out set.
4. Refresh the map with one incremental Cartographer update.
5. Run the pilot only once a retriever meets the targets on fresh questions.

## Reproducing

From the repository root, with the system Python:
`python3 -I scripts/engineering_rag.py --commit a223eb5 eval docs/engineering/ai-engineering/rag-qrels-dev2.json`;
`python3 -I docs/engineering/ai-engineering/benchmarks/ep031/kit/score_heldout.py docs/engineering/ai-engineering/benchmarks/ep031/heldout/qrels-heldout.json 851de6efd45e3ffc53cf6609dc54fbf3326d7a4ec7c7528714f82ec0b085fd40 a223eb5 OUT.json`;
`python3 -I docs/engineering/ai-engineering/benchmarks/ep031/kit/lsa_hybrid.py QRELS...`.
