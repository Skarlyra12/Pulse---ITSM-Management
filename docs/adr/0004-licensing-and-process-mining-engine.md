# ADR-0004: Apache-2.0 and a native process mining engine

- Status: Accepted
- Date: 2026-12-14 (proposed 2026-12-13 with the opposite decision; revised at the
  Phase 00 architectural review, see [History](#history); obligations corrected at the
  Phase 01 review)

## Context

The brief named PM4Py as the process mining library. Checked on PyPI on 2026-12-13,
PM4Py 2.7.23.16 is licensed **AGPL-3.0-or-later**. A Pulse server that imports PM4Py would
have to be offered under the AGPL to its users.

Pulse is a portfolio project. Its purpose is to show engineering depth: an architect
reviewing it should find algorithms Pulse implements and can explain, not only an
integration of a framework. Delivery speed is not a constraint.

## Decision

1. **Pulse is licensed under the Apache License 2.0.**
2. **Process mining algorithms are implemented natively in Python**, on Polars for
   analytical transformations and on NetworkX where graph algorithms fit. They are added
   progressively, as each phase needs them; Pulse does not try to reimplement everything
   PM4Py offers.
3. **PM4Py is not a dependency of the distributed application.** It is not in
   `apps/api/pyproject.toml`, not in `uv.lock`, and not in any image.
4. **PM4Py may serve as an external reference implementation.** It can be used to
   cross-check Pulse's results in an isolated environment (its own virtualenv or
   container, outside Pulse's dependency tree), and is never imported by Pulse code. When
   such a harness is added, it gets its own README stating PM4Py's license. Its outputs
   are never shipped as Pulse results.

### Dependency audit for Apache-2.0

Every package in the installed Python and npm trees was checked on 2026-12-14; see the
[dependency evaluation](../architecture/dependency-evaluation.md#license-compatibility).
Nothing prevents distributing Pulse under Apache-2.0. Being compatible is not the same as
having no obligations. What redistributing the container images requires is recorded in
[license compliance](../engineering/license-compliance.md), and the per-package list in
`THIRD_PARTY_NOTICES.md`.

- **Permissive (MIT, BSD, ISC, Apache-2.0, PSF, 0BSD, BlueOak):** compatible. Copies must
  keep their notices; both images keep each package's license files.
- **LGPL-3.0 (psycopg, in the API image):** compatible. Pulse uses it unmodified and it
  stays a replaceable package. That alone does not meet every condition: publishing the
  image also requires the LGPL and GPL texts and the library's Corresponding Source. The
  same applies to the LGPL-2.1 libraries bundled in `psycopg-binary`. Tracked as RB-7.
- **LGPL-3.0 (sharp's libvips):** in Next.js's production tree but removed from the web
  image, because Pulse does not use image optimisation.
- **MPL-2.0 (Python `pathspec` and `hypothesis`, npm `axe-core`):** development only,
  never shipped.
- **CC-BY-4.0 data (`caniuse-lite`):** build-time only; attributed in the notices.
- **Redis 8 (RSALv2 / SSPLv1 / AGPLv3):** run unmodified as a separate service from the
  official image. Pulse does not distribute it. Valkey (BSD-3-Clause) is a drop-in
  alternative.

## History

| Date | Event |
| --- | --- |
| 2026-12-13 | Proposed: AGPL-3.0-or-later with PM4Py as a runtime dependency |
| 2026-12-14 | Commits `a0a40de` to `930113b` published on GitHub with an AGPL-3.0-or-later `LICENSE` file, on branch `phase-00/foundation` (PR #1) |
| 2026-12-14 | Phase 00 review: decision changed to Apache-2.0 and a native engine; relicensed before merging to `main` |

**Implications of relicensing, as verified on 2026-12-14** (a factual record, not legal
advice):

- **The versions already published keep their license.** Anyone who obtained the commits
  listed above may continue to use them under AGPL-3.0-or-later. Relicensing applies to
  versions from the relicensing commit onward, and does not revoke the earlier grant.
- **The project owner holds the rights needed to relicense.** All commits were authored
  and committed from the owner's GitHub account (`git log`). GitHub lists one
  contributor. There were no external pull requests. The repository had zero forks. No
  third-party source code was copied into the repository: the only third-party texts
  are the license files themselves. The `Co-Authored-By` trailers record that the code
  was written with an AI assistant working on the owner's behalf.
- **No PM4Py code was ever part of Pulse.** PM4Py was only installed in a throwaway
  scratch environment to check compatibility, never in the repository.

## Alternatives considered

| Option | For | Against |
| --- | --- | --- |
| **AGPL-3.0-or-later with PM4Py at runtime** (the original proposal) | Reference-grade algorithms; faster delivery | The portfolio would show an integration, not algorithms; copyleft discourages reuse |
| **Permissive license for Pulse's code with PM4Py at runtime** | Files carry a permissive header | Every deployed build is still governed by the AGPL; misleading |
| **Commercial PM4Py license** | Removes copyleft | Cost; pointless for an open-source portfolio |

## Consequences

- Each algorithm must be specified (the [glossary](../architecture/glossary.md)),
  implemented and validated. The [synthetic datasets](../architecture/synthetic-dataset-strategy.md)
  provide exact expected results, and an external PM4Py harness can provide an
  independent reference.
- Later phases take longer, which is accepted for this project.
- Contributions are accepted under Apache-2.0.
