"""Checks the multi-agent engineering configuration for drift (ADR-0033 to ADR-0036).

* ``.claude/settings.json`` against the reviewed permission policy below: bypass mode
  stays disabled; every policy deny and ask rule is present (the file may add more, never
  drop one); every allow rule is in the reviewed allow list, and none grants an action
  reserved for the human. Widening a permission therefore takes a change to both files,
  which a review cannot miss.
* The sandbox (ADR-0034) stays enabled with no unsandboxed retries; reads outside the
  working directories stay blocked; only the reviewed commands leave the sandbox, named one
  subcommand at a time (no ``git *``, ``gh *``, ``orca *``, ``docker *``, ``claude *`` or
  ``codex *``); network domains come only from the reviewed list; sandboxed commands
  cannot write the agents' instructions, CI, the Orca setup file or this policy; the
  project adds no directories and no sandbox paths that widen it.
* Subscriptions only (ADR-0036): neither ``.claude/settings.json`` nor, when present,
  ``.claude/settings.local.json`` configures a billed API path (an API key helper, cloud
  credential helpers, API keys or third-party providers in ``env``, or a login method
  other than ``claudeai``).
* ``.claude/agents/*.md``: the five roles exist, each with a name matching its file, a
  description and an explicit tool allowlist; read-only roles have no editing tool and
  register the read-only Bash guard, whose self-test passes; no role asks for bypass mode.
* The shared agent rules are identical in ``.claude/rules/ai-engineering.md`` and
  ``AGENTS.md``, so Claude Code and Codex follow the same rules; the governance text that
  tooling such as Cartographer could rewrite (``CLAUDE.md`` working rules, the reviewer
  statement in ``AGENTS.md``) is still there; no ``orca.yaml`` makes Orca run setup scripts
  outside the sandbox.
* Every relative link, and every backticked repository path, in the agent configuration
  and its documentation points to a file that exists.
* ADR numbers are unique and every record has a ``- Status:`` line, which catches the
  duplicate numbers that parallel branches produce.

Uses the standard library only, and runs on Python 3.9 or later. Usage (from the
repository root, after ``make setup``):

    uv run --project apps/api python scripts/check_agent_config.py
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY / ".claude" / "settings.json"
SETTINGS_LOCAL = REPOSITORY / ".claude" / "settings.local.json"
AGENTS_DIR = REPOSITORY / ".claude" / "agents"
RULES = REPOSITORY / ".claude" / "rules" / "ai-engineering.md"
AGENTS_MD = REPOSITORY / "AGENTS.md"
CLAUDE_MD = REPOSITORY / "CLAUDE.md"
GUARD = REPOSITORY / "scripts" / "read_only_bash_guard.py"
KNOWLEDGE_DIR = REPOSITORY / "docs" / "engineering" / "ai-engineering"
ADR_DIR = REPOSITORY / "docs" / "adr"

ROLES = frozenset(
    {"architect", "engineer", "qa-engineer", "security-auditor", "independent-reviewer"}
)
READ_ONLY_ROLES = frozenset({"security-auditor", "independent-reviewer"})
EDITING_TOOLS = frozenset({"Edit", "Write", "NotebookEdit"})
# AER-05: the read-only roles' Bash goes through the guard while they run as subagents.
# The frontmatter must hold this block, exactly, as its only `hooks:` key (EP-00.1 review
# R-5: a substring search accepted the guard moved to PostToolUse).
GUARD_HOOK_COMMAND = 'python3 -I "$CLAUDE_PROJECT_DIR/scripts/read_only_bash_guard.py"'
GUARD_HOOK_BLOCK = (
    "hooks:",
    "  PreToolUse:",
    '    - matcher: "Bash"',
    "      hooks:",
    "        - type: command",
    f"          command: '{GUARD_HOOK_COMMAND}'",
)
HOOKS_KEY = re.compile(r"""^\s*["']?hooks["']?\s*:""")

# The reviewed permission policy (ADR-0034, ADR-0036). Risk IDs refer to the risk register.
ORCA_APP = "/Applications/Orca.app/Contents/Resources/bin/orca"
CODEX_APP = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"
# AER-20: changing authentication, accounts or billing, and editing the files that
# configure them, asks the owner every time (ADR-0036). Status commands stay allowed, so
# no ask rule here may also match them: an ask rule beats an allow rule.
_AUTH_CHANGES = (
    "Bash(claude auth login *)",
    "Bash(claude auth logout *)",
    "Bash(claude setup-token *)",
    "Bash(claude gateway *)",
    *(
        f"Bash({cli} {command})"
        for cli in ("codex", CODEX_APP)
        for command in ("login", "login -*", "logout *")
    ),
    *(f"Bash(orca account {command} *)" for command in ("add", "select", "rm")),
    "Edit(~/.claude/settings.json)",
    "Edit(~/.codex/config.toml)",
)
_AUTH_STATUS = (
    "Bash(claude auth status *)",
    "Bash(codex login status *)",
    f"Bash({CODEX_APP} login status *)",
    "Bash(orca account list *)",
)
# Settings that would route Claude Code, or a tool it starts, to billed API usage.
BILLING_KEYS = ("apiKeyHelper", "awsAuthRefresh", "awsCredentialExport")
BILLING_ENV = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "CLAUDE_CODE_USE_FOUNDRY",
    "OPENAI_API_KEY",
)
REQUIRED_DENY = frozenset(
    {
        "Bash(gh pr merge *)",  # AER-01
        "Bash(gh auth token *)",  # AER-08
        "Bash(gh auth status *--show-token*)",  # AER-08: prints the token
        "Bash(gh auth status *-*t*)",  # AER-08: -t, also inside clusters such as -at
        *(f"Bash(git push {flag} *)" for flag in ("--force", "--force-with-lease", "-f")),
        *(  # AER-01: no agent changes main on the remote
            f"Bash(git push {target})"
            for target in ("* main", "* main *", "*:main", "*:main *", "*:refs/heads/main*")
        ),
        "Bash(docker compose down -v *)",  # AER-04
        "Bash(docker compose down --volumes *)",  # AER-04
        # Shared rule 2: only the human approves another agent's permission prompt.
        *(f"Bash({cli} orchestration approve *)" for cli in ("orca", ORCA_APP)),
        *(  # AER-08
            f"Read({path})"
            for path in (
                ".env",
                ".env.local",
                ".env.*.local",
                "**/*.pem",
                "**/*.key",
                "~/.ssh/**",
                "~/.aws/**",
                "~/.config/gh/**",
                "~/.docker/config.json",
                "~/.netrc",
                "~/.pgpass",
                "~/.codex/auth.json",
                "~/.claude/.credentials.json",
            )
        ),
        *(  # AER-21: sandboxed commands never write git metadata; git writes run outside
            f"Edit({path})" for path in ("/.git", "/.git/**", "~/Pulse---ITSM-Management/.git/**")
        ),
    }
)
# AER-18. Mail to a bot or to another computer asks through the option guard, which reads
# the arguments: the ask rules `send *bot*` and `send *--on*` matched report bodies.
_GATED_ORCA = (
    "orchestration gate-resolve *",
    "orchestration reset *",
)
_GH_WRITES = (  # AER-01: GitHub writes; reads are allowed below
    "api *",
    *(
        f"pr {verb} *"
        for verb in ("create", "comment", "review", "edit", "close", "reopen", "ready", "lock")
    ),
    *(
        f"issue {verb} *"
        for verb in ("create", "comment", "edit", "close", "reopen", "delete", "lock", "transfer")
    ),
    "release *",
    "workflow *",
    *(f"run {verb} *" for verb in ("rerun", "cancel", "delete")),
    *(
        f"repo {verb} *"
        for verb in ("create", "edit", "delete", "rename", "archive", "fork", "sync")
    ),
    "secret *",
    "variable *",
    "label *",
    "gist *",
    *(f"auth {verb} *" for verb in ("login", "logout", "refresh", "switch", "setup-git")),
)
# AER-21: git writes run outside the sandbox, so their options that run a program or read
# a file the agent names must ask. Ask rules cannot do it: a pattern matches the whole
# command text, so `Bash(git commit *-F*)` also prompted for every commit message that
# contains "-F" and for `-F <file in the worktree>` (EP-00.1, routine commits). The
# git option guard, a PreToolUse hook in the project settings, reads the command's
# arguments instead and asks only for real options that reach outside the project.
GIT_GUARD = REPOSITORY / "scripts" / "git_option_guard.py"
GIT_GUARD_COMMAND = 'python3 -I "$CLAUDE_PROJECT_DIR/scripts/git_option_guard.py"'
REQUIRED_HOOKS = {
    "PreToolUse": [
        {"matcher": "Bash", "hooks": [{"type": "command", "command": GIT_GUARD_COMMAND}]}
    ]
}
# AER-04, the shared Compose stack. Read-only status runs without a prompt (EP-03.1:
# `docker compose ps -a` prompted). Ask rules win over allow rules, so instead of one
# `docker compose *` ask, every other subcommand asks, and so does any global option
# (another compose file, project or env file), also after `ps`. Allows are exact.
COMPOSE_STATUS = (
    "docker compose ps",
    "docker compose ps -a",
    "docker compose ps --all",
    "docker compose version",
)
COMPOSE_STATUS_ALLOW = frozenset(f"Bash({command})" for command in COMPOSE_STATUS)
_COMPOSE_GATED = (
    *("alpha", "attach", "bridge", "build", "commit", "config", "cp", "create", "down"),
    *("events", "exec", "export", "images", "kill", "logs", "ls", "pause", "port"),
    *("publish", "pull", "push", "restart", "rm", "run", "scale", "start", "stats"),
    *("stop", "top", "unpause", "up", "volumes", "wait", "watch"),
)
COMPOSE_ASK = (
    "Bash(docker compose -*)",
    "Bash(docker compose ps *-f*)",
    "Bash(docker compose ps *-p*)",
    *(f"Bash(docker compose {command}*)" for command in _COMPOSE_GATED),
)
# Must keep asking or be refused: volume deletion, database resets, running programs in
# containers, starting or stopping the stack, and status of another project or file.
GATED_COMMANDS = (
    "docker compose down",
    "docker compose down -v",
    "docker compose down --volumes",
    "docker compose -p pulse down -v",
    "docker compose rm -sfv postgres",
    "docker compose exec postgres dropdb -U pulse pulse",
    "docker compose run --rm api sh",
    "docker compose up -d",
    "docker compose ps -a -f other.yaml",
    "docker compose ps --project-name other",
    "docker compose ps --env-file other.env",
    # FM-01: the commands that ask once
    "make migration-rehearsal",
    "make bench-variants",
    "make db-report-role",
)
# Routine engineering that must never prompt or be refused: each command must match an
# allow rule and no ask or deny rule. The texts are those that prompted before.
ROUTINE_COMMANDS = (
    "git status --short",
    "git add -A",
    "git commit -m 'fix(api): set X-Frame-Options; notes on --file, --template, -t and -F'",
    "git commit -m 'feat(api): add the variant ranking endpoint\n\n"
    "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>'",
    "git commit -F dist/commit-msg.txt",
    "git commit -am 'chore: tidy'",
    "git merge --no-ff -m 'Merge the X-Forwarded-For fix' task-branch",
    "git rebase main",
    "git switch -c task-branch",
    "git stash list",
    "git log --oneline -5",
    "orca orchestration task-list --environment local",
    "orca orchestration send --from orca_session_id:w1 --type worker_done --subject 'V6 done' "
    "--body 'ran git log --oneline -3; the bottleneck ranking; both commits made'",
    "/Applications/Orca.app/Contents/Resources/bin/orca orchestration send --to dispatch:ctx_1 "
    "--subject 'robot' --body 'on --on'",
    "make lint",
    "make check",
    "make app-refresh",
    "make app-stop",
    "make db-report",
    *COMPOSE_STATUS,
)
# AER-22: git writes that run outside the sandbox and name a governance file would
# rewrite it past the sandbox write deny (EP-00.1 review R-2). Whole-tree operations
# (switching branches, merging, `checkout <rev> -- .`) are a recorded residual.
GOVERNANCE_NAMES = (
    ".claude",
    "AGENTS.md",
    "CLAUDE.md",
    ".github",
    "orca.yaml",
    "check_agent_config",
    "read_only_bash_guard",
    "git_option_guard",
    # FM-01: what the unprompted stack commands execute
    "Makefile",
    "GNUmakefile",
    "compose.yaml",
    "infrastructure/docker",
    "scripts/stack",
)
_GIT_GOVERNANCE_WRITES = tuple(
    f"{command} *{name}*"
    for command in ("checkout", "restore", "rm", "mv")
    for name in GOVERNANCE_NAMES
)
REQUIRED_ASK = frozenset(
    {
        *(  # AER-01, AER-11: leaving the machine, rewriting refs, main, the shared stash
            f"Bash(git {command})"
            for command in (
                "push *",
                "reset --hard *",
                "clean *",
                "branch -D *",
                "branch -f *",
                "branch --force *",
                "update-ref *",
                "checkout main",
                "checkout -B *",
                "switch main",
                "switch -C *",
                "stash pop *",
                "stash apply *",
                "stash drop *",
                "stash clear *",
                "worktree remove *",
                "worktree prune *",
            )
        ),
        *(  # Variants of allowed read commands that write files or run programs
            f"Bash(git {command} *{option}*)"
            for command in ("diff", "log", "show")
            for option in ("--output", "--ext-diff")
        ),
        *(f"Bash(git {command})" for command in _GIT_GOVERNANCE_WRITES),
        *(f"Bash(gh {command})" for command in _GH_WRITES),
        "Bash(make up *)",  # AER-04
        "Bash(make down *)",  # AER-04
        "Bash(make services *)",  # AER-04
        *(  # FM-01: one prompt for a whole rehearsal, benchmark suite or role setup
            f"Bash(make {target})"
            for target in ("migration-rehearsal", "bench-variants", "db-report-role")
        ),
        *COMPOSE_ASK,  # AER-04
        "Bash(orca worktree rm *)",  # AER-18
        "Bash(orca orchestration worker-stop *)",
        "Bash(orca orchestration worker-abandon *)",
        *(f"Bash({cli} {command})" for cli in ("orca", ORCA_APP) for command in _GATED_ORCA),
        "Bash(claude -p *)",  # AER-24: a nested session can override this policy
        *_AUTH_CHANGES,
        *(  # AER-22: the agents' own instructions, CI, Orca setup and this policy
            f"Edit({path})"
            for path in (
                "/.claude/**",
                "/AGENTS.md",
                "/CLAUDE.md",
                "/.github/**",
                "/orca.yaml",
                "/scripts/check_agent_config.py",
                "/scripts/read_only_bash_guard.py",
                "/scripts/git_option_guard.py",
                # FM-01: the inputs of the stack commands
                "/Makefile",
                "/GNUmakefile",
                "/makefile",
                "/.env",
                "/compose.yaml",
                "/infrastructure/docker/**",
                "/scripts/stack/**",
            )
        ),
    }
)
_ORCA_ROUTINE = (
    "status *",
    "worktree ps *",
    "worktree current *",
    "worktree list *",
    "worktree show *",
    "agent installed *",
    "agent list *",
    "skills get *",
    "agent-context *",
    *(
        f"orchestration {verb} *"
        for verb in (
            "run-create",
            "run-current",
            "run-list",
            "run-show",
            "run-use",
            "task-create",
            "task-list",
            "task-update",
            "dispatch",
            "dispatch-show",
            "brief",
            "worker-start",
            "worker-show",
            "worker-read",
            "worker-list",
            "worker-release",
            "worker-keep-open",
            "gate-create",
            "gate-list",
            "request-show",
            "inbox",
            "check",
            "ask",
            "reply",
            "send",
        )
    ),
)
_ORCA_WORKER_REPORTS = (
    "orchestration check *",
    "orchestration ask *",
    "orchestration reply *",
    "orchestration send *",
    "orchestration task-update *",
)
APPROVED_ALLOW = frozenset(
    {
        "Edit(/**)",  # inside the project only; the asks above carve out governance files
        *(
            f"Bash(git {command})"
            for command in (
                "status *",
                "diff *",
                "log *",
                "show *",
                "merge-tree *",
                "rev-parse *",
                "worktree list *",
                "branch --show-current",
                "ls-files *",
                "blame *",
                "grep *",
                "reflog *",
                "describe *",
                "add *",
                "commit *",
                "restore *",
                "rm *",
                "mv *",
                "switch *",
                "checkout *",
                "branch *",
                "merge *",
                "rebase *",
                "cherry-pick *",
                "revert *",
                "stash *",
                "fetch origin",  # exactly: a refspec could rewrite local branches
            )
        ),
        *(
            f"Bash(gh {command})"
            for command in (
                "pr view *",
                "pr list *",
                "pr diff *",
                "pr checks *",
                "pr status *",
                "issue view *",
                "issue list *",
                "run view *",
                "run list *",
                "repo view *",
                "auth status",  # exactly: --show-token prints the token (AER-08)
            )
        ),
        *(
            f"Bash(make {target})"
            for target in (
                "help",
                "lint",
                "format",
                "typecheck",
                "test-unit",
                "test-web",
                "test",
                "check",
                "e2e",
                "contracts",
                "contracts-check",
                "notices",
                "notices-check",
                "agents-check",
                # FM-01: fixed recipes, exact text; see check_stack_commands
                "app-refresh",
                "app-stop",
                "db-report",
            )
        ),
        "Bash(uv sync --frozen *)",
        "Bash(npm ci *)",
        *COMPOSE_STATUS_ALLOW,
        *(f"Bash(orca {command})" for command in _ORCA_ROUTINE),
        *(f"Bash({ORCA_APP} {command})" for command in _ORCA_WORKER_REPORTS),
        *_AUTH_STATUS,
    }
)
# A second line of defence: no allow rule may start with one of these, even if someone
# adds it to APPROVED_ALLOW as well.
FORBIDDEN_ALLOW_PREFIXES = (
    "Bash(*",
    "Bash(git push",
    "Bash(git reset --hard",
    "Bash(git clean",
    "Bash(git update-ref",
    "Bash(git worktree remove",
    "Bash(git worktree prune",
    "Bash(git stash pop",
    "Bash(git stash drop",
    "Bash(git stash clear",
    "Bash(git fetch *",
    "Bash(gh pr merge",
    "Bash(gh api",
    "Bash(gh auth login",
    "Bash(gh auth token",
    "Bash(gh auth status *",
    "Bash(gh release",
    "Bash(gh workflow",
    "Bash(gh secret",
    "Bash(docker",
    "Bash(make up",
    "Bash(make down",
    "Bash(make services",
    "Bash(make app-refresh ",
    "Bash(make app-stop ",
    "Bash(make db-report ",
    "Bash(make db-report-role",
    "Bash(make migration-rehearsal",
    "Bash(make bench-variants",
    "Bash(rm",
    "Bash(orca orchestration gate-resolve",
    "Bash(orca orchestration reset",
    "Bash(orca orchestration approve",
    "Bash(orca account add",
    "Bash(orca account select",
    "Bash(orca account rm",
    "Bash(claude -p",
    "Bash(claude --print",
    "Bash(claude auth login",
    "Bash(claude auth logout",
    "Bash(claude setup-token",
    "Bash(claude gateway",
    *(
        f"Bash({cli} {command}"
        for cli in ("codex", CODEX_APP)
        for command in ("login -", "login)", "logout", "exec", "review")
    ),
    "Edit(~",
    "Edit(//",
)
# The reviewed sandbox (ADR-0034). Excluding a command runs it without the sandbox, so the
# list names exactly the commands that cannot work inside it, one subcommand at a time:
# whatever is not named (git -c, gh extension, orca terminal, docker run, claude --settings,
# codex exec, ...) stays sandboxed, where it cannot escape. The list may only shrink
# without review, and so may the domains.
APPROVED_EXCLUDED_COMMANDS = frozenset(
    {
        # git writes: a linked worktree's metadata is outside it and write-protected
        # (AER-21). git reads stay sandboxed, including `git stash list` and `git stash
        # show`, which accepts diff options such as --output (EP-00.1 review R-1).
        *(
            f"git {command} *"
            for command in (
                "add",
                "commit",
                "restore",
                "rm",
                "mv",
                "switch",
                "checkout",
                "branch",
                "merge",
                "merge-tree",
                "rebase",
                "cherry-pick",
                "revert",
                *(
                    f"stash {verb}"
                    for verb in (
                        "push",
                        "save",
                        "pop",
                        "apply",
                        "drop",
                        "clear",
                        "branch",
                        "store",
                        "create",
                    )
                ),
            )
        ),
        "git stash",
        "git stash -*",  # push with options, such as -u or -m
        "git fetch origin",
        # gh: network and the keychain. The allowed reads, and gh api, which asks.
        *(
            f"gh {command} *"
            for command in (
                "pr view",
                "pr list",
                "pr diff",
                "pr checks",
                "pr status",
                "issue view",
                "issue list",
                "run view",
                "run list",
                "repo view",
                "api",
            )
        ),
        "gh auth status",
        # orca: a Unix socket. Orchestration, read-only status and account listing, and
        # worktree removal, which asks. Not terminal, exec, browser, computer, automations,
        # plugin, bot or the rest (AER-25).
        "orca orchestration *",
        f"{ORCA_APP} orchestration *",
        *(
            f"orca {command} *"
            for command in (
                "status",
                "worktree ps",
                "worktree current",
                "worktree list",
                "worktree show",
                "worktree rm",
                "agent installed",
                "agent list",
                "skills get",
                "agent-context",
                "account list",
            )
        ),
        "docker compose *",  # Unix socket; asks (AER-04)
        "make up *",
        "make down *",
        "make services *",
        "make test",  # integration tests reach PostgreSQL and Redis on localhost
        "make check",
        "make e2e",  # a browser against the local stack
        # FM-01: exact, so a longer command stays in the sandbox
        *(f"make {target}" for target in ("app-refresh", "app-stop", "db-report")),
        *(
            f"make {target}"
            for target in ("migration-rehearsal", "bench-variants", "db-report-role")
        ),
        "claude auth status *",
        "claude -p *",  # asks: a nested session can override this policy (AER-24)
        "codex login status *",
        f"{CODEX_APP} login status *",
    }
)
APPROVED_DOMAINS = frozenset({"pypi.org", "files.pythonhosted.org", "registry.npmjs.org"})
# AER-22: sandboxed commands may not write these (permission ask rules bind only the Edit
# and Write tools; only Edit deny rules and these entries bind the sandbox).
REQUIRED_DENY_WRITE = frozenset(
    {
        "./AGENTS.md",
        "./CLAUDE.md",
        "./.claude",
        "./.github",
        "./orca.yaml",
        "./scripts/check_agent_config.py",
        "./scripts/read_only_bash_guard.py",
        "./scripts/git_option_guard.py",
        # FM-01
        "./Makefile",
        "./GNUmakefile",
        "./makefile",
        "./.env",
        "./compose.yaml",
        "./infrastructure/docker",
        "./scripts/stack",
    }
)
# Sandbox settings that widen it; a project must not set them.
SANDBOX_WIDENING = (
    ("filesystem", "allowWrite"),
    ("filesystem", "allowRead"),
    ("network", "allowUnixSockets"),
    ("network", "allowAllUnixSockets"),
    ("network", "allowLocalBinding"),
)
# Governance text that tooling which rewrites CLAUDE.md or AGENTS.md (Cartographer
# updates their codebase overview) must leave in place (AER-19).
WORKING_RULES_HEADING = "## Working rules"
WORKING_RULES_ANCHORS = (
    "`make check` before committing",
    "`make contracts`",
    "reviewed Alembic migration",
    "`docs/adr/`",
    "ADR-0012",
    "import-linter",
    "PM4Py is never a dependency",
)
AGENTS_MD_ANCHORS = (
    "reports findings, and does not edit the repository",
    "[CLAUDE.md](CLAUDE.md)",
)
ORCA_SETUP_FILES = ("orca.yaml", "orca.yml")

