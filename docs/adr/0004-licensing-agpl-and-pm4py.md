# ADR-0004: License Pulse under AGPL-3.0-or-later so it can build on PM4Py

- Status: **Proposed, needs a decision at the Phase 00 review**
- Date: 2026-12-13

## Context

The brief names PM4Py as the process mining library. Checked on PyPI on 2026-12-13, PM4Py
2.7.23.16 is licensed **AGPL-3.0-or-later**. On import it prints: *"License: AGPL v3,
commercial use requires open-sourcing your application"*. A commercial license is sold
separately.

The AGPL requires that a work combining AGPL code, when distributed or offered to users
over a network, is made available under the AGPL. A Pulse server that imports PM4Py is
such a work.

The rest of the stack is permissive or weak-copyleft (MIT, BSD, Apache-2.0, PostgreSQL
License, LGPL-3.0 for psycopg), and all of it is compatible with the AGPL. See the
[dependency evaluation](../architecture/dependency-evaluation.md).

Pulse is a public, open-source portfolio project with no plans for proprietary
distribution.

## Decision (proposed)

License Pulse under **AGPL-3.0-or-later** (the `LICENSE` file in this pull request) and use
PM4Py as a runtime dependency, starting in the phase that implements Process Discovery.

Even with PM4Py available, algorithms whose output must trace back to individual events
(the directly-follows graph, frequencies and durations) are implemented on Polars, so that
every number links to the events that produced it. PM4Py supplies algorithms that are
costly to reimplement correctly, such as inductive mining, alignments and token-based
replay. Pulse validates them against the synthetic ground truth
([dataset strategy](../architecture/synthetic-dataset-strategy.md)).

## Alternatives considered

| Option | For | Against |
| --- | --- | --- |
| **A. AGPL-3.0-or-later, use PM4Py** (proposed) | Reference-grade, peer-reviewed algorithms; less code to maintain; consistent licensing | Discourages proprietary reuse of Pulse; derivatives must stay open |
| **B. Permissive license (Apache-2.0 or MIT), no PM4Py at runtime** | Maximum reuse; shows the algorithms implemented first-hand | Inductive mining and alignments are substantial, correctness-critical work; implementations would be unproven without an oracle |
| **C. Permissive license for Pulse's own code, PM4Py as a dependency** | Pulse's files keep a permissive header | Any deployed or distributed build is still governed by the AGPL; it misleads readers about what they can do |
| **D. Commercial PM4Py license** | Removes copyleft | Cost; pointless for an open-source project |

Option B could use PM4Py in tests only, as an oracle. Whether a test-only import creates
a combined work is a legal grey area; it would need its own review.

## Consequences

- Anyone who runs a modified Pulse as a network service must offer its source to users.
- Contributions are accepted under AGPL-3.0-or-later.
- If the review picks option B, the changes are to `LICENSE`, the `license` fields in
  `pyproject.toml` and `package.json`, the OpenAPI `license_info`, and the web footer. No
  Phase 00 code depends on PM4Py.
- PM4Py prints a banner and tqdm progress bars to stdout. The worker must suppress or
  redirect them so that structured logs stay parseable
  ([ADR-0010](0010-observability-structured-logging.md)).
