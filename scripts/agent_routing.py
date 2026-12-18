"""Adaptive agent routing (EP-02/03, EP-03.1): which roles and skills a task needs.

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
its stage (`scripts/engineering_rag.py pack`). User-level skills are assigned where they
apply: Unslop (`unslop:unslop`) to UI, frontend and visual-design work in the web app, never
to backend work. See docs/engineering/ai-engineering/routing.md.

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
ADR_ID = re.compile(r"\bADR-\d{4}\b")
# Unslop (heydamir/unslop, CC-BY-4.0, user-level plugin): files that render the web UI, and
# wording that asks for visual design. Tests, the API proxy and pure logic are not UI.
UI_FILE = re.compile(r"^apps/web/src/(?!app/api/).*\.(tsx|jsx|css)$")
UI_WORDS = re.compile(
    r"\b(UI|UX|visual|styling|restyle|redesign|polish|look and feel|typography|spacing"
    r"|colou?r palette|unslop)\b",
    re.I,
)
UNSLOP = "unslop:unslop"
UNSLOP_RULES = (
    "checkpoint: the Engineer writes Unslop's audit and five-line direction and stops for the "
    "owner before editing (Unslop step 4), unless the spec carries an approved direction",
    "no generated images and no sample or plausible data in the UI (CLAUDE.md: no fake data)",
    "keep the accessibility checks (axe in make e2e, RB-9) and the existing tests green",
    "Unslop's snapshot and story scripts need Playwright, Chrome and ffmpeg: not used unless "
    "the owner asks",
)
STRUCTURE = re.compile(r"^apps/api/src/pulse/modules/[a-z_]+/__init__\.py$|^apps/web/src/app/")


@dataclass
class Route:
    tier: str
    roles: list[str]
    reviewer: str
    retrieval: dict[str, str]
    reasons: list[str] = field(default_factory=list)
    codex: str = ""
    governed_by: list[str] = field(default_factory=list)
    skills: dict[str, list[str]] = field(default_factory=dict)
    rules: list[str] = field(default_factory=list)
    followups: list[str] = field(default_factory=list)
    verification: str = ""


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


def ui_work(spec: str, paths: list[str]) -> tuple[bool, str]:
    """Whether Unslop applies, and why: UI files in the web app, or visual-design wording
    in a task that touches the web app. Backend-only work never qualifies."""
    ui = [p for p in paths if UI_FILE.match(p) and ".test." not in p]
    if ui:
        return True, f"UI files: {', '.join(ui)}"
    words = UI_WORDS.search(spec)
    if words and any(p.startswith("apps/web/") for p in paths):
        return True, f"visual-design work in the web app ({words.group(0)!r})"
    if words:
        return False, f"{words.group(0)!r} in the spec, but no web-app path: not applied"
    return False, ""


def assignments(
    spec: str, paths: list[str], roles: list[str], areas: list[str], reasons: list[str]
) -> tuple[list[str], dict[str, list[str]], list[str], list[str]]:
    """Named ADRs, skills per role, the rules that come with them, and follow-ups."""
    governed_by = sorted(set(ADR_ID.findall(spec)))
    skills: dict[str, list[str]] = {}
    rules: list[str] = []
    followups: list[str] = []
    if GOVERNED.search(spec) and not governed_by:
        followups.append(
            "name the governing ADRs in the spec (Governed by: ADR-NNNN) after reading the "
            "plan-stage pack; the pack only boosts and reserves slots for named ADRs"
        )
    unslop, why = ui_work(spec, paths)
    if why:
        reasons.append(f"Unslop: {why}")
    if unslop:
        skills["engineer"] = [UNSLOP]
        if "independent-reviewer" in roles:
            skills["independent-reviewer"] = [f"{UNSLOP} checklist only (read-only review)"]
        rules.extend(UNSLOP_RULES)
    if any(STRUCTURE.match(p) for p in paths) or len(areas) > 1:
        followups.append(
            "after merge: engineering_rag.py map-status; if stale, the owner runs a "
            "Cartographer update (it also edits CLAUDE.md, a protected file)"
        )
    return governed_by, skills, rules, followups


def verification(roles: list[str]) -> str:
    """Who runs the tests (EP-05): never the read-only reviewer."""
    runner = "the qa-engineer" if "qa-engineer" in roles else "the coordinator"
    review = (
        "; the reviewer checks those results and runs nothing"
        if "independent-reviewer" in roles
        else ""
    )
    return f"{runner} runs the gates on the commit under review and records the results{review}"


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
    governed_by, skills, rules, followups = assignments(spec, paths, roles, areas, reasons)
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
        governed_by=governed_by,
        skills=skills,
        rules=rules,
        followups=followups,
        verification=verification(roles),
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
# (spec, whether the Engineer gets Unslop)
SKILL_TEST = (
    (spec(["apps/web/src/components/explorer/FilterBar.tsx"]), True),
    (spec(["apps/web/src/components/explorer/explorer.module.css"]), True),
    (spec(["apps/web/src/app/import/ImportFlow.tsx"]), True),
    (spec(["apps/web/src/lib/explorer.ts"], "Restyle the filter bar."), True),
    (spec(["apps/web/src/lib/layout.ts"]), False),
    (spec(["apps/web/src/components/explorer/Explorer.test.tsx"]), False),
    (spec(["apps/web/src/app/api/v1/[...path]/route.ts"]), False),
    (spec(["apps/api/src/pulse/modules/discovery/engine.py"], "Polish the UI copy."), False),
    (spec(["experiments/ep03/quality.py"]), False),
)


def self_test() -> int:
    failures = []
    for text, tier, roles in SELF_TEST:
        got = route(text)
        if (got.tier, got.roles) != (tier, roles):
            failures.append(
                f"{text.splitlines()[-4][:60]!r}: got {got.tier} {got.roles}, want {tier} {roles}"
            )
    for text, unslop in SKILL_TEST:
        got = route(text)
        if (UNSLOP in got.skills.get("engineer", [])) != unslop or bool(got.rules) != unslop:
            failures.append(f"Unslop for {text.splitlines()[-4][:60]!r}: got {got.skills}")
    for text, runner in (
        (SELF_TEST[3][0], "the coordinator"),
        (SELF_TEST[6][0], "the qa-engineer"),
    ):
        if not route(text).verification.startswith(runner):
            failures.append(f"verification: {route(text).verification!r}, want {runner}")
    named = route(spec(["docs/x.md"], "Governed by: ADR-0014 and ADR-0018."))
    if named.governed_by != ["ADR-0014", "ADR-0018"]:
        failures.append(f"governed_by: {named.governed_by}")
    if not any("name the governing ADRs" in f for f in route(SELF_TEST[2][0]).followups):
        failures.append("a spec governed by unnamed decisions must be told to name them")
    for failure in failures:
        print(failure, file=sys.stderr)
    total = len(SELF_TEST) + len(SKILL_TEST) + 4
    print(f"agent_routing self-test: {total - len(failures)}/{total}")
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
