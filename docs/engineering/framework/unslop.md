# Unslop integration (template)

Unslop (a Claude Code skill, `unslop:unslop`) audits a screen for AI-looking patterns,
writes a five-line design direction, then fixes it in nine passes (spacing, colour, icons,
copy, type, layout, details, visuals, motion) against a checklist. It is a skill only: no
hooks, servers or settings. Verify the installed copy's source, revision and licence before
relying on it (on Pulse: CC-BY-4.0, from the publisher's own marketplace, pinned by git
revision).

## Routing rule

- **Applies** to the Engineer when a task changes files that render the UI (adapt: page,
  component and style files; not tests, not API routes, not pure logic), or asks for visual
  design and touches the web app.
- **Never** for backend, data, contract or infrastructure work, even when the text mentions
  "UI".
- The Reviewer may use its checklist, read-only.

## Rules that come with it

- **Checkpoint**: the Engineer writes the audit and the direction and stops for the owner
  before editing (Unslop's own step), unless the spec carries an approved direction. In a
  project with a design system, the design system is the direction: run in polish mode.
- **The project's data rule wins**: no sample or "plausible" data where the product shows
  real data; no invented features or claims; generated images only if the owner asks.
- **Accessibility checks stay green** (the project's axe, keyboard and reflow tests).
- Its snapshot and story scripts need Playwright, Chrome and ffmpeg and start a local
  server: not used unless the owner asks.
