"""Checks the multi-agent engineering configuration for drift (ADR-0033 to ADR-0036).

* ``.claude/settings.json`` against the reviewed permission policy below: bypass mode
  stays disabled; every policy deny and ask rule is present (the file may add more, never
  drop one); every allow rule is in the reviewed allow list, and none grants an action
  reserved for the human. Widening a permission therefore takes a change to both files,
  which a review cannot miss.
* Subscriptions only (ADR-0036): neither ``.claude/settings.json`` nor, when present,
  ``.claude/settings.local.json`` configures a billed API path (an API key helper, cloud
  credential helpers, API keys or third-party providers in ``env``, or a login method
  other than ``claudeai``).
* ``.claude/agents/*.md``: the five roles exist, each with a name matching its file, a
  description and an explicit tool allowlist; read-only roles have no editing tool; no
  role asks for bypass mode.
* The shared agent rules are identical in ``.claude/rules/ai-engineering.md`` and
  ``AGENTS.md``, so Claude Code and Codex follow the same rules.
* Every relative link, and every backticked repository path, in the agent configuration
  and its documentation points to a file that exists.
* ADR numbers are unique and every record has a ``- Status:`` line, which catches the
  duplicate numbers that parallel branches produce.

Uses the standard library only. Usage (from the repository root, after ``make setup``):

    uv run --project apps/api python scripts/check_agent_config.py
"""

import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

REPOSITORY = Path(__file__).resolve().parents[1]
SETTINGS = REPOSITORY / ".claude" / "settings.json"
SETTINGS_LOCAL = REPOSITORY / ".claude" / "settings.local.json"
AGENTS_DIR = REPOSITORY / ".claude" / "agents"
RULES = REPOSITORY / ".claude" / "rules" / "ai-engineering.md"
AGENTS_MD = REPOSITORY / "AGENTS.md"
KNOWLEDGE_DIR = REPOSITORY / "docs" / "engineering" / "ai-engineering"
ADR_DIR = REPOSITORY / "docs" / "adr"

ROLES = frozenset(
    {"architect", "engineer", "qa-engineer", "security-auditor", "independent-reviewer"}
)
READ_ONLY_ROLES = frozenset({"security-auditor", "independent-reviewer"})
EDITING_TOOLS = frozenset({"Edit", "Write", "NotebookEdit"})