SHARED_BEGIN = "<!-- shared-agent-rules:begin -->"
SHARED_END = "<!-- shared-agent-rules:end -->"
MARKDOWN_LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
REPOSITORY_PATH = re.compile(
    r"`((?:\.claude|\.github|apps|datasets|docs|infrastructure|packages|scripts|tests)"
    r"/[^`\s*<>]+\.[a-z]+)`"
)
ADR_FILE = re.compile(r"^(\d{4})-[a-z0-9-]+\.md$")
# Documented but personal and git-ignored, so absent from most checkouts.
OPTIONAL_PATHS = frozenset({".claude/settings.local.json"})
FRONTMATTER_LINE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):\s*(.*)$")


def shown(path: Path) -> Path:
    """The path relative to the repository when it is inside it, for short messages."""
    return path.relative_to(REPOSITORY) if path.is_relative_to(REPOSITORY) else path


def check_settings(path: Path) -> Iterator[str]:
    """Bypass stays disabled, the policy's denies and asks stay, allows stay reviewed."""
    if not path.is_file():
        yield f"{shown(path)}: missing"
        return
    try:
        settings: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        yield f"{shown(path)}: invalid JSON ({error})"
        return
    permissions: dict[str, Any] = settings.get("permissions", {})
    if permissions.get("disableBypassPermissionsMode") != "disable":
        yield 'settings: permissions.disableBypassPermissionsMode must be "disable"'
    if settings.get("disableAllHooks"):
        yield "settings: disableAllHooks would switch off the read-only guard (AER-05)"
    if permissions.get("defaultMode") == "bypassPermissions":
        yield "settings: permissions.defaultMode must not be bypassPermissions"
    deny: set[str] = set(permissions.get("deny", []))
    ask: set[str] = set(permissions.get("ask", []))
    for rule in sorted(REQUIRED_DENY - deny):
        yield f"settings: required deny rule missing: {rule}"
    for rule in sorted(REQUIRED_ASK - ask):
        yield f"settings: required ask rule missing: {rule}"
    allow: list[str] = permissions.get("allow", [])
    for rule in allow:
        if rule.startswith(FORBIDDEN_ALLOW_PREFIXES) and rule not in COMPOSE_STATUS_ALLOW:
            yield f"settings: allow rule grants a human-only action: {rule}"
        elif rule not in APPROVED_ALLOW:
            yield f"settings: allow rule is not in the reviewed allow list: {rule}"
    excluded: list[str] = settings.get("sandbox", {}).get("excludedCommands", [])
    for rule in (*deny, *ask, *allow, *(f"Bash({command})" for command in excluded)):
        pattern = rule.partition("(")[2].removesuffix(")")
        if pattern.endswith(":*") and "*" in pattern[:-2]:
            # Claude Code reads a trailing ":*" as the legacy prefix form and then does not
            # expand the other "*": the rule never matches.
            yield f"settings: rule mixes * with a trailing :* and never matches: {rule}"
    if settings.get("hooks") != REQUIRED_HOOKS:
        yield (
            "settings: hooks must be exactly the git option guard "
            f"(PreToolUse, Bash, {GIT_GUARD_COMMAND!r}) (AER-21)"
        )
    yield from check_routine_commands(deny, ask, allow)


