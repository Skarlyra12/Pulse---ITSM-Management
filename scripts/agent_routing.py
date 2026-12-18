"""Adaptive agent routing (EP-02/03): which roles a task needs, from its spec.

Tiers, lowest to highest; a task takes the highest tier any rule gives it:

* low: Engineer. Documentation, tests or experiments that no architecture decision governs.
* medium: Engineer + independent Reviewer. Product code in one module, or any task
  governed by architecture decisions (EP-01: the review found every defect).
* high: Architect + Engineer + Reviewer. Several product modules, a new or changed ADR or
  architecture document, or `Complexity: high`.
* critical: high, plus the Security Auditor for security-sensitive paths and the QA
  Engineer for migrations, contracts or dependencies, or `Critical: yes`.

The Reviewer is the Claude `independent-reviewer`, run as a guarded subagent or an
isolated worker. Codex is not used autonomously until S-07 is resolved; the decision
says when a Codex review would be due under ADR-0036. Each role gets a retrieval pack for
its stage (`scripts/engineering_rag.py pack`). See docs/engineering/ai-engineering/routing.md.

    python3 -I scripts/agent_routing.py TASK.md        # -> JSON
    python3 -I scripts/agent_routing.py --self-test
"""

from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

TIERS = ("low", "medium", "high", "critical")
ROLES = {
    "low": ["engineer"],
    "medium": ["engineer", "independent-reviewer"],
    "high": ["architect", "engineer", "independent-reviewer"],
    "critical": ["architect", "engineer", "independent-reviewer"],
}
STAGES = {
    "architect": "plan",
    "engineer": "implement",
    "independent-reviewer": "review",
    "qa-engineer": "review",
    "security-auditor": "review",
}
# Paths whose change is security-sensitive (the agent policy, CI, containers, secrets).
SECURITY_PATHS = (
    ".claude/",
    "AGENTS.md",
    "CLAUDE.md",
    ".github/",
    "orca.yaml",
    "scripts/check_agent_config.py",
    "scripts/read_only_bash_guard.py",
    "scripts/git_option_guard.py",
    "docs/security/",
    "infrastructure/",
    "compose.yaml",
    "Dockerfile",
)
# Paths whose change needs QA: data model, public contract, dependencies.
QA_PATHS = (
    "apps/api/src/pulse/migrations/",
    "packages/contracts/",
    "uv.lock",
    "package-lock.json",
    "pyproject.toml",
    "package.json",
)
ARCHITECTURE_PATHS = ("docs/adr/", "docs/architecture/")
PRODUCT_PREFIXES = ("apps/", "packages/", "infrastructure/")
MODULE = re.compile(r"^apps/api/src/pulse/modules/([a-z_]+)/")
GOVERNED = re.compile(r"\bADR-\d{4}\b|architecture decision|architectural decision", re.I)
FIELD = re.compile(r"^(Complexity|Critical)\s*:\s*(\S+)", re.I | re.M)
BACKTICK_PATH = re.compile(r"`([^`\s]+)`")


@dataclass
class Route:
    tier: str
    roles: list[str]
    reviewer: str
    retrieval: dict[str, str]
    reasons: list[str] = field(default_factory=list)
    codex: str = ""


def may_edit(spec: str) -> list[str]:
    """The backticked paths under the spec's `## May edit` heading."""
    match = re.search(r"^##\s*May edit\s*$(.*?)(?=^##\s|\Z)", spec, re.M | re.S | re.I)
    return BACKTICK_PATH.findall(match.group(1)) if match else []


def area(path: str) -> str | None:
    """The product area a path belongs to: an API module, the web app, contracts, ..."""
    module = MODULE.match(path)
    if module:
        return f"api:{module.group(1)}"
    for prefix, name in (
        ("apps/web/", "web"),
        ("packages/contracts/", "contracts"),
        ("apps/api/", "api:platform"),
        ("infrastructure/", "infrastructure"),
    ):
        if path.startswith(prefix):
            return name
    return None


