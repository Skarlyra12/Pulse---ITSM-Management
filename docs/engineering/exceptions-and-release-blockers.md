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
  Verified again on 2026-12-24, run 51499856447 on `main` at `43b7359`: the same annotation
  on four jobs, the fifth skipped.
- **Rules while it lasts:**
  - CI is reported as **not executed**, never as passing.
  - Every applicable CI command is run locally before a merge: `make check`, `make e2e`
    on the running stack, `npm run build`, actionlint, and gitleaks over history. The
    results are recorded in the pull request.
  - Workflow checks and branch protection are not weakened to work around the lock.
- **Closes when:** the billing lock is lifted and the workflow passes on GitHub.
  **Remote CI passing is required for the public release.**

### EX-2: Three performance targets of Phase 06 are missed and accepted

- **Since:** 2026-12-28, the owner's decision on the
  [conformance benchmark](../benchmarks/phase-06-conformance.md). The targets stay as approved
  and the misses are reported as misses
  ([budgets of Phase 06](ai-engineering/phase-06/budgets.md), section 9).
- **The three:**
  - *Another request during the import of a model:* at most 207.7 ms against 100 ms, judged on
    the single highest latency; the median over all requests sent during an import is 54.1 ms and
    the 95th percentile 96.2 ms. Material by the phase's plan. Accepted as a known limitation of
    v1.0 for local single-user use and the read-only demo.
  - *The import of the slowest accepted model:* 2.177 s against 2 s. The budgets' rule that the
    states limit is lowered before release is waived; the limits stay.
  - *The stored result of the ITSM log of a million events:* 65.3 MB against 60 MB. Accepted
    without a change of the tables.
- **Rules while it lasts:**
  - The three are reported as missed, never as met, and the targets are not raised to fit.
  - RB-8 stays open and covers the import of a model; nothing caps imports that run at the
    same time, and several at once were not measured.
- **Closes when:** a model is built outside the API process
  ([TB-47](technical-backlog.md)) and the benchmark's import section meets both targets, for the
  first two; the third closes only by a decision on the target or on the indexes of the case
  table.

### EX-3: The first page of two older lists is over 100 ms after a fresh import, and accepted

- **Since:** 2026-12-31, the owner's decision on the
  [organisational and SLA benchmark](../benchmarks/phase-07-organization.md) of Phase 07. The
  target of 100 ms for the first page of a list stays as it is and the miss is reported as a miss
  ([budgets of Phase 07](ai-engineering/phase-07/budgets.md), section 4, where it is material).
- **The two pages,** both older than Phase 07, on an order-to-cash log of a million events with
  recorded names:
  - *The event pairs of a transition of a model* (Phase 02): 212.8 ms; by run 212.8, 235.7 and
    3.5 ms. This is the missed target of the run.
  - *The pairs of a transition of an analytics result* (Phase 04): 202.8 ms; by run 202.8, 239.7
    and 3.8 ms. The benchmark judges only the slowest first page of a mode, so its table does not
    name this one.
  - With pseudonyms the same two pages measured 7.1 and 5.3 ms and are within the target; their
    first run took 213.3 and 208.1 ms.
- **Cause:** not established. The order of the timings fits a query plan that changed when
  PostgreSQL's automatic analyse refreshed its statistics of the freshly imported events; no plan
  of these pages was recorded and nothing was run to confirm it
  ([TB-56](technical-backlog.md)).
- **Rules while it lasts:**
  - The page is reported as missed, never as met, and the target is not raised to fit.
  - No fix round and no further benchmark sitting in Phase 07 (owner).
  - No figure of a page is wrong: the exception is about time only.