def bash_rule(rule: str) -> re.Pattern[str] | None:
    """A Bash permission rule as Claude Code matches it: `*` is any text, whole command."""
    if not rule.startswith("Bash(") or not rule.endswith(")"):
        return None
    body = rule[len("Bash(") : -1]
    # A `*` at the end with a space before it also matches the bare command:
    # `Bash(make up *)` matches `make up`. So an argument form cannot be denied or
    # asked without catching the command itself (FM-01 security audit, B1).
    bare = body.endswith(" *")
    parts = (body[:-2] if bare else body).split("*")
    tail = "( .*)?$" if bare else "$"
    return re.compile("^" + ".*".join(map(re.escape, parts)) + tail, re.DOTALL)


def check_routine_commands(deny: set[str], ask: set[str], allow: list[str]) -> Iterator[str]:
    """Routine commands stay allowed with no prompt (EP-00.1: commits prompted)."""
    compiled = {
        name: [(rule, bash_rule(rule)) for rule in sorted(rules)]
        for name, rules in (("deny", deny), ("ask", ask), ("allow", set(allow)))
    }
    for command in ROUTINE_COMMANDS:
        for kind in ("deny", "ask"):
            for rule, pattern in compiled[kind]:
                if pattern is not None and pattern.match(command):
                    yield f"settings: {kind} rule {rule} catches routine command {command!r}"
        if not any(p is not None and p.match(command) for _, p in compiled["allow"]):
            yield f"settings: no allow rule covers routine command {command!r}"
    gating = [p for kind in ("deny", "ask") for _, p in compiled[kind] if p is not None]
    for command in GATED_COMMANDS:
        if not any(pattern.match(command) for pattern in gating):
            yield f"settings: no ask or deny rule covers {command!r}"
    for command in STACK_SANDBOXED:
        if any(p is not None and p.match(command) for _, p in compiled["allow"]):
            yield f"settings: an allow rule covers {command!r}, which must stay sandboxed"


