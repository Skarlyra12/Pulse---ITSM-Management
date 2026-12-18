# ADR-0036: Agents run on the owner's existing subscriptions only

- Status: Proposed
- Date: 2026-12-17

## Context

Pulse's agents run on the owner's own accounts: Claude Code signed in with a claude.ai
**Max 5x** subscription, and Codex signed in with a ChatGPT **Plus** subscription. Both
CLIs can also run on billed paths: an Anthropic or OpenAI API key, a cloud provider
(Bedrock, Vertex, Foundry), paid extra usage beyond the plan, purchased credits, or limit
resets. Several of these are one command or one settings key away
(`codex login --with-api-key`, `claude setup-token`, an `apiKeyHelper` or `ANTHROPIC_API_KEY`
in a settings file, `orca account add` or `select`).

Verified read-only on 2026-12-17 ([validation](../engineering/ai-engineering/validation.md)):
no API key or provider variable in the environment or the settings; the 13 EP-00 Claude
sessions reported `apiKeySource: none`, `isUsingOverage: false`, `overageStatus: rejected`;
Codex reported `plan_type: plus` and a credit balance of 0; Orca launches both with the
system sign-ins and holds no separate accounts.

Claude Code prints a `total_cost_usd` for every session whatever the sign-in. It is computed
from tokens at API prices. On a subscription it is an estimate, not a charge, and EP-00
first reported it as a cost.

The real constraint is the plans' usage allowance. The two EP-00 Codex reviews took the Plus
five-hour window from 2% to 20% and the weekly window from 2% to 5%.

## Decision

1. **Subscriptions only.** Agents use the existing Claude Max 5x and ChatGPT Plus
   subscriptions and nothing else.
2. **Status is autonomous.** `claude auth status`, `codex login status` and
   `orca account list` are allowed without a prompt.
3. **Changes need the owner, every time.** Signing in or out, tokens (`claude setup-token`),
   the enterprise gateway, `codex login` with any option except `status`, `codex logout`,
   `orca account add`, `select` and `rm`, and edits to the Claude and Codex settings files
   ask the owner. So would buying credits, enabling extra usage, using a limit reset or
   configuring a paid API; these happen in web or app account pages that no CLI reaches,
   and the shared rule 11 forbids agents from doing them there.
4. **No billed path in project settings.** `make agents-check` fails if
   `.claude/settings.json` or `.claude/settings.local.json` sets `apiKeyHelper`,
   `awsAuthRefresh`, `awsCredentialExport`, an API-key or provider variable in `env`, or a
   `forceLoginMethod` other than `claudeai`.
5. **Costs are reported as estimates.** A CLI's cost figure is reported as "API-equivalent
   estimate, not a charge", with the allowance it consumed where known.
6. **Codex reviews are reserved** for substantive architectural changes, security-sensitive
   changes and phase acceptance gates, because they draw on the smaller allowance
   ([ADR-0033](0033-multi-agent-engineering-on-orca.md)).

## Alternatives considered

- **Pay-as-you-go API keys for unattended agents.** Predictable rate limits, but a new and
  open-ended cost the owner has not approved.
- **Deny all authentication commands.** Status checks would stop working, and a sign-in the
  owner wants would have to be done outside the session; ask keeps the owner in control.
- **Rely on the providers' account settings alone.** Extra usage is disabled at account
  level today, but a setting can change; the repository should not depend on it.

## Consequences

- No spending without a decision by the owner, and that decision is visible in the session.
- Work stops at the plans' limits instead of spilling into paid usage; Codex reviews must be
  planned against the Plus allowance.
- Account pages, payment methods and limit resets stay outside what the repository can
  check; they are the owner's to watch (AER-20).
