# Threat model

Scope: Pulse as built in Phase 00, plus the threats that the next phases (file import,
analytics, the public demo) introduce, so their controls are designed in rather than
added later. The method is STRIDE per trust boundary. The model is reviewed at every
phase boundary.

## Deployment modes

Pulse has **no accounts, by design** ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
It runs in one of two modes:

- **Local** (the only mode until phase 10): a single-user tool. Every published port binds
  to `127.0.0.1`. The user's own event logs stay on their machine.
- **Demo** (phase 10): an anonymous, internet-facing, **read-only** deployment that holds
  only the committed synthetic scenarios. Every write is rejected server-side.

Hosting real data for several users is out of scope. Exposing a local-mode instance to a
network invalidates the ratings below.

## Assets

| Asset | Why it matters |
| --- | --- |
| Event logs (from Phase 01) | Business-confidential process data. **Resource and case attributes are often personal data**, such as employee names, customer IDs, or free text in ticket fields. GDPR or similar rules likely apply |
| Integrity of results | Decisions are made on discovered processes and metrics. A silently wrong result is a harm in itself ([ADR-0012](../adr/0012-deterministic-traceable-analytics.md)) |
| Credentials | Database and Redis passwords. Pulse stores no user credentials, because it has no accounts |
| Availability | Analyses take long; a single upload, or one demo visitor, must not be able to exhaust the system |
| Demo integrity | The public demo represents the project; defacing or altering its data would mislead visitors |
| Supply chain | Dependencies, base images and CI actions run with access to source and artefacts |

## Trust boundaries

```mermaid
flowchart LR
    browser["Browser"] -- "B1" --> web["Web (Next.js)"]
    client["API client"] -- "B2" --> api["API"]
    web -- "B3" --> api
    api -- "B4" --> db[("PostgreSQL")]
    api -- "B4" --> redis[("Redis")]
    worker["Worker"] -- "B4" --> redis
    worker -- "B4" --> db
    upload["Uploaded file<br/>(untrusted)"] -- "B5" --> worker
    ci["CI / dependencies / images"] -- "B6" --> repo["Code and artefacts"]
```

## Threats and controls

Status legend: **Implemented** (in this pull request), **Planned** (phase named),
**Accepted** (deliberately not addressed, with a reason).

### B1 and B2: users to Pulse

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| S | Someone on the network uses a local instance | Ports bound to 127.0.0.1 | Implemented |
| T, E | A demo visitor uploads, deletes or alters data | Demo mode rejects every write in the API's single write guard, not only in the UI; the demo is reset from its seed on redeploy ([ADR-0013](../adr/0013-public-demo-without-accounts.md)) | Planned: guard in phase 01, demo mode in phase 10 |
| T | Clickjacking of the web app | `X-Frame-Options: DENY` | Implemented |
| T | Script injection into the web app | React escaping; no `dangerouslySetInnerHTML`; **a CSP with nonces is not yet set** | Partly implemented; CSP planned, phase 09 |
| I | MIME sniffing, referrer leakage | `nosniff`, `strict-origin-when-cross-origin`; no `X-Powered-By` | Implemented |
| I | `/docs` loads Swagger UI's script and CSS from `cdn.jsdelivr.net` and its favicon from `fastapi.tiangolo.com`, so the docs page runs third-party script and tells those hosts it was opened | `PULSE_DOCS_ENABLED=false` in exposed deployments, or self-hosted assets. **Not enforced by production settings validation** | Accepted for local use; self-hosting planned, phase 09 |
| D | Request floods, or visitors triggering expensive analyses | Reverse proxy rate limits; in demo mode, precomputed results and per-request bounds on analysis size and time | Planned, phase 10 |

### B3: web to API

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| I | The internal API URL leaks to browsers | API called server-side only; the URL is read at runtime and never sent to the client; the error state names no host | Implemented |
| T | A malformed or hostile API response breaks rendering | Runtime shape check of the readiness report before use | Implemented |
| S | A forged `X-Request-ID` injects into logs | Caller IDs accepted only if they match `[A-Za-z0-9._-]{1,128}`, otherwise replaced | Implemented |

