# Accepted exceptions and public-release blockers

Decisions from architectural reviews that relax a rule temporarily, or that must be
resolved before the public release (roadmap phase 10). Each entry names its owner phase
and the condition that closes it. Nothing here may be closed by weakening a check.

## Accepted exceptions

### EX-1: GitHub Actions cannot run (account billing lock)

- **Since:** 2026-12-14. Accepted at the Phase 00 review as a temporary infrastructure
  exception.
- **Evidence:** workflow run
  [49204416292](https://github.com/Skarlyra12/Pulse---ITSM-Management/actions/runs/49204416292).
  Every job was refused before starting with *"The job was not started because your
  account is locked due to a billing issue."* The workflow never executed.
- **Rules while it lasts:**
  - CI is reported as **not executed**, never as passing.
  - Every applicable CI command is run locally before a merge: `make check`, `make e2e`
    on the running stack, `npm run build`, actionlint, and gitleaks over history. The
    results are recorded in the pull request.
  - Workflow checks and branch protection are not weakened to work around the lock.
- **Closes when:** the billing lock is lifted and the workflow passes on GitHub.
  **Remote CI passing is required for the public release.**

## Accepted risks (Phase 00 review)

| Risk | Decision | Limit |
| --- | --- | --- |
| No authentication | Accepted | Only for loopback-bound local mode and the synthetic, read-only public demo ([ADR-0013](../adr/0013-public-demo-without-accounts.md)) |
| Unencrypted traffic inside the Docker network | Accepted | Local development only |
| Readiness requires an exact schema revision | Accepted | Until rolling deployments are introduced ([ADR-0011](../adr/0011-health-and-readiness-semantics.md)) |

## Public-release blockers (phase 10 cannot complete while any is open)

| ID | Blocker | Status |
| --- | --- | --- |
| RB-1 | Self-host Swagger UI assets, or disable the documentation endpoints in demo mode | Partly addressed (Phase 01): demo mode refuses to start with documentation enabled; self-hosting still open |
| RB-2 | A suitable Content Security Policy. It must allow the explorer's layout worker (`worker-src 'self'`) | Open |
| RB-3 | Validated isolation and network exposure of the public deployment | Open |
| RB-4 | Workflow security checks with zizmor | Open |
| RB-5 | Remote CI passing on GitHub (EX-1 closed) | Open |
| RB-6 | Demo-mode write protection enforced in the backend, not only hidden in the UI | Implemented (Phase 01): write-guard middleware, tested against every state-changing operation; re-verify at release |
| RB-7 | License obligations met before any image is published ([license compliance](license-compliance.md)): the GPL-3.0 text next to psycopg's LGPL-3.0 text; the license texts of the native libraries bundled in `psycopg-binary` and a source offer for its LGPL-2.1 libraries (or a switch to `psycopg[c]` with Debian's `libpq5`); Corresponding Source pointers for the base images' GPL and LGPL packages; an SBOM generated from each published image | Open. Notices, license files in both images and source SBOMs done (Phase 01 review) |
| RB-8 | Request rate limits in front of the public demo. Every view of the largest models reads the whole stored graph, about 0.25 s each ([ADR-0023](../adr/0023-graph-view-and-filter-contract.md)) | Open (Phase 03) |
