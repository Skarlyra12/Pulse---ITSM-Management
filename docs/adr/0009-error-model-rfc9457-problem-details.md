# ADR-0009: RFC 9457 Problem Details for every error

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-13

## Context

FastAPI's default error bodies come in several shapes: `{"detail": "..."}`, a list of
validation errors that echo the submitted input, or Starlette's plain-text 500. Clients
then need per-case parsing. Echoed input can reflect sensitive data back, and unhandled
exceptions risk leaking internals.

## Decision

Every error response is `application/problem+json` per
[RFC 9457](https://www.rfc-editor.org/rfc/rfc9457), built in one module, `pulse.errors`:

| Source | `type` | `status` | Notes |
| --- | --- | --- | --- |
| `PulseError` subclasses (domain) | `urn:pulse:problem:<code>` | from the class | Stable `code` per error; clients branch on `type` |
| HTTP errors (404, 405, ...) | `about:blank` | from the error | `title` is the RFC 9110 reason phrase, fixed in code so it does not change with the Python version; non-standard codes get `HTTP <code>`; headers such as `Allow` are kept |
| Request validation | `about:blank` | 422 | Title `Unprocessable Content`. `errors[]` with `location`, `message`, `code`. **The submitted value is never echoed** |
| Anything unhandled | `about:blank` | 500 | Generic message. The traceback goes only to the server log |

Every problem carries `instance` (the request path) and `request_id`, which matches the
`X-Request-ID` header and the server logs
([ADR-0010](0010-observability-structured-logging.md)).

Domain modules raise `PulseError` subclasses and never build error responses themselves.

The OpenAPI document declares `4XX` and `5XX` responses with the `ProblemDetail` schema
under `application/problem+json` on every operation, so the error shape is part of the
published contract ([ADR-0008](0008-api-contract-openapi-generated-types.md)).

**One deliberate exception:** `GET /health/ready` answers 503 with its readiness report
(`application/json`), because "not ready" is the state the caller asked about, not a
failed request ([ADR-0011](0011-health-and-readiness-semantics.md)).

Validation messages come from Pydantic. Built-in messages do not contain input values.
Custom validators written in later phases must not put submitted values into their
messages either, because those messages reach the client.

## Alternatives considered

- **FastAPI defaults.** Inconsistent shapes, and they echo input; see Context.
- **A custom error envelope.** It works, but reinvents a standard that clients and tools
  already understand.

## Consequences

- One shape for clients to handle; problem types are a documented, stable part of the
  API.
- Debugging a 500 starts from the `request_id` in the response, then the logs.
