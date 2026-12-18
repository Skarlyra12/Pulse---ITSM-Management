# Experimental retrieval (optional)

**Off by default.** On Pulse a local lexical retriever, then routing by kind of question,
then a local embedding model, were measured on two independent held-out sets; none reached
the targets (Governing@1 ≥ 0.80, Governing@5 ≥ 0.90), while explicit references read whole
held the deciding passage for nearly every question. Adopt explicit references and
knowledge routing first; add retrieval only to find sources a spec forgot to name.

## If a project enables it

- **Index only approved, committed documentation** read from git objects at the current
  commit or an ancestor; refuse other branches. Never the working tree, other worktrees,
  data, secrets, evaluation sets or experiment folders. Source code by path only, if at all.
- **Provenance on every passage**: path, lines, blob, commit; proposed decisions labelled
  not binding; generated maps labelled with their staleness.
- **Authority prior**: accepted decisions above context, rejected alternatives, proposed
  records and generated summaries.
- **Supplement, never replace**: a pack is appended to a spec that already names its
  sources; it is never the only context, and scores never route work.
- **Shadow mode first**: generate packs and record them without giving them to workers.
- **Evaluate before trusting it** ([evaluation](evaluation.md)), with an independent
  held-out set, and stop when the targets are missed: no open-ended tuning cycle.
- **Semantic models** need the owner's approval: pinned versions and model revision,
  verified hashes, official sources only, local and offline execution, no repository
  content sent anywhere.

Pulse's implementation: `scripts/engineering_rag.py` (standard library); its configuration
(sources, vocabulary, topics) is Pulse's and must be rewritten for another project.
