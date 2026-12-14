# ADR-0007: Next.js web app that calls the API server-side

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

Pulse needs a web interface. Process maps will be interactive graphs (React Flow), and
most other screens are data views. The API runs on an internal network in Compose and in
most deployments.

## Decision

- **Next.js 16 (App Router) with React 19 and TypeScript 5.9**, built with
  `output: "standalone"` into a small Node image that runs as a non-root user.
- **Server components call the API server-side**, using `PULSE_API_URL`, which is read
  at request time. Consequences:
  - the browser never needs the API's address, and the API needs no CORS policy;
  - one image runs in every environment, because no API URL is baked in at build time;
  - API failures are handled on the server and rendered as states. Phase 00 already
    distinguishes *ready*, *not ready* and *API unreachable*.
- **Client-side calls**, needed later for interactive process maps, will go through
  same-origin Next.js route handlers (backend-for-frontend), not through the API
  directly. That decision gets its own ADR when the first interactive screen is built.
- **React Flow (`@xyflow/react`, MIT)** is the planned graph renderer. It is not installed
  until a phase uses it. Its peer requirement (`react >= 18`) is compatible with
  React 19.
- Baseline security headers are set in `next.config.ts`: `nosniff`, `DENY` framing,
  a strict referrer policy, a restrictive permissions policy, and no `X-Powered-By`.
- **Visual language:** a quiet, paper-and-ink instrument readout. Figures are set in a
  tabular monospace face. Colour appears only where it carries meaning (pass or fail).
  The interface shows only data the API returned, and empty states say so plainly.

## Alternatives considered

- **Vite single-page app.** Lighter, but it would need CORS or a separate proxy, and
  the API URL would be baked in at build time. Server rendering also suits data views.
- **Remix / React Router 7.** Comparable; Next.js has the larger ecosystem and is the
  stack the brief names.
- **Server-rendered templates from FastAPI (HTMX).** Simple, but a poor fit for rich
  graph interaction.

## Consequences

- The web tier is a real server. It needs a health check and runs as its own container.
- TypeScript and ESLint are held below their newest majors until the Next.js and
  openapi-typescript peer ranges allow them
  ([dependency evaluation](../architecture/dependency-evaluation.md)).
- A Content Security Policy with nonces is not configured yet; see the
  [threat model](../security/threat-model.md).