def check_billing_paths(paths: Sequence[Path]) -> Iterator[str]:
    """No project settings file routes usage to a billed API (ADR-0036)."""
    for path in paths:
        if not path.is_file():
            continue
        where = shown(path)
        try:
            settings: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            yield f"{where}: invalid JSON ({error})"
            continue
        for key in BILLING_KEYS:
            if key in settings:
                yield f"{where}: {key} configures a billed API path"
        method = settings.get("forceLoginMethod")
        if method is not None and method != "claudeai":
            yield f"{where}: forceLoginMethod must be claudeai (the subscription), not {method!r}"
        environment: dict[str, Any] = settings.get("env", {})
        for name in BILLING_ENV:
            if name in environment:
                yield f"{where}: env.{name} configures a billed API path"
        if path == SETTINGS_LOCAL and settings.get("disableAllHooks"):
            yield f"{where}: disableAllHooks would switch off the read-only guard (AER-05)"


def check_sandbox(path: Path) -> Iterator[str]:
    """The sandbox stays on, closed and unwidened; outside reads stay blocked (ADR-0034)."""
    if not path.is_file():
        return
    try:
        settings: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return  # reported by check_settings
    permissions: dict[str, Any] = settings.get("permissions", {})
    if permissions.get("blockReadsOutsideWorkingDirectories") is not True:
        yield "settings: permissions.blockReadsOutsideWorkingDirectories must be true"
    if permissions.get("additionalDirectories"):
        yield "settings: permissions.additionalDirectories widens the workspace"
    sandbox: dict[str, Any] = settings.get("sandbox", {})
    if sandbox.get("enabled") is not True:
        yield "settings: sandbox.enabled must be true"
    if sandbox.get("allowUnsandboxedCommands") is not False:
        yield "settings: sandbox.allowUnsandboxedCommands must be false"
    for flag in ("enableWeakerNestedSandbox", "ignoreViolations"):
        if sandbox.get(flag):
            yield f"settings: sandbox.{flag} weakens the sandbox"
    for command in sandbox.get("excludedCommands", []):
        if command not in APPROVED_EXCLUDED_COMMANDS:
            yield f"settings: sandbox.excludedCommands entry is not reviewed: {command}"
    network: dict[str, Any] = sandbox.get("network", {})
    for domain in network.get("allowedDomains", []):
        if domain not in APPROVED_DOMAINS:
            yield f"settings: sandbox.network.allowedDomains entry is not reviewed: {domain}"
    for section, key in SANDBOX_WIDENING:
        part: dict[str, Any] = sandbox.get(section, {})
        if part.get(key):
            yield f"settings: sandbox.{section}.{key} widens the sandbox"
    deny_write = set(sandbox.get("filesystem", {}).get("denyWrite", []))
    for entry in sorted(REQUIRED_DENY_WRITE - deny_write):
        yield f"settings: required sandbox.filesystem.denyWrite entry missing: {entry}"


