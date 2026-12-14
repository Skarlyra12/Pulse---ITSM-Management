# ADR-0002: Modular monolith with explicit domain boundaries

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Pulse has nine domains (see [domain modules](../architecture/domain-modules.md)). They
share one central data set, the event log, and most analyses read large slices of it.
The team is one engineer. Deployment targets are a laptop and a small server. There is no
independent scaling or release requirement per domain.

Microservices would add network calls, distributed transactions, per-service deployment
and data duplication between domains that mostly read the same events. Nothing would be
gained in return at this scale. A monolith without boundaries would, over time, let every
analysis reach into every table, which makes results hard to trace and modules hard to
change.

## Decision

Build one deployable backend codebase (`apps/api`, Python package `pulse`) with two
process types built from the same image: the HTTP API and the Celery worker.

Inside it, each domain is a module under `pulse/modules/<module>/`, created in the phase
that implements it. Module rules:

1. A module owns its tables. Other modules never query them directly.
2. A module exposes a small public interface (`pulse/modules/<module>/service.py`).
   Other modules import only that.
3. Module dependencies form a directed acyclic graph, fixed in the domain modules
   document. Analytics modules depend on Event Log Management, never on each other's
   internals.
4. Cross-cutting platform code (`pulse.config`, `pulse.database`, `pulse.errors`,
   `pulse.observability`) depends on no domain module.

Rules 1–3 will be enforced mechanically with `import-linter` contracts from Phase 01, when
the first module exists. Phase 00 contains platform code only.

## Alternatives considered

- **Microservices per domain.** Rejected for this scale; see Context. The module
  boundaries keep extraction possible if a real reason appears, such as simulation needing
  separate compute.
- **Layered monolith (routers / services / repositories across all domains).** It
  organises by technical role, so one domain change touches every layer, and nothing
  stops cross-domain coupling.
- **Separate analytics engine library plus a thin API.** Attractive for reuse. Deferred:
  extracting `pulse.modules.*` analytics into a library later is cheap if module rule 2
  holds.

## Consequences

- One deployment, one database, one transaction boundary: simple operations.
- CPU-heavy analyses must not run in the API process; they go to the worker
  ([ADR-0006](0006-asynchronous-processing-celery-redis.md)).
- Boundary discipline relies on review until import-linter contracts land in Phase 01.

## Implementation notes

- 2026-12-14 (Phase 01): rules 1–4 are enforced by five import-linter contracts
  (`[tool.importlinter]` in `apps/api/pyproject.toml`), run by `make lint` and CI. Other
  modules reach Event Log Management only through `pulse.modules.event_logs.service`.