### API error and health surface

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| I | Stack traces or internals in error responses | Central handlers return generic 500 problem documents; tracebacks only in server logs | Implemented |
| I | Validation errors echo submitted values, which may be sensitive | Validation problems list location, message and code, never input | Implemented |
| I | Readiness details reveal hostnames and user names from driver errors | Coarse details only (`unavailable`, `timed out`); the full exception is logged server-side | Implemented |

### B4: application to data stores

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| S | Development credentials used in production | Settings validation refuses to start in production with a missing or known development database password, or with non-JSON logs | Implemented |
| I | Secrets in logs or configuration errors | Settings are never logged; configuration errors name variables but never values, and drop the original exception; Celery masks broker passwords | Implemented |
| I | Secrets in Git | `.env` ignored; compose defaults are documented local-only values; gitleaks scans full history in CI | Implemented |
| T | SQL injection | SQLAlchemy bound parameters only; no string-built SQL with user input | Implemented (convention); enforced by review and Ruff's bandit rules |
| T | Malicious job payloads (Celery deserialisation) | JSON-only serialisation; pickle not accepted | Implemented |
| S, I | Redis without authentication | Not published beyond localhost; requires AUTH and TLS when deployed | Accepted for local use; planned, phase 10 |
| I | Database traffic unencrypted | Same network namespace locally; `sslmode=require` when deployed | Planned, phase 10 |
| E | Container breakout impact | API and web images run as non-root; slim images without compilers | Implemented |

### B5: uploaded event logs (from Phase 01)

This is the largest new attack surface. Its controls are requirements for Phase 01.

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| T, I | XML external entities in XES | Parse with external entities and DTDs disabled (for example `defusedxml`, or lxml with `resolve_entities=False, no_network=True`) | Planned, phase 01 |
| D | Entity expansion ("billion laughs"), zip bombs, huge files | Entity expansion disabled; upload size limit; decompressed-size limit; streaming parsers; job time limits | Planned, phase 01 |
| T | CSV formula injection when results are exported back to spreadsheets | Prefix-escape cells starting with `= + - @` on export | Planned, export phase |
| I | Personal data in logs spreads into results and application logs | Event values are never logged; event logs can be deleted; pseudonymised resource views | Planned, phases 01 and 07 |
| I, T | Demo visitors submit personal or unlawful data | Uploads disabled in demo mode; the demo holds synthetic data only | Planned, phase 10 |
| T | Tampered input changes results unnoticed | SHA-256 of every source file is stored; results reference the event log version ([ADR-0012](../adr/0012-deterministic-traceable-analytics.md)) | Planned, phase 01 |

### B6: supply chain and CI

| STRIDE | Threat | Control | Status |
| --- | --- | --- | --- |
| T | Compromised or moved Action tags | Every third-party Action pinned to a full commit SHA | Implemented |
| E | Workflow token misuse | `permissions: contents: read`; `persist-credentials: false` on checkout | Implemented |
| T | Dependency drift or confusion | Lockfiles (`uv.lock`, `package-lock.json`) installed with `--frozen` / `npm ci`; Dependabot for updates | Implemented |
| T | Vulnerable dependencies | Dependabot alerts and update PRs; `npm install` reported 0 known vulnerabilities at creation | Implemented (monitoring) |
| I | License contamination | License audit of installed trees in the [dependency evaluation](../architecture/dependency-evaluation.md) | Implemented (manual; automate later) |
| T | Base image drift | Base images pinned by tag; Dependabot watches them. Digest pinning: planned | Partly implemented |

## Residual risks: decisions from the Phase 00 review (2026-12-14)

1. **No authentication: accepted**, only for loopback-bound local mode and the synthetic,
   read-only public demo ([ADR-0013](../adr/0013-public-demo-without-accounts.md)).
2. **Swagger UI assets from a third-party CDN: must be fixed before the public release**
   (blocker RB-1).
3. **No content security policy: must be fixed before the public release** (RB-2).
4. **Unencrypted traffic inside the Compose network: accepted for local development
   only.**

Accepted exceptions and every public-release blocker are tracked in
[exceptions and release blockers](../engineering/exceptions-and-release-blockers.md).