- **Closes when:** the cause is found in Phase 09 ([TB-56](technical-backlog.md)) and both pages
  meet the target in every run of a benchmark that times them right after an import, or the owner
  decides otherwise on the target.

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
| RB-8 | Request rate limits in front of the public demo, per client and on every endpoint, keeping the costliest allowed request below the API's capacity. Mandatory after review 03 (F-16): a view of the largest storable model holds the API's event loop for about 0.19 s ([ADR-0027](../adr/0027-view-identity-cursors-and-caching.md)). Phase 05 adds the variant paths to the scope ([threat model, B11](../security/threat-model.md#b11-process-variants-phase-05)): `/api/v1/datasets/{id}/variants` and everything under `/api/v1/variant-jobs`, `/api/v1/variant-groupings`, `/api/v1/variant-comparisons` and `/api/v1/variant-clusterings`. The costly ones are the three requests for work (demo mode refuses them), filtered rankings and case lists, which read every case of a grouping, and differences, computed on each request. Phase 06 adds the conformance paths ([threat model, B12](../security/threat-model.md#b12-reference-models-and-conformance-checking-phase-06)): everything under `/api/v1/reference-models`, `/api/v1/datasets/{id}/conformance`, `/api/v1/conformance-jobs` and `/api/v1/conformance-results`. The costly ones are the import of a model, which the API reads itself, the check request (demo mode refuses both) and the filtered lists behind a result. Measured on 2026-12-28 ([benchmark](../benchmarks/phase-06-conformance.md)): the import of the slowest accepted model holds a thread of the API for 2.18 s, and another request sent meanwhile takes 54.1 ms at the median and up to 207.7 ms, against 0.7 ms alone (accepted for v1.0 as EX-2); a check of a million events takes up to 7.0 s in the worker; the first page of every list at most 6.7 ms at the median. Several imports at once and concurrent reads were not measured. Phase 07, accepted by the owner on 2026-12-31, adds the paths of the organisational analysis and of SLA rules ([threat model, B13](../security/threat-model.md#b13-organisational-analysis-sla-rules-and-pseudonymised-resource-views-phase-07)): `/api/v1/datasets/{id}/organization`, `/api/v1/datasets/{id}/sla`, everything under `/api/v1/organization-jobs`, `/api/v1/organization-results`, `/api/v1/sla-rules` and `/api/v1/sla-results`, and `/api/v1/presentation`. The costly ones are the two requests for work and the import of a rule, which the API reads itself (demo mode refuses all three, and the deletion of a rule), and the narrowed lists behind a result, which read its rows in key order with a filter ([TB-31](technical-backlog.md)). On a deployment that pseudonymises resource names, four older reads (the events of an activity and the pairs of a transition of a model, the executions of an activity and the pairs of a transition of an analytics result) read the dataset's ID once more for each request. Measured on 2026-12-31 ([benchmark](../benchmarks/phase-07-organization.md)): an analysis of a million events takes up to 8.1 s in the worker at the median of three runs and an evaluation of one rule up to 2.5 s; the import of a rule at its limits takes at most 4.9 ms when accepted and 9.5 ms when refused, and another request sent meanwhile at most 47.6 ms; the first page of every list of this phase at most 25.9 ms at the median, with recorded names or with pseudonyms. The first page of two of the four older reads, the pairs of a transition of a model and of an analytics result, took 212.8 and 202.8 ms right after the import of an order-to-cash log of a million events (EX-3, [TB-56](technical-backlog.md)). Several imports of a rule at once and concurrent reads were not measured | Open (Phase 03; scope extended in Phases 05 and 06, and in Phase 07) |
| RB-9 | Manual accessibility evaluation of the explorer before any accessibility claim: VoiceOver and NVDA passes over its states, the browser's own zoom and text-only zoom, and testing with people who use assistive technology. Automated axe-core, reflow and keyboard checks are in place and do not establish WCAG conformance ([ADR-0026](../adr/0026-explorer-interaction-and-accessibility.md), F-17) | Open (Phase 03) |
| RB-10 | The rest of [TB-39](technical-backlog.md): the text of an error of the database driver or of PostgreSQL is logged as it is, and its `DETAIL` and `CONTEXT` lines can quote row data such as an activity name or a case ID; the engine that Alembic builds for migrations does not hide statement parameters. The larger part of TB-39 was fixed on 2026-12-25: a logged traceback records no local variables, which is where the database password was, and statement parameters are hidden on both engines of the application. Made a mandatory blocker by the owner at G2 of Phase 06 (2026-12-28), to be resolved in Phase 09, before any public deployment. Phase 07, accepted by the owner on 2026-12-31, adds tables whose rows such a text can quote, the same in kind and one more place: `organization_resource` holds resource names, which can name people; `organization_case`, `organization_handover` and `sla_case` hold case IDs; `sla_rule` holds the name and the document of a rule, with its attribute names, values and activity names. The four tables of an analysis and `sla_case` are written with `COPY`, so a data error there can quote a row in its `CONTEXT` line. `organization_resource` has no index and no unique or check constraint on the name, so no key violation can quote one; a row that fails a not-null or a check constraint of its table can still be quoted whole, by the wording that PostgreSQL gives such errors (inferred, not reproduced; the engine's invariants are checked before any row is written). An import of a rule that the database refuses is logged with its SQLSTATE and not with the statement's values (`organization/service.py`). Pseudonymised resource views do not change this: they replace a name in what the API sends, not in the database or in its log ([threat model, B13](../security/threat-model.md#b13-organisational-analysis-sla-rules-and-pseudonymised-resource-views-phase-07)) | Open (Phase 06; owner: Phase 09) |
| RB-11 | The end-to-end suite passes on a deployment in each mode of resource names, `recorded` and `pseudonymised`. Required by the owner at G2 of Phase 07 (2026-12-31, [record](ai-engineering/phase-07/g2-decision.md)). The state at that gate, on the code of commit `74ea838`: with recorded names 73 of 73 passed; with pseudonyms the one run ended with 70 passed, 1 failed and 2 not run. The failed test is `analytics.spec.ts`, "every figure leads to its observations: executions, pairs and cases": the executions table scrolls sideways at 1440 px when a code is longer than the name it replaces, and its wrapper cannot be reached by keyboard ([TB-20](technical-backlog.md), mandatory within Phase 08). The two tests of that file that did not run have no result with pseudonyms. Not closed by changing or skipping a test | Open (Phase 07; TB-20 in Phase 08; both runs before the release) |
