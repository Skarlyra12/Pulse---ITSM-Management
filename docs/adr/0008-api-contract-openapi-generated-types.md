# ADR-0008: OpenAPI as the contract, with generated TypeScript types

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

The web app consumes API responses. Types written by hand on the TypeScript side drift
silently from the Pydantic models that actually produce the responses.

## Decision

- The **FastAPI application is the source of truth**. Pydantic response models generate
  the OpenAPI 3.1 document.
- `scripts/export_openapi.py` writes it to `packages/contracts/openapi.json`, and
  `openapi-typescript` generates `packages/contracts/src/schema.d.ts` from it. Both files
  are committed, so changes to the contract appear in code review as a readable diff.
- The web app imports types only from `@pulse/contracts`.
- **CI regenerates both files and fails on any difference** (`make contracts-check`). A
  change to a response model therefore cannot merge without the matching type change,
  and the web app's type check then covers every consumer.
- At runtime the web app still checks the shape of critical responses (for example the
  readiness report), because types do not validate data.

## Alternatives considered

- **A generated client (openapi-fetch, orval).** Useful once the frontend makes many
  calls; it can be added on top of the same document later.
- **A schema-first contract (writing OpenAPI by hand).** It duplicates the Pydantic
  models and creates a second source of truth.
- **tRPC or GraphQL.** A different API style; REST with OpenAPI keeps the API usable by
  non-TypeScript clients, such as notebooks and scripts, which matter for process
  analysts.

## Consequences

- Changing a response model means running `make contracts`; CI says so if it is
  forgotten.
- Generated files are reviewed like code.
