# ADR-0003: Monorepo layout and toolchains

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Pulse has a Python backend, a TypeScript frontend, and a contract shared between them.
They change together, for example when an endpoint and the screen that uses it ship in
one pull request. The brief proposed `apps/api`, `apps/web`, `packages/contracts`,
`infrastructure`, `docs/architecture`, `docs/adr`, `tests`, `datasets/synthetic`,
`scripts` and `.github/workflows`.

## Decision

One repository, with the proposed layout and these clarifications:

| Path | Holds | Toolchain |
| --- | --- | --- |
| `apps/api` | Python package `pulse`: API, worker, migrations, and their unit and integration tests | uv (`pyproject.toml`, `uv.lock`) |
| `apps/web` | Next.js app | npm workspace |
| `packages/contracts` | Generated OpenAPI document and TypeScript types ([ADR-0008](0008-api-contract-openapi-generated-types.md)) | npm workspace |
| `tests/e2e` | Playwright tests that span the whole stack | npm workspace |
| `infrastructure/docker` | Dockerfiles; the build context is the repository root | Docker |
| `compose.yaml` | Local stack, at the root so that `docker compose up` works without flags | Docker Compose |
| `scripts` | Repository-level scripts (for example the OpenAPI export) | Python, via the API's environment |
| `datasets/synthetic` | Generated, documented, license-clean datasets only | — |

Clarifications against the brief:

- **Backend tests live in `apps/api/tests`, next to the code.** The top-level `tests/` holds
  only cross-application end-to-end tests. Python tooling (pytest rootdir, coverage, mypy)
  works best with tests beside the package, and the top level stays meaningful.
- **`compose.yaml` is at the root, not in `infrastructure/`.** The fresh-clone
  instruction is then a bare `docker compose up --build --wait`.
- **npm, not pnpm.** npm ships with Node, so a fresh clone needs one tool fewer. Three
  small workspaces do not need pnpm's speed or strictness.
- **uv for Python.** It gives a single lockfile, reproducible installs, Python version
  management, and fast CI caching.
- **A Makefile as the command index.** Each target is the command CI runs, so local
  results predict CI results.

## Alternatives considered

- **Separate repositories for API and web.** Contract changes would need coordinated
  releases across repositories; this solves a team-scaling problem Pulse does not have.
- **Turborepo or Nx.** Task caching across many packages is unnecessary for three npm
  workspaces and one Python project, and adds a configuration layer.
- **Poetry or pip-tools.** Both work. uv was preferred for speed and integrated Python
  management.

## Consequences

- Contributors need Docker. Running outside containers also needs uv and Node 24.
- Docker build contexts are the repository root, so `.dockerignore` must keep them small.
