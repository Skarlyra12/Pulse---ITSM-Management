# Final integration pull request (content to use)

Prepared on 2026-12-18. The values in `{{double braces}}` exist only after Phase 04 has merged
and the [final integration](spec-final-integration.txt) has run; the coordinator fills them
from that run's report into a copy outside the repository (`dist/`), which becomes the body.
The owner pushes the branch and opens the pull request.

- **Base:** `main`
- **Head:** `integration/personal-ai-engineering-framework`
- **Title:** Personal AI Engineering Framework v0.1: agent governance, engineering docs and layout worker tests
- **Merge method:** create a merge commit (the reports cite commit ids on this branch)

---

## Personal AI Engineering Framework v0.1

Stopping here for the owner's final review. This brings the engineering framework that built
and reviewed Pulse's later phases onto `main`. It changes no product behaviour: the only file
under `apps/` is a new unit test.

"Personal AI Engineering Framework" is a neutral working name for an independent personal
initiative, not associated with any company, commercial organisation or AI provider.

### What this adds

- **Agent configuration.** Five role definitions in `.claude/agents/`, the shared rules in
  `.claude/rules/ai-engineering.md` and `AGENTS.md`, and the project permission policy in
  `.claude/settings.json`: Bash runs in the sandbox, hard denies (pushes to `main`, force
  pushes, merges, printing tokens, reading secrets, erasing volumes), and asks at scope
  boundaries.
- **Guards and checks.** `scripts/read_only_bash_guard.py`, `scripts/git_option_guard.py`,
  and `scripts/check_agent_config.py`, run as `make agents-check`, the first step of
  `make check`.
- **Routing and knowledge.** `scripts/agent_routing.py` (tiers, roles, skills, who runs the
  gates). `scripts/engineering_rag.py` provides deterministic knowledge routing and map
  provenance; its lexical retrieval is experimental and off by default.
- **Decisions.** ADR-0033 to ADR-0036 (*Proposed*) and ADR-0037 (*Accepted* at the EP-03.2
  review), now listed in the ADR index.
- **Documentation.** `docs/engineering/ai-engineering/` holds the workflow, roles, routing,
  knowledge sources, risk register (AER-01 to AER-26), security assessment, validation,
  benchmarks EP-01 to EP-05, the readiness report, and the guide for future phases.
  `docs/engineering/framework/` holds the reusable kit, v0.1.
- **Layout worker tests.** `layout.worker.test.ts` (in `apps/web/src/lib/`) adds 7 contract tests for
  ADR-0024, written in the EP-04 pilot; 8 of 8 injected defects were caught.
- **Codebase map.** Phase 04's map is kept, six architectural details from the EP-03.2
  refresh are re-applied, and `mapped_commit` is `{{M}}`.

### Evidence on `{{final commit}}`

- `make check`, exit 0:
  - agent configuration consistent;
  - Ruff `{{n}}` files; import-linter `{{n}}` kept; ESLint; mypy `{{n}}` and `{{n}}` files;
    `tsc`;
  - web `{{n}}` tests; API `{{n}}` tests (`{{coverage}}`);
  - contracts and notices in sync.
- `npm run build`: `{{result}}`.
- `make e2e`: `{{n}}` tests, axe `{{result}}`. If the owner did not approve the full stack,
  this is "not run".
- `map-status`: current at `{{M}}`.
- `validate_map.py`: `{{result}}`.
- gitleaks 8.30.1 with `--redact`, over this branch and every ref: `{{result}}`.
- CI does not run on this account (EX-1), so the local gates are the evidence.

### Before merging

- The ruleset protecting `main` has been active since 2026-12-18 (id 29894527): pull
  requests only, merge commits only, no force pushes or deletion, no bypass actors. Required
  status checks are added once CI runs again (EX-1).
- ADR-0033 to ADR-0036 statuses are set as the review decides.
- Open risks: AER-09, AER-22, AER-23 (the uv part) and AER-26. AER-01 is controlled, with
  required checks waiting for EX-1; AER-07 is deferred; AER-24 is controlled with a residual
  that only managed settings close. Details are in the readiness report.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
