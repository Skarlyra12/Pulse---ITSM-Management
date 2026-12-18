# Cartographer integration (template)

Cartographer (a Claude Code plugin) generates `docs/CODEBASE_MAP.md`: modules, files, data
flows, conventions, gotchas and a navigation guide. The framework treats the map as a
generated navigation source: useful, dated, and always below the code and the accepted
decisions.

## Lifecycle

1. **Generate or refresh on the owner's approval**, in incremental update mode, against the
   approved source commit (usually `main`), never as a routine full remap. Readers analyse
   the changed files and report corrections with file and line evidence; the coordinator
   merges them and keeps unchanged sections.
2. **Record provenance** in the map's frontmatter: `last_mapped` (from `date -u`) and
   `mapped_commit` (the commit the map describes).
3. **Commit it**; only committed maps are used.
4. **Agents read it for navigation**; reviewers check what a change relies on against the
   code and the decisions.
5. **Detect staleness**: the code files changed between `mapped_commit` and the current
   commit (Pulse: `engineering_rag.py map-status`).
6. **Validate a refresh**: every path the map names resolves at the source commit, and every
   identifier the refresh introduced exists in the source (Pulse:
   `benchmarks/ep032/kit/validate_map.py`).

## Protected files

Cartographer's update also rewrites the project instructions file (`CLAUDE.md`) and may
touch `AGENTS.md`. Those are governance files: limit a run to the map, or let the owner
approve that edit, and run the checker afterwards.

## Two branches, two maps

When two branches each refreshed the map, resolve the conflict to the newer map, re-apply
only what it lacks as one anchored, refuse-on-mismatch update, set `mapped_commit` to the
merge commit, and run the staleness check and the validator. Pulse's implementation:
`benchmarks/ep05/kit/reapply_map_details.py` (anchored on Pulse's maps; write your own).

## Requirements

The scanner needs `tiktoken`; when it is not installed, plan the readers from `git diff`
and keep the counts of the last full scan, labelled as such.