def route(spec: str) -> Route:
    paths = may_edit(spec)
    fields = {key.lower(): value.lower() for key, value in FIELD.findall(spec)}
    tier, reasons = 0, []

    def raise_to(level: str, reason: str) -> None:
        nonlocal tier
        tier = max(tier, TIERS.index(level))
        reasons.append(f"{level}: {reason}")

    if not paths:
        raise_to("medium", "the spec lists no May edit paths, so its scope cannot be judged")
    areas = sorted({a for a in map(area, paths) if a})
    if areas:
        raise_to("medium", f"product code in {', '.join(areas)}")
    if len(areas) > 1:
        raise_to("high", f"{len(areas)} product areas")
    if GOVERNED.search(spec):
        raise_to("medium", "governed by architecture decisions")
    if any(p.startswith(ARCHITECTURE_PATHS) for p in paths):
        raise_to("high", "changes an ADR or an architecture document")
    if fields.get("complexity") in TIERS:
        raise_to(fields["complexity"], "declared in the spec")
    security = [p for p in paths if p.startswith(SECURITY_PATHS) or p.endswith(SECURITY_PATHS)]
    qa = [p for p in paths if p.startswith(QA_PATHS) or p.endswith(QA_PATHS)]
    if security:
        raise_to("critical", f"security-sensitive paths: {', '.join(security)}")
    if qa:
        raise_to("critical", f"migration, contract or dependency: {', '.join(qa)}")
    if fields.get("critical") in ("yes", "true"):
        raise_to("critical", "declared critical in the spec")
    if not reasons or tier == 0:
        reasons.append("low: documentation, tests or experiments that no decision governs")
    level = TIERS[tier]
    roles = list(ROLES[level])
    if level == "critical":
        if security or fields.get("critical") in ("yes", "true"):
            roles.append("security-auditor")
        if qa or fields.get("critical") in ("yes", "true"):
            roles.append("qa-engineer")
    codex = (
        "due under ADR-0036 (architecture or security); not autonomous until S-07 is resolved: "
        "the owner decides"
        if level in ("high", "critical")
        else "not needed"
    )
    return Route(
        tier=level,
        roles=roles,
        reviewer="Claude independent-reviewer (guarded subagent or isolated worker)"
        if "independent-reviewer" in roles
        else "none",
        retrieval={role: STAGES[role] for role in roles},
        reasons=reasons,
        codex=codex,
    )


def spec(may: list[str], extra: str = "") -> str:
    paths = "\n".join(f"- `{p}`" for p in may)
    return f"Task\n\n## Goal\nDo it. {extra}\n\n## May edit\n{paths}\n\n## Constraints\nNone.\n"


SELF_TEST = (
    (spec(["README.md"]), "low", ["engineer"]),
    (spec(["experiments/ep03/quality.py"]), "low", ["engineer"]),
    (
        spec(["experiments/ep03/quality.py"], "Follow the architecture decisions."),
        "medium",
        ["engineer", "independent-reviewer"],
    ),
    (
        spec(["apps/api/src/pulse/modules/discovery/engine.py"]),
        "medium",
        ["engineer", "independent-reviewer"],
    ),
    (
        spec(["apps/api/src/pulse/modules/discovery/engine.py", "apps/web/src/lib/explorer.ts"]),
        "high",
        ["architect", "engineer", "independent-reviewer"],
    ),
    (spec(["docs/adr/0040-new.md"]), "high", ["architect", "engineer", "independent-reviewer"]),
    (
        spec(["apps/api/src/pulse/migrations/versions/x.py"]),
        "critical",
        ["architect", "engineer", "independent-reviewer", "qa-engineer"],
    ),
    (
        spec([".claude/settings.json"]),
        "critical",
        ["architect", "engineer", "independent-reviewer", "security-auditor"],
    ),
    (
        spec(["docs/x.md"], "\nComplexity: high"),
        "high",
        ["architect", "engineer", "independent-reviewer"],
    ),
    (
        spec(["docs/x.md"], "\nCritical: yes"),
        "critical",
        ["architect", "engineer", "independent-reviewer", "security-auditor", "qa-engineer"],
    ),
    ("A spec without a May edit section.", "medium", ["engineer", "independent-reviewer"]),
)


def self_test() -> int:
    failures = []
    for text, tier, roles in SELF_TEST:
        got = route(text)
        if (got.tier, got.roles) != (tier, roles):
            failures.append(
                f"{text.splitlines()[-4][:60]!r}: got {got.tier} {got.roles}, want {tier} {roles}"
            )
    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"agent_routing self-test: {len(SELF_TEST) - len(failures)}/{len(SELF_TEST)}")
    return 1 if failures else 0


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps(asdict(route(Path(sys.argv[1]).read_text(encoding="utf-8"))), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
