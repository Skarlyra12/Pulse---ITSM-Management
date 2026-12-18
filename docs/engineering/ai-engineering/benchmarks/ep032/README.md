# EP-03.2: semantic retrieval and knowledge routing

Run on 2026-12-18 on branch `engineering/phase-00-bootstrap`, from `b6aa570`, on the owner's
existing subscriptions. The candidates evaluated here are frozen at `1d14187`.
Decisions: [ADR-0037](../../../../adr/0037-adaptive-orchestration-and-engineering-retrieval.md)
(revised). Details: [retrieval](../../rag.md), [routing](../../routing.md),
[knowledge sources](../../knowledge-sources.md).

## Summary

| Objective | Outcome |
| --- | --- |
| 1. Cartographer refresh | One incremental update against the approved source `8709b0d` (`main`), commit `a7fe04c`: 16 corrections for the 23 code files changed since `b82c675`; 62 of 63 path references and all 26 new code identifiers verified; new `mapped_commit` provenance; `CLAUDE.md` and `AGENTS.md` untouched |
| 2. Knowledge routing | Deterministic routing by knowledge type, explicit ADR references resolved directly, a source fallback slot, and the source structure as a navigation source. **No measurable gain on its own**; with the spec's references it is the best retrieval arm |
| 3. Local embeddings | `minishlab/potion-base-8M` at a pinned revision through `model2vec` 0.7.0, every artifact pinned and verified, run offline inside the sandbox. No owner action was needed. **No meaningful improvement** |
| 4. Evaluation | Fresh, independent held-out set (36). **Targets not met** by any retrieval arm (best: Governing@1 0.53, Governing@5 0.83). Explicit references held the governing passage for 32 of 36 questions |
| 5. Recommendation | Explicit references, with deterministic knowledge routing for what a spec does not name, as the default; retrieval stays experimental; semantic embeddings not adopted |

## Objective 1: Cartographer refresh

- Cartographer 1.4.0's update mode, one run. The scanner needs `tiktoken`, which is not
  installed (installing it was outside the approval, and `uv run` cannot run in the sandbox,
  AER-23): the change set came from git instead, `git diff b82c675 8709b0d` over the code
  paths, 23 files.
- Two Sonnet readers (API and contracts; web explorer) compared each change with the map
  and reported corrections with file and line evidence; no existing statement was wrong,
  sixteen were incomplete or missing. Merged into `docs/CODEBASE_MAP.md`: the main-thread
  layout budget (F-13), unreadable link parameters (F-14), shared-link centring, strict
  threshold validation in the API, problem+json documented only for problem bodies, and the
  new `lib/layout-budget.ts`.
- Provenance: `last_mapped: 2026-12-18T04:12:04Z` (from `date -u`, as Cartographer
  requires) and a new `mapped_commit: 8709b0d…`; `map-status` measures staleness from it.
  Against this branch it reports one file, the `Makefile` (the EP-00 `agents-check` target,
  not in the approved source).
- Validation ([`kit/validate_map.py`](kit/validate_map.py)): 62 of 63 path references
  resolve at `8709b0d` (the exception, `explorer.test.tsx`, is the deliberate example of a
  case collision); all 26 code identifiers the refresh introduced exist in the source; the
  one commit id named exists.
- Governance: the run did not edit `CLAUDE.md`, `AGENTS.md` or any protected file
  (`make agents-check`: consistent). Integration note: Phase 04's branch also rewrote the
  map (mapped 2026-12-15, against a superset of this code), so the two maps will conflict
  when the branches meet; Phase 04's should win, followed by `map-status`.

## Objective 2: knowledge routing (arm B)

A deterministic classifier, written before evaluation, routes a question to the sources for
its kind; it may match several kinds or none:

| Kind | Sources boosted | Cue examples |
| --- | --- | --- |
| navigation | the map, the source structure | "which file", "where is", "located", "implemented" |
| decision | ADRs | "why", "should", "must", "allowed", "what happens" |
| functional | requirements, architecture | "mean", "defined", "metric", "phase", "feature" |
| standard | standards, process | "licence", "dependency", "security", "release blocker" |
| review | checklists, process | "review", "checklist", "finding", "severity" |

