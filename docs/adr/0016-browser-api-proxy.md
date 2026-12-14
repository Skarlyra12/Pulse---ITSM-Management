# ADR-0016: Browser access to the API through a same-origin proxy

- Status: Accepted (Phase 01 review, subject to the proxy keeping its security checks and
  the API's resource limits applying to proxied requests)
- Date: 2026-12-14

## Context

[ADR-0007](0007-web-frontend-nextjs-server-side-api-access.md) kept every API call
server-side and deferred client-side calls to "a same-origin backend-for-frontend, decided
when the first interactive screen is built". Phase 01's import flow is that screen. It
uploads files of up to 200 MB, polls job state, and pages through events from the
browser.

## Decision

A Next.js route handler at `/api/v1/[...path]` forwards browser requests to the API:

- **Only `/api/v1/*`.** Path segments `.` and `..`, and segments that hide a `/` or `\`
  after decoding, are rejected; each segment is re-escaped before forwarding, so a request
  cannot leave the API's versioned surface.
  Paths that Next.js itself normalises (for example `%2e%2e`) never reach the handler.
- **Streaming.** Request and response bodies are passed through as streams
  (`duplex: "half"`), so uploads are not buffered in the web server.
- **Allow-listed headers.** Requests forward `accept`, `content-type` and
  `content-length` (the API requires the length, see body limits). Responses forward
  `content-type`, `location`, `x-request-id` and `allow`. Cookies and authorization
  headers are never forwarded.
- **Correlation.** A valid incoming `X-Request-ID` is kept, otherwise one is generated,
  so a browser action can be followed through the web and API logs.
- **Errors.** If the API is unreachable, the proxy answers `502` with a problem document
  that names no internal host. An absolute `Location` from the API is reduced to its path.
- **Cross-site writes.** A state-changing request whose `Origin` is another site is
  refused (403). The proxy never forwards `Origin`, so the API alone could not tell a
  cross-site browser request from a server-side one; the API applies the same rule to
  requests that reach it directly.

The API sends no CORS headers, so other sites cannot read its responses; that is not a
defence against cross-site *writes*, which the `Origin` check above handles. Its URL is
configured only on the server (`PULSE_API_URL`).

## Alternatives considered

- **CORS and direct calls to the API.** It exposes a second origin, puts the API URL in
  the bundle, and needs a CORS policy to maintain.
- **Next.js rewrites.** Rewrites are resolved at build time in standalone output, which
  conflicts with one image for every environment.
- **Server actions for uploads.** Server actions have body-size limits, and would
  duplicate the API's contract in a second form.

## Consequences

- One origin for the browser. The CSP planned for phase 09 can be `connect-src 'self'`.
- The web server relays upload bytes. It does not hold them, but its network path
  carries them; size limits are enforced by the API before it reads the body.
- The proxy is covered by Playwright (uploads, polling, deletion, path containment).