def frontmatter_lines(path: Path) -> list[str] | None:
    """The lines between the leading ``---`` lines, or None."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None
    return lines[1 : lines.index("---", 1)]


def check_agents(agents_dir: Path) -> Iterator[str]:
    """The five roles exist and their frontmatter keeps the least-privilege shape."""
    found = {path.stem for path in agents_dir.glob("*.md")}
    for role in sorted(ROLES - found):
        yield f"{shown(agents_dir)}/{role}.md: missing"
    for path in sorted(agents_dir.glob("*.md")):
        where = shown(path)
        lines = frontmatter_lines(path)
        if lines is None:
            yield f"{where}: no frontmatter"
            continue
        fields = {
            match.group(1): match.group(2).strip()
            for match in map(FRONTMATTER_LINE.match, lines)
            if match
        }
        if fields.get("name") != path.stem:
            yield f"{where}: name must be {path.stem!r}"
        if not fields.get("description"):
            yield f"{where}: description is empty"
        tools = {tool.strip() for tool in fields.get("tools", "").split(",") if tool.strip()}
        if not tools:
            yield f"{where}: tools must be an explicit allowlist (omitting it grants all)"
        if path.stem in READ_ONLY_ROLES and tools & EDITING_TOOLS:
            yield f"{where}: read-only role has editing tools {sorted(tools & EDITING_TOOLS)}"
        if fields.get("permissionMode") == "bypassPermissions":
            yield f"{where}: permissionMode must not be bypassPermissions"
        if path.stem in READ_ONLY_ROLES and not guard_registered(lines):
            yield (
                f"{where}: read-only role must run Bash through {shown(GUARD)}, as the only "
                "hooks block, exactly as in check_agent_config.GUARD_HOOK_BLOCK (AER-05)"
            )


def guard_registered(lines: list[str]) -> bool:
    """The frontmatter's only `hooks:` key is the guard block, verbatim and complete: no
    other hook key, event, matcher or command can override, disable or move it."""
    keys = [index for index, line in enumerate(lines) if HOOKS_KEY.match(line)]
    nested = [index for index in keys if lines[index] != "hooks:"]
    top = [index for index in keys if lines[index] == "hooks:"]
    if len(top) != 1 or len(nested) != 1:  # the block's own nested "hooks:" line
        return False
    start = top[0]
    end = start + len(GUARD_HOOK_BLOCK)
    if tuple(lines[start:end]) != GUARD_HOOK_BLOCK:
        return False
    # Blank lines do not end a YAML mapping: the next non-blank line must be a top-level
    # key, or the block could gain properties such as `async: true` (re-verification).
    following = [line for line in lines[end:] if line.strip()]
    return not following or not following[0].startswith((" ", "\t", "-", "#"))


def check_guard() -> Iterator[str]:
    """Both hook scripts exist and pass their own tables of commands."""
    for guard in (GUARD, GIT_GUARD):
        if not guard.is_file():
            yield f"{shown(guard)}: missing"
            continue
        result = subprocess.run(  # noqa: S603  # fixed argv: this interpreter and the guard
            [sys.executable, "-I", str(guard), "--self-test"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0:
            detail = (result.stderr.strip().splitlines() or ["no output"])[0]
            yield f"{shown(guard)}: self-test failed: {detail}"


def shared_rules(path: Path) -> str | None:
    """The text between the shared-rules markers, or None when they are missing."""
    text = path.read_text(encoding="utf-8")
    start, end = text.find(SHARED_BEGIN), text.find(SHARED_END)
    if start == -1 or end < start:
        return None
    return text[start + len(SHARED_BEGIN) : end]


def check_shared_rules() -> Iterator[str]:
    """Claude Code and Codex read the same rules, byte for byte."""
    rules, agents = shared_rules(RULES), shared_rules(AGENTS_MD)
    if rules is None:
        yield f"{RULES.relative_to(REPOSITORY)}: shared-agent-rules markers missing"
    if agents is None:
        yield f"{AGENTS_MD.relative_to(REPOSITORY)}: shared-agent-rules markers missing"
    if rules is not None and agents is not None and rules != agents:
        yield "shared agent rules differ between .claude/rules/ai-engineering.md and AGENTS.md"


def section(text: str, heading: str) -> str | None:
    """The text under a level-2 heading, up to the next one, or None if absent."""
    match = re.search(rf"^{re.escape(heading)}\s*$", text, re.MULTILINE)
    if match is None:
        return None
    following = re.search(r"^## ", text[match.end() :], re.MULTILINE)
    return text[match.end() : match.end() + following.start() if following else len(text)]


def check_governance_text() -> Iterator[str]:
    """Governance text survives tooling that rewrites CLAUDE.md or AGENTS.md (AER-19)."""
    rules = section(CLAUDE_MD.read_text(encoding="utf-8"), WORKING_RULES_HEADING)
    if rules is None:
        yield f"CLAUDE.md: the '{WORKING_RULES_HEADING}' section is missing"
    else:
        for anchor in WORKING_RULES_ANCHORS:
            if anchor not in rules:
                yield f"CLAUDE.md: working rules no longer mention {anchor}"
    agents = AGENTS_MD.read_text(encoding="utf-8")
    for anchor in AGENTS_MD_ANCHORS:
        if anchor not in agents:
            yield f"AGENTS.md: governance text missing: {anchor}"
    for name in ORCA_SETUP_FILES:
        if (REPOSITORY / name).exists():
            yield (
                f"{name}: Orca runs its setup scripts outside the sandbox when it creates "
                "worktrees; adding one needs a reviewed change to ADR-0034 and this check"
            )


def configuration_documents() -> list[Path]:
    """The files that make up the agent configuration and its documentation."""
    return sorted(
        [
            AGENTS_MD,
            *(REPOSITORY / ".claude").rglob("*.md"),
            *KNOWLEDGE_DIR.rglob("*.md"),
            *(path for path in ADR_DIR.glob("003[3-6]-*.md")),
        ]
    )


def check_references() -> Iterator[str]:
    """Relative links and backticked repository paths resolve to existing files."""
    for document in configuration_documents():
        text = document.read_text(encoding="utf-8")
        where = document.relative_to(REPOSITORY)
        for target in MARKDOWN_LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = (document.parent / target.split("#", 1)[0]).resolve()
            if not path.exists():
                yield f"{where}: broken link {target}"
        for target in REPOSITORY_PATH.findall(text):
            if target not in OPTIONAL_PATHS and not (REPOSITORY / target).exists():
                yield f"{where}: missing path `{target}`"


def check_adrs() -> Iterator[str]:
    """ADR numbers are unique and each record states its status."""
    seen: dict[str, str] = {}
    for path in sorted(ADR_DIR.glob("*.md")):
        match = ADR_FILE.match(path.name)
        if not match:
            continue
        number = match.group(1)
        if number in seen:
            yield f"docs/adr: ADR-{number} is used twice: {seen[number]} and {path.name}"
        seen[number] = path.name
        if not re.search(r"^- Status: \S", path.read_text(encoding="utf-8"), re.MULTILINE):
            yield f"docs/adr/{path.name}: no '- Status:' line"


# FM-01: six stack commands with fixed recipes. Three run without a prompt, so what they
# run is pinned here: the recipe line, the one place that calls Compose, and its pinned
# project and file. Their inputs (Makefile, Compose file, Dockerfiles, scripts/stack) ask
# before an edit and cannot be written from the sandbox.
STACK_AUTO = ("app-refresh", "app-stop", "db-report")
STACK_ASKED = ("migration-rehearsal", "bench-variants", "db-report-role")
STACK_DIR = REPOSITORY / "scripts" / "stack"
STACK_COMPOSE = 'dc() {\n    docker compose -p pulse -f compose.yaml "$@"\n}'
STACK_FORBIDDEN = ("--volumes", "docker volume", "docker system")
# The Compose subcommands a script may use through `dc`. Nothing else: no `down`, no `rm`.
STACK_SUBCOMMANDS = {
    "lib.sh": {"ps", "exec", "run"},
    "app-refresh.sh": {"build", "up"},
    "app-stop.sh": {"stop"},
    "db-report.sh": {"exec"},
    "db-report-role.sh": {"exec"},
    "migration-rehearsal.sh": {"build", "exec", "run"},
    "bench-variants.sh": {"build", "run"},
    "validate.sh": {"ps", "exec", "run"},
}
# How the two schema versions are read. Reading the head must not be able to change the
# database: `alembic upgrade head; alembic heads` would migrate it (FM-01 recheck, N1).
STACK_READS = (
    "dc run --rm --no-deps -T api alembic heads </dev/null",
    '\'psql -X -At -U "$REPORT_ROLE" -d "$POSTGRES_DB" '
    '-c "select version_num from alembic_version"\'',
    "dc up -d --no-deps --wait $APP_SERVICES",
    "dc stop $APP_SERVICES",
)
# A fixed command with anything before or after it matches no allow rule and no exact
# exclusion, so it stays in the sandbox, where it cannot reach Docker. It cannot be denied:
# `Bash(make app-refresh *)` would refuse `make app-refresh` too.
STACK_SANDBOXED = (
    "make app-refresh APP_SERVICES=migrate",
    "make app-refresh up",
    "make app-stop SHELL=/tmp/x",
    "make db-report -f other.mk",
    "make -f other.mk app-refresh",
    "make SHELL=/tmp/x db-report",
    "make -C elsewhere app-stop",
)
# Without this rule make may rebuild the Makefile from another file by an implicit rule
# (`%: %.sh`), outside the sandbox (FM-01 security audit, M1).
MAKEFILE_SELF_RULE = "Makefile: ;"


def check_stack_commands() -> Iterator[str]:
    """The fixed recipes stay fixed, and nothing can stand in for the Makefile (FM-01)."""
    for name in ("GNUmakefile", "makefile"):
        other = REPOSITORY / name
        if other.exists() and not other.samefile(REPOSITORY / "Makefile"):
            yield f"{name}: make would read it instead of the reviewed Makefile"
    makefile = (REPOSITORY / "Makefile").read_text(encoding="utf-8").splitlines()
    if any(line.strip().startswith(("include", "-include", "sinclude")) for line in makefile):
        yield "Makefile: includes another file"
    names = {*STACK_AUTO, *STACK_ASKED}
    for line in makefile:
        head = line.split("#")[0]
        if line[:1] not in ("\t", "#", ".") and ":" in head and "=" not in head:
            targets = head.split(":")[0].split()
            if len(targets) > 1 and names & set(targets):
                yield f"Makefile: a rule with several targets names a stack command: {head.strip()}"
    if MAKEFILE_SELF_RULE not in makefile:
        yield "Makefile: the rule that stops make from rebuilding it is missing"
    if any(line.startswith(("MAKEFILES", "SHELL", ".SHELLFLAGS")) for line in makefile):
        yield "Makefile: sets the shell or reads other makefiles"
    for target in (*STACK_AUTO, *STACK_ASKED):
        starts = [i for i, line in enumerate(makefile) if line.startswith(f"{target}:")]
        if len(starts) != 1:
            yield f"Makefile: expected exactly one target {target}"
            continue
        header = makefile[starts[0]].split("##")[0]
        if header.strip() != f"{target}:":
            yield f"Makefile: target {target} has prerequisites"
        recipe = []
        for line in makefile[starts[0] + 1 :]:
            if not line.startswith("\t"):
                break
            recipe.append(line)
        if recipe != [f"\t@sh scripts/stack/{target}.sh"]:
            yield f"Makefile: the recipe of {target} is not the reviewed one"
        if not (STACK_DIR / f"{target}.sh").is_file():
            yield f"scripts/stack/{target}.sh is missing"
    yield from check_stack_scripts()


def check_stack_scripts() -> Iterator[str]:
    """What the scripts behind the fixed recipes may call (FM-01)."""
    library = STACK_DIR / "lib.sh"
    if not library.is_file() or STACK_COMPOSE not in library.read_text(encoding="utf-8"):
        yield "scripts/stack/lib.sh: Compose is not pinned to project pulse and compose.yaml"
    for script in sorted(path for path in STACK_DIR.rglob("*") if path.is_file()):
        where = shown(script)
        if script.suffix not in (".sh", ".sql", ".py"):
            yield f"{where}: unexpected file beside the stack commands"
            continue
        lines = script.read_text(encoding="utf-8").splitlines()
        # Code only: a comment may name what the script must not do.
        code = "\n".join(line for line in lines if not line.lstrip().startswith(("#", "--")))
        if code.count("docker compose") > (1 if script == library else 0):
            yield f"{where}: calls docker compose outside the pinned dc function"
        for word in STACK_FORBIDDEN:
            if word in code:
                yield f"{where}: contains {word!r}"
        if script.suffix == ".sh":
            used = set(re.findall(r"\bdc ([a-z-]+)", code))
            extra = used - STACK_SUBCOMMANDS.get(script.name, set())
            if extra:
                yield f"{where}: Compose subcommands that are not reviewed: {sorted(extra)}"
    # Code only here too: a reviewed call kept as a comment must not count as present.
    fixed = "\n".join(
        line
        for name in ("lib.sh", "app-refresh.sh", "app-stop.sh")
        if (STACK_DIR / name).is_file()
        for line in (STACK_DIR / name).read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    for wanted in STACK_READS:
        if fixed.count(wanted) != 1:
            yield f"scripts/stack: the reviewed call is missing or repeated: {wanted}"
    if re.search(r"\balembic\s+(?!heads\b)", fixed):
        yield "scripts/stack: a fixed command runs alembic for more than reading the head"
    for script in sorted(path for path in STACK_DIR.rglob("*") if path.is_file()):
        if script.suffix not in (".sh", ".sql", ".py"):
            continue  # reported above, and it may not be text
        where = shown(script)
        code = "\n".join(
            line
            for line in script.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith(("#", "--"))
        )
        if script.name in ("app-refresh.sh", "app-stop.sh") and "migrate" in code:
            yield f"{where}: names the migrate service"
        if script.suffix == ".sh" and script.name != "migration-rehearsal.sh" and "dropdb" in code:
            yield f"{where}: removes a database"
        if script != library and re.search(
            r"^\s*(?:readonly\s+|export\s+)?(?:APP_SERVICES|REPORT_ROLE)=", code, re.MULTILINE
        ):
            yield f"{where}: changes the services or the role that lib.sh fixes"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--settings",
        type=Path,
        help="check this settings file instead of .claude/settings.json (for fault injection)",
    )
    parser.add_argument(
        "--agents-dir",
        type=Path,
        help="check the role files in this directory instead of .claude/agents (faults)",
    )
    arguments = parser.parse_args(argv)
    settings: Path = arguments.settings or SETTINGS
    billed = (settings,) if arguments.settings else (SETTINGS, SETTINGS_LOCAL)
    problems = [
        *check_settings(settings),
        *check_billing_paths(billed),
        *check_sandbox(settings),
        *check_agents(arguments.agents_dir or AGENTS_DIR),
        *check_guard(),
        *check_shared_rules(),
        *check_governance_text(),
        *check_references(),
        *check_adrs(),
        *check_stack_commands(),
    ]
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        print(f"Agent configuration: {len(problems)} problem(s).", file=sys.stderr)
        return 1
    print("Agent configuration: consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