A strong location cue makes a question navigation only. Routed sources get ×1.5, and one
slot is kept for the best passage outside them (source fallback), so a wrong or partial
route never hides every other source. An ADR named in the question is boosted ×4 (resolved
directly); ADRs and documents named by the spec keep two reserved slots. The source
structure lists the paths of tracked code files (187 at `1d14187`), never their contents,
and competes only for navigation questions, with documentation statistics kept separate.

Development data (81 questions, [`results/dev-routing-grid.txt`](results/dev-routing-grid.txt)):
with routing off, v4 reproduces EP-03.1's v3 exactly (0.531 at 1, 0.753 in the top five);
every routing weight and fallback setting stayed within one question of it. The shipped
setting (×1.5, one fallback slot) was chosen as neutral overall and +1 on navigation.

## Objective 3: local semantic embeddings (arm C)

- **Sources and pins** ([`kit/embeddings-lock.json`](kit/embeddings-lock.json),
  [`kit/fetch_artifacts.sh`](kit/fetch_artifacts.sh)): PyPI wheels `model2vec` 0.7.0
  (MIT), `numpy` 2.0.2 (BSD-3-Clause), `safetensors` 0.7.0 (Apache-2.0), `tokenizers`
  0.22.2 (Apache-2.0), `joblib` 1.5.3 (BSD-3-Clause), `tqdm` 4.70.1 (MPL-2.0 and MIT): the
  newest releases that support the sandbox's Python 3.9, each verified against PyPI's
  SHA-256. Model `minishlab/potion-base-8M` (MIT, public, not gated) at revision
  `bf8b056651a2c21b8d2565580b8569da283cab23`: `model.safetensors` (30.2 MB) verified by its
  recorded SHA-256, `config.json` and `tokenizer.json` by their git object hashes.
- **Downloads only**: `pypi.org`, `files.pythonhosted.org` (already allowed), and
  `huggingface.co` with its CDN `us.aws.cdn.hf.co`, granted per command, not added to any
  configuration. Nothing from the repository was sent.
- **No global change**: the wheels are unpacked under `dist/ep032/` (git-ignored); no
  Python, pip, Claude or network setting changed.
- **The blocker, and why no owner action was needed**: pip cannot start in the sandbox,
  because it opens its CA bundle `cacert.pem` and the policy denies reading `*.pem` files
  (the secret-protection rule). That rule was left as it is: the wheels were fetched with
  `curl` (system TLS) and unpacked with Python's `zipfile`. `model2vec`'s hub loader would
  import `requests`, which reads the same file, so the experiment loads the model with
  `model2vec`'s own `StaticModel` from local files, exactly as its local loader does, and
  never imports the hub module. AER-23 did not apply: the system Python runs in the sandbox.
- **Local only, offline**: encoding ran in the sandbox with no network allowed; no
  `requests`, `huggingface_hub`, `urllib3` or `certifi` module was loaded (checked in every
  run). Loading the model takes about 1 second; the vectors have 256 dimensions.
- **The hybrid** ([`kit/semantic_hybrid.py`](kit/semantic_hybrid.py)) keeps B's routing,
  authority, references and slots, and replaces only the word-match score with
  `(1 − w) · BM25 / max + w · cosine / max`. Development data
  ([`results/dev-semantic-grid.txt`](results/dev-semantic-grid.txt)): w = 0.2 tied B (0.531
  / 0.753), every larger weight lowered Governing@1, and the embeddings alone reached 0.346
  / 0.704. Pre-registered for the held-out run: w = 0.2 primary, 0.5 and 1.0 as references.

## Objective 4: retrieval evaluation

**Design.** A separate Claude agent (Sonnet) wrote 36 questions at `a7fe04c`, after the map
refresh and before any retrieval change, without access to the retriever, its rules or any
earlier judgements ([brief](specs/heldout-author-brief.txt)). It returned only counts and the
SHA-256 (`827254be…9791`). Categories: 12 ADR (two naming the ADR in the question), 12
navigation, 8 functional, 2 standards, 2 review; each question carries the references a
spec author would cite. All candidates were frozen and committed at `1d14187`; the set was
scored once, after its hash was checked ([`kit/score_heldout.py`](kit/score_heldout.py),
[`results/heldout-scores.json`](results/heldout-scores.json)); it is committed in
[`heldout/`](heldout/qrels-heldout.json) and is now spent.

