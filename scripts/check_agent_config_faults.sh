#!/bin/sh
# Fault injection for scripts/check_agent_config.py: one fault at a time in a mutated copy of the
# project settings, written under dist/ (git-ignored) and checked with --settings (EP-00).
# Run from the repository root. Each case should print the problem it injected.
D=dist/ep00-negtest
mkdir -p "$D"
check() { uv run --project apps/api python scripts/check_agent_config.py --settings "$1" 2>&1 | grep -v '^Agent configuration'; }
inject() { name="$1"; filter="$2"; out="$D/settings-$(echo "$name" | cut -c1).json"; echo "== $name"; jq "$filter" .claude/settings.json > "$out"; check "$out"; }

echo "== clean copy"; cp .claude/settings.json "$D/settings-clean.json"; uv run --project apps/api python scripts/check_agent_config.py --settings "$D/settings-clean.json" 2>&1 | tail -1
inject "a sandbox disabled" '.sandbox.enabled = false'
inject "b unsandboxed retries allowed" '.sandbox.allowUnsandboxedCommands = true'
inject "c npm excluded from the sandbox" '.sandbox.excludedCommands += ["npm *"]'
inject "d a paid API domain allowed" '.sandbox.network.allowedDomains += ["api.anthropic.com"]'
inject "e home writable" '.sandbox.filesystem = {"allowWrite": ["~/"]}'
inject "f outside reads unblocked" 'del(.permissions.blockReadsOutsideWorkingDirectories)'
inject "g home added as a working directory" '.permissions.additionalDirectories = ["~/"]'
inject "h legacy :* pattern re-added" '.permissions.ask += ["Bash(orca orchestration send *bot:*)"]'
inject "i a push allowed" '.permissions.allow += ["Bash(git push origin *)"]'
inject "j push-to-main deny removed" '.permissions.deny -= ["Bash(git push * main)"]'