# The reviewed permission policy (ADR-0034). Risk IDs refer to the risk register.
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
    "Edit(/.claude/settings.json)",
    "Edit(/.claude/settings.local.json)",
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
        "Bash(git push --force *)",  # AER-01
        "Bash(git push --force-with-lease *)",  # AER-01
        "Bash(git push -f *)",  # AER-01
        "Bash(docker compose down -v *)",  # AER-04
        "Bash(docker compose down --volumes *)",  # AER-04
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
    }
)
_GATED_ORCA = (  # AER-18, and mail that makes a bot act outside the repository
    "orchestration gate-resolve *",
    "orchestration reset *",
    "orchestration send *bot:*",
    "orchestration send *--on*",
)
REQUIRED_ASK = frozenset(
    {
        *(  # AER-01: anything that leaves the machine; history and refs; AER-11: stash
            f"Bash(git {command})"
            for command in (
                "push *",
                "reset --hard *",
                "clean *",
                "branch -D *",
                "branch -d *",
                "branch -f *",
                "branch --force *",
                "update-ref *",
                "stash *",
                "worktree remove *",
                "worktree prune *",
            )
        ),
        *(  # Variants of allowed read commands that write files or run programs
            f"Bash(git {command} *{option}*)"
            for command in ("diff", "log", "show")
            for option in ("--output", "--ext-diff")
        ),
        "Bash(rm -rf *)",
        "Bash(gh *)",  # AER-01: every GitHub CLI call, reads included
        "Bash(make up *)",  # AER-04
        "Bash(make down *)",  # AER-04
        "Bash(make services *)",  # AER-04
        "Bash(docker compose *)",  # AER-04
        "Bash(orca worktree rm *)",  # AER-18
        "Bash(orca orchestration worker-stop *)",
        "Bash(orca orchestration worker-abandon *)",
        *(f"Bash({cli} {command})" for cli in ("orca", ORCA_APP) for command in _GATED_ORCA),
        *_AUTH_CHANGES,
    }
)
_ORCA_READS = (
    "worktree ps *",
    "worktree current *",
    "worktree list *",
    "skills get *",
    "agent-context *",
    "orchestration inbox *",
    "orchestration task-list *",
    "orchestration gate-list *",
    "orchestration run-show *",
    "orchestration dispatch-show *",
    "orchestration worker-show *",
    "orchestration worker-read *",
    "orchestration worker-list *",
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
            )
        ),
        *(
            f"Bash(make {target})"
            for target in (
                "help",
                "lint",
                "typecheck",
                "test-unit",
                "test-web",
                "test",
                "check",
                "contracts-check",
                "notices-check",
                "agents-check",
            )
        ),
        *(f"Bash(orca {command})" for command in (*_ORCA_READS, *_ORCA_WORKER_REPORTS)),
        *(f"Bash({ORCA_APP} {command})" for command in _ORCA_WORKER_REPORTS),
        *_AUTH_STATUS,
    }
)
# A second line of defence: no allow rule may start with one of these, even if someone
# adds it to APPROVED_ALLOW as well.
FORBIDDEN_ALLOW_PREFIXES = (
    "Bash(*",
    "Bash(git push",
    "Bash(git stash",
    "Bash(git update-ref",
    "Bash(git worktree remove",
    "Bash(gh",
    "Bash(docker",
    "Bash(make up",
    "Bash(make down",
    "Bash(make services",
    "Bash(rm",
    "Bash(orca orchestration gate-resolve",
    "Bash(orca orchestration reset",
    "Bash(orca account add",
    "Bash(orca account select",
    "Bash(orca account rm",
    "Bash(claude auth login",
    "Bash(claude auth logout",
    "Bash(claude setup-token",
    "Bash(claude gateway",
    *(
        f"Bash({cli} {command}"
        for cli in ("codex", CODEX_APP)
        for command in ("login -", "login)", "logout")
    ),
)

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


def check_settings() -> Iterator[str]:
    """Bypass stays disabled, the policy's denies and asks stay, allows stay reviewed."""
    if not SETTINGS.is_file():
        yield f"{SETTINGS.relative_to(REPOSITORY)}: missing"
        return
    try:
        settings: dict[str, Any] = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        yield f"{SETTINGS.relative_to(REPOSITORY)}: invalid JSON ({error})"
        return
    permissions: dict[str, Any] = settings.get("permissions", {})
    if permissions.get("disableBypassPermissionsMode") != "disable":
        yield 'settings: permissions.disableBypassPermissionsMode must be "disable"'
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
        if rule.startswith(FORBIDDEN_ALLOW_PREFIXES):
            yield f"settings: allow rule grants a human-only action: {rule}"
        elif rule not in APPROVED_ALLOW:
            yield f"settings: allow rule is not in the reviewed allow list: {rule}"


def check_billing_paths() -> Iterator[str]:
    """No project settings file routes usage to a billed API (ADR-0036)."""
    for path in (SETTINGS, SETTINGS_LOCAL):
        if not path.is_file():
            continue
        where = path.relative_to(REPOSITORY)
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


def read_frontmatter(path: Path) -> dict[str, str] | None:
    """The flat ``key: value`` pairs between the leading ``---`` lines, or None."""
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None
    fields: dict[str, str] = {}
    for line in lines[1 : lines.index("---", 1)]:
        match = FRONTMATTER_LINE.match(line)
        if match:
            fields[match.group(1)] = match.group(2).strip()
    return fields


def check_agents() -> Iterator[str]:
    """The five roles exist and their frontmatter keeps the least-privilege shape."""
    found = {path.stem for path in AGENTS_DIR.glob("*.md")}
    for role in sorted(ROLES - found):
        yield f".claude/agents/{role}.md: missing"
    for path in sorted(AGENTS_DIR.glob("*.md")):
        where = path.relative_to(REPOSITORY)
        fields = read_frontmatter(path)
        if fields is None:
            yield f"{where}: no frontmatter"
            continue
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


def main() -> int:
    problems = [
        *check_settings(),
        *check_billing_paths(),
        *check_agents(),
        *check_shared_rules(),
        *check_references(),
        *check_adrs(),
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
