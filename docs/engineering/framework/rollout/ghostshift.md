# GhostShift adoption plan (lightweight)

A plan only: **nothing in the GhostShift repository changes until the owner approves each
step.** Prepared from the repository's public description and README (read with
`gh repo view`, no files fetched), on 2026-12-18. Facts below are as GhostShift states them;
everything else is a question for step 1.

## What GhostShift already is (to respect, not replace)

- **Product**: a deterministic incident-response simulator; a modular monolith (an ASP.NET
  Core API with Application, Infrastructure, a pure simulation engine and Domain; a Next.js
  web app behind a narrow same-origin proxy; PostgreSQL), delivered with Docker Compose.
- **Stack**: .NET 10, C# 14, EF Core 10 (Npgsql); Next.js 16, React 19, TypeScript,
  Tailwind CSS 4.
- **Tests and conventions**: xUnit v3 (unit, architecture tests that fail the build on
  boundary violations, integration against real PostgreSQL with Testcontainers, exhaustive
  enumeration of scenario paths); Playwright on Chromium, Firefox and WebKit with axe,
  keyboard-only play, reduced motion and phone widths; tests that scan for hidden content
  reaching the browser.
- **Knowledge**: its own decision records (ADR-001 to ADR-029, with approved and proposed
  marked), architecture models, a product requirements document with twelve functional
  requirements, a design system, a codebase map, security documents, a roadmap with phase
  gates and handoffs, and V2 requirements per phase.
- **Delivery**: structured phases with explicit acceptance criteria; currently release
  candidate 2.0.0-rc.1; remote CI never runs (every run ends in `startup_failure`), so
  acceptance is run locally on a fresh clone.
- **Sensitivity**: the scenario sources and `docs/product/` contain the scenarios' ground
  truth; the repository is private.

## Principles

- The framework is an **engineering track beside GhostShift's own phases** (EP-GS-00,
  EP-GS-01, ...): it never renumbers or reorders product phases, and it starts between
  releases, after the owner's decision on 2.0.0-rc.1, not during release acceptance.
- **GhostShift's decisions and documents are its sources.** Nothing from Pulse's decisions,
  domain or judgement sets is copied ([framework README](../README.md), "Components").
- **Its gates are the gates**: the .NET suite in Release, the web lint, typecheck and tests,
  the Playwright suite; architecture tests stay the boundary authority.
- Existing subscriptions only; Codex not autonomous until its review sandbox is read-only;
  retrieval off.

## Steps

### EP-GS-00: read-only discovery (one session)

Read, without writing: the agent configuration already present (`CLAUDE.md`, `AGENTS.md`,
`.claude/`), the exact gate commands (deployment guide, release acceptance), the ADR index
and which records are approved, whether the codebase map is Cartographer-generated, the
roadmap position, and the design system. Then **test the toolchain inside the sandbox**, in
a throwaway worktree, and record what fails:

| Question | Why it matters |
| --- | --- |
| Does `dotnet restore` work with a worktree package folder (`--packages dist/nuget`), and does the CLI need anything in the home folder? | The sandbox cannot write the home folder; npm needed the same fix (`--cache dist/npm-cache`) |
| Do the Testcontainers integration tests need the Docker socket? | If so, that test command must be an excluded command, recorded as an unconfined gate |
| Where are Playwright's browsers installed? | A cache in the home folder means the end-to-end command runs outside the sandbox, as Pulse's does |
| Which commands start, stop or reset the database? | They become ask or deny rules |

**Exit**: an adoption brief for the owner, with the toolchain findings and the proposed
exclusions, asks and denies.

### EP-GS-01: governance baseline (no product change)

Project-scoped only: `.claude/settings.json` (sandbox on, bypass disabled, the hard denies,
the asks, a short exclusion list from EP-GS-00), the rules file and `AGENTS.md` with
GhostShift's data rule (synthetic, fictional scenarios only; no real incident or corporate
data), the two guards copied as they are, and the checker adapted with GhostShift's lists
and its fault tests. **Exit**: in a fresh session, routine commands (commits, gates, Orca
reports) run without a prompt, destructive ones ask or are denied, the checker and its fault
tests pass, and the owner has the list of owner-only actions.

### EP-GS-02: roles, routing and knowledge routing

- **Roles** adapted to GhostShift's gates and conventions; the reviewer read-only, test
  execution routed to QA or the coordinator.
- **Routing tables**: areas (Api, Application, Infrastructure, simulation engine, Domain,
  web); security-sensitive paths (sessions and cookies, the proxy, security headers and
  rate limits, database roles and triggers, the production configuration and its HTTPS
  proxy); QA paths (EF Core migrations, the API contract, package references and lockfiles);
  determinism-critical paths (the engine and scoring) routed at least *high*; UI files for
  Unslop.
- **Knowledge routing**: decisions → GhostShift's ADRs (approved ones binding); navigation →
  its codebase map, with `mapped_commit` added at the next owner-approved refresh;
  functional → the PRD and the V2 phase requirements; standards → its security and
  engineering documents; review → the review template and the reviewer's role.
- **Unslop**: the design system and the V2 interaction and motion rules are the approved
  direction (polish mode only); keyboard, reduced-motion, phone-width and axe tests stay
  green; scenario text is never moved into the browser.

**Exit**: routing self-tests with GhostShift's paths; one dry routing of a past task.

### EP-GS-03: one measured pilot

A small, genuine, decision-governed task chosen in discovery (for example a verification
gap against an approved ADR), routed, reviewed independently, mutation-checked, with the
metrics of the Pulse pilot ([evaluation](../evaluation.md)). **Exit**: the owner's
architectural review decides on wider use.

## Risks to record in GhostShift's register

The .NET and Playwright toolchains may need exclusions (unconfined gates); the Testcontainers
suite reaches the Docker socket; remote CI is unavailable, so all evidence is local; the
scenario ground truth is in the repository; Codex is not read-only for reviews; the main
branch's protection and secret scanning are unknown until discovery.

## Rollback

Every step is a reviewed branch of configuration and documents; reverting it restores the
project as it was. No product code changes before EP-GS-03, and that change is an ordinary
reviewed commit.
