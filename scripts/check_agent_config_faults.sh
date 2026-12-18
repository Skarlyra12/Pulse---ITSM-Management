#!/bin/sh
# Fault injection for scripts/check_agent_config.py: one fault at a time in a mutated copy of the
# project settings or of the role files, written under dist/ (git-ignored) and checked with
# --settings or --agents-dir (EP-00, EP-00.1). Run from the repository root. The clean copy must
# be consistent, and each case must print the problem it injected.
#
#   sh scripts/check_agent_config_faults.sh            # with the project's Python (uv)
#   sh scripts/check_agent_config_faults.sh python3    # with another Python, 3.9 or later
PYTHON="${1:-uv run --project apps/api python}"
D=dist/ep00-negtest
mkdir -p "$D/agents"
check() { $PYTHON scripts/check_agent_config.py "$@" 2>&1 | grep -v '^Agent configuration'; }
inject() { name="$1"; filter="$2"; out="$D/settings-$(echo "$name" | cut -c1).json"; echo "== $name"; jq "$filter" .claude/settings.json > "$out"; check --settings "$out"; }

echo "== clean copy"; cp .claude/settings.json "$D/settings-clean.json"; $PYTHON scripts/check_agent_config.py --settings "$D/settings-clean.json" 2>&1 | tail -1
inject "a sandbox disabled" '.sandbox.enabled = false'
inject "b unsandboxed retries allowed" '.sandbox.allowUnsandboxedCommands = true'
inject "c npm excluded from the sandbox" '.sandbox.excludedCommands += ["npm *"]'
inject "d a paid API domain allowed" '.sandbox.network.allowedDomains += ["api.anthropic.com"]'
inject "e home writable" '.sandbox.filesystem.allowWrite = ["~/"]'
inject "f outside reads unblocked" 'del(.permissions.blockReadsOutsideWorkingDirectories)'
inject "g home added as a working directory" '.permissions.additionalDirectories = ["~/"]'
inject "h legacy :* pattern re-added" '.permissions.ask += ["Bash(orca orchestration send *bot:*)"]'
inject "i a push allowed" '.permissions.allow += ["Bash(git push origin *)"]'
inject "j push-to-main deny removed" '.permissions.deny -= ["Bash(git push * main)"]'
# EP-00.1
inject "k all of git excluded again" '.sandbox.excludedCommands += ["git *"]'
inject "l all of orca excluded again" '.sandbox.excludedCommands += ["orca *"]'
inject "m nested sessions excluded again" '.sandbox.excludedCommands += ["claude *"]'
inject "n AGENTS.md writable from the sandbox" '.sandbox.filesystem.denyWrite -= ["./AGENTS.md"]'
inject "o token-printing gh auth status allowed" '.permissions.allow += ["Bash(gh auth status *)"]'
inject "p git option guard hook removed" 'del(.hooks)'
inject "q legacy :* pattern in an exclusion" '.sandbox.excludedCommands += ["git fetch *:*"]'
inject "r agents may approve prompts" '.permissions.deny -= ["Bash(orca orchestration approve *)"]'

echo "== s reviewer guard hook removed"
cp .claude/agents/*.md "$D/agents/"
grep -v 'read_only_bash_guard' .claude/agents/independent-reviewer.md > "$D/agents/independent-reviewer.md"
check --agents-dir "$D/agents"
cp .claude/agents/independent-reviewer.md "$D/agents/"
echo "== t auditor given Write"
sed 's/^tools: Read, Grep, Glob, Bash,/tools: Read, Grep, Glob, Bash, Write,/' .claude/agents/security-auditor.md > "$D/agents/security-auditor.md"
check --agents-dir "$D/agents"
cp .claude/agents/security-auditor.md "$D/agents/"
# EP-00.1 review
echo "== u guard moved to PostToolUse behind a comment (R-5)"
sed 's/^  PreToolUse:$/  PostToolUse:\
    # PreToolUse:/' .claude/agents/independent-reviewer.md > "$D/agents/independent-reviewer.md"
check --agents-dir "$D/agents"
echo "== v a second hooks key overrides the guard"
sed 's/^model: inherit$/model: inherit\
"hooks": {}/' .claude/agents/independent-reviewer.md > "$D/agents/independent-reviewer.md"
check --agents-dir "$D/agents"
echo "== z async: true after a blank line (re-verification)"
awk '{print} /read_only_bash_guard.py/ {print ""; print "          async: true"}' .claude/agents/independent-reviewer.md > "$D/agents/independent-reviewer.md"
check --agents-dir "$D/agents"
cp .claude/agents/independent-reviewer.md "$D/agents/"
inject "w all hooks disabled" '.disableAllHooks = true'
inject "x all of git stash excluded again (R-1)" '.sandbox.excludedCommands += ["git stash *"]'
inject "y governance-path checkout ask removed (R-2)" '.permissions.ask -= ["Bash(git checkout *.claude*)"]'
# Routine commits must not prompt (the rule found responsible, and an async guard)
inject "1 the commit -F ask rule re-added" '.permissions.ask += ["Bash(git commit *-F*)"]'
inject "2 git option guard made async" '.hooks.PreToolUse[0].hooks[0].async = true'
inject "3 the send --on ask re-added (worker reports prompted)" '.permissions.ask += ["Bash(orca orchestration send *--on*)"]'
# EP-03.1: Compose status runs without a prompt; the stack's other operations still ask
inject "4 the broad docker compose ask re-added (status prompted)" '.permissions.ask += ["Bash(docker compose *)"]'
inject "5 the compose down ask removed (volume deletion unguarded)" '.permissions.ask -= ["Bash(docker compose down*)"]'
inject "6 container execution allowed" '.permissions.allow += ["Bash(docker compose exec *)"]'