| Held-out, 36 questions | @1 | @5 | ADR (12) | Navigation (12) | Functional (8) | Standard + review (4) | Characters |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **A**: named sources read whole, else the routed kind's documents | — | contains 0.89 | contains 1.00 | contains 1.00 | contains 1.00 | contains 0 | 13,037 (ADR 4,315; navigation 24,319) |
| **B**: knowledge routing, question only | 0.39 | 0.69 | 0.50 / 1.00 | 0.25 / 0.42 | 0.50 / 0.75 | 0.25 / 0.50 | 1,444 |
| **B**: knowledge routing + references | **0.53** | 0.81 | 0.67 / 1.00 | 0.42 / 0.58 | 0.63 / 1.00 | 0.25 / 0.50 | 1,509 |
| **C**: hybrid w = 0.2, question only | 0.36 | 0.67 | 0.42 / 1.00 | 0.25 / 0.33 | 0.50 / 0.75 | 0.25 / 0.50 | — |
| **C**: hybrid w = 0.2 + references | 0.50 | **0.83** | 0.58 / 1.00 | 0.42 / 0.67 | 0.63 / 1.00 | 0.25 / 0.50 | — |
| C: w = 0.5 / 1.0 (references for comparison) | 0.31 / 0.19 | 0.61 / 0.50 | | | | | — |
| EP-03.1 retrieval v3, question only / + references | 0.33 / 0.44 | 0.67 / 0.83 | | | | | about 1,480 |
| Whole-document BM25 | 0.39 | 0.83 | 0.67 / 0.92 | 0.17 / 0.67 | 0.38 / 0.88 | 0.25 / 1.00 | 50,014 |

- **Targets** (Governing@1 ≥ 0.80 and @5 ≥ 0.90): **not met** by any retrieval arm.
- **Hybrid against lexical:** C differs from B on 6 of 36 questions with references, 3
  better and 3 worse (one more in the top five, one fewer first). Not a meaningful
  improvement, and without references it is slightly worse.
- **Routing:** with references, routing raised navigation at 1 from 0.17 (v3) to 0.42,
  while its top five fell from 0.67 to 0.58; without references it moved the overall
  figures from 0.33 / 0.67 to 0.39 / 0.69. The ablations show the source structure and the
  fallback slot made no difference on this set.
- **Explicit references:** reading the named sources whole held the governing passage for
  every ADR, navigation and functional question (32 of 36). Its four misses are the
  standards and review questions, which named no source and which the rules did not route
  to the right documents. Its cost is the whole document: about 1,100 tokens for an ADR,
  6,100 for the map.
- **No architectural compliance regression**: the default workflow (named ADRs read
  whole) is unchanged and extended to other sources; no agent ran on retrieval alone.
  **No cross-worktree contamination**: one commit of the active branch; the held-out set
  lived in `dist/` until scored. **No spending**: subscription only (two Sonnet map readers,
  about 111,000 tokens; the held-out author, about 120,000 tokens); downloads were free and
  public.

## Objective 5: recommendation

The simplest approach the evidence supports:

1. **Explicit references are the default.** A spec names its governing ADRs and the
   documents it relies on (the map for navigation, the roadmap or the glossary for
   functional questions); every role reads them whole.
2. **Deterministic knowledge routing fills the gaps**: when a spec names nothing for a kind
   of question, the routed kind's canonical documents are read, and the review stage always
   includes the review template and the reviewer's role. The four held-out misses show the
   rules must not be trusted for standards and review questions without a named source.
3. **Retrieval stays experimental**: packs (B, lexical) may supplement, never replace,
   the named sources. Targets unmet twice on fresh questions: no further tuning cycle.
4. **Semantic embeddings are not adopted**: no meaningful improvement, at the cost of six
   new packages and a model. The experiment kit stays in this folder, reproducible, and
   nothing is added to the product or the project's dependencies.
5. LSA stays rejected (EP-03.1).

## Reproducing

From the repository root, with the system Python: `sh docs/engineering/ai-engineering/benchmarks/ep032/kit/fetch_artifacts.sh`
(needs `huggingface.co` and `us.aws.cdn.hf.co` for the model files), then
`python3 -I docs/engineering/ai-engineering/benchmarks/ep032/kit/score_heldout.py docs/engineering/ai-engineering/benchmarks/ep032/heldout/qrels-heldout.json 827254be859ce7d58af1ebc9640b6babbbe68a193c40d9cc45bafa0ac9eb9791 1d14187 OUT.json`.
