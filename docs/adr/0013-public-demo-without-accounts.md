# ADR-0013: Public demo without accounts: local and read-only demo modes

- Status: Accepted (Phase 00 review, 2026-12-14)
- Date: 2026-12-14

## Context

Pulse is a portfolio project. Its public release (roadmap phase 10) must be a working
demo that anyone can open **without signing up**, showing the three synthetic scenarios
(IT Service Management, Order-to-Cash, Employee Onboarding).

Pulse has no accounts. On the public internet, an open instance with uploads would be an
abuse vector: storage and CPU exhaustion, hosting of arbitrary content, and processing of
personal data contained in uploaded event logs. That processing would bring data
protection obligations a portfolio demo should not take on.

## Decision

Pulse runs in one of two modes, selected by a validated setting (`PULSE_MODE`), which is
added when the demo is built:

| | `local` (default) | `demo` |
| --- | --- | --- |
| Who | One person on their own machine | Anonymous public visitors |
| Network | Ports bound to `127.0.0.1` | Behind a TLS reverse proxy with rate limits |
| Data | Anything the user imports | Only the committed synthetic scenarios, seeded at deploy |
| Writes (upload, delete, create) | Allowed | **Rejected by the API** with a `urn:pulse:problem:demo-read-only` problem (HTTP 403) |
| Analyses | Unbounded jobs | Precomputed where possible; on-demand analyses bounded in size and time |
| Reset | — | Redeploy restores the seeded state |

Rules that apply from Phase 01 onwards, so that demo mode is a switch rather than a fork:

1. Every state-changing endpoint passes through one write guard in the platform layer.
   Demo mode is enforced there, server-side. Hiding buttons in the UI is not the control.
2. Background jobs started by a request inherit the mode and its limits.
3. No feature may depend on knowing who the user is.

## Alternatives considered

- **Accounts with sign-up.** This contradicts "no sign-up". It adds credential storage,
  recovery flows and personal data for a demo that does not need identity.
- **Anonymous, temporary workspaces with uploads** (deleted after a few hours). This is
  more impressive, because visitors could try their own logs. It brings back the abuse
  and personal-data risks. It could be added later behind its own ADR, with size limits,
  scanning and retention.
- **A static, prerendered demo.** It is cheap and safe, but it shows recorded output, not
  the engine. That contradicts the project's emphasis on a real processing engine.

## Consequences

- Authentication and multi-user hosting of real data are out of scope. Self-hosters run
  local mode on their own machines.
- The threat model treats the demo as an anonymous, read-only, internet-facing service
  ([threat model](../security/threat-model.md)).
- Phase 01 must introduce the write guard with the first write endpoint. Phase 10 adds the
  mode setting, seeding, limits and deployment.

## Implementation notes

- 2026-12-14 (Phase 01): the write guard is ASGI middleware (`pulse.write_guard`), not a
  route dependency. It rejects state-changing requests in demo mode **before the body is
  read**, so a visitor cannot even make the server receive an upload. A test enumerates
  every state-changing operation in the OpenAPI document and expects 403 in demo mode.
  `PULSE_MODE=demo` also refuses to start with `PULSE_DOCS_ENABLED=true` (blocker RB-1).
