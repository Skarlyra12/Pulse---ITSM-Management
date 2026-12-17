"""Checks the multi-agent engineering configuration for drift (ADR-0033 to ADR-0035).

* ``.claude/settings.json``: bypass mode stays disabled, the required deny rules are
  present, and no allow rule grants an action reserved for the human.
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

# Deny rules that must stay (ADR-0034); each one maps to a risk in the risk register.
REQUIRED_DENY = (
    "Bash(gh pr merge *)",  # AER-01
    "Bash(git push --force *)",  # AER-01
    "Bash(git push --force-with-lease *)",  # AER-01
    "Bash(git push -f *)",  # AER-01
    "Bash(docker compose down -v *)",  # AER-04
    "Bash(docker compose down --volumes *)",  # AER-04
    "Read(.env)",  # AER-08
)
# No allow rule may start with one of these: they are human actions (ADR-0034).
FORBIDDEN_ALLOW_PREFIXES = (
    "Bash(git push",
    "Bash(gh pr merge",
    "Bash(gh pr create",
    "Bash(gh api",
    "Bash(docker compose",
    "Bash(make up",
    "Bash(make down",
    "Bash(orca orchestration gate-resolve",
    "Bash(orca orchestration reset",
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
    """Bypass stays disabled, required denies stay, and nothing reserved is allowed."""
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
    deny: list[str] = permissions.get("deny", [])
    for rule in REQUIRED_DENY:
        if rule not in deny:
            yield f"settings: required deny rule missing: {rule}"
    for rule in permissions.get("allow", []):
        if rule.startswith(FORBIDDEN_ALLOW_PREFIXES):
            yield f"settings: allow rule grants a human-only action: {rule}"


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
            *(path for path in ADR_DIR.glob("003[3-5]-*.md")),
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
