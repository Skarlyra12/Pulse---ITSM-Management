# ADR-0001: Record architecture decisions

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Pulse is built in phases, with an architectural review between them. Reviewers, and
later contributors, need to see why the system is shaped the way it is, without
reconstructing it from commit history.

## Decision

Significant decisions are recorded as ADRs in `docs/adr/`, numbered sequentially, one
decision per file, using the [template](template.md). A decision counts as significant
when it is expensive to reverse, or when it constrains more than one domain module. That
covers dependencies, data models, module boundaries, protocols, and security posture.

A pull request that makes such a decision includes the ADR. Accepted ADRs are not
edited; a new ADR supersedes them.

## Alternatives considered

- **A single architecture document, updated in place.** It records the current state but
  loses the reasoning and the rejected options, and those are what reviewers need.
- **Decisions in pull request descriptions.** Hard to find later, and tied to the hosting
  platform.

## Consequences

- Reviews can challenge a decision at the level of its reasoning.
- Writing an ADR costs about half an hour per significant decision.
