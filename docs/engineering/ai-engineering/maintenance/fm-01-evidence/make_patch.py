"""Write the proposed policy change as one patch that `git apply` accepts.

Run from the repository root:  python3 -I dist/fm01/make_patch.py
"""

import difflib
from pathlib import Path

PROPOSED = Path("dist/fm01/proposed")
FILES = {
    ".claude/settings.json": PROPOSED / ".claude/settings.json",
    ".claude/rules/ai-engineering.md": PROPOSED / "ai-engineering.md",
    "AGENTS.md": PROPOSED / "AGENTS.md",
    "scripts/check_agent_config.py": PROPOSED / "scripts/check_agent_config.py",
    "docs/adr/0034-least-privilege-agent-permissions.md": PROPOSED / "adr-0034.md",
}
OUT = Path("docs/engineering/ai-engineering/maintenance/fm-01-policy.patch")

parts: list[str] = []
for target, proposed in FILES.items():
    old = Path(target).read_text(encoding="utf-8").splitlines(keepends=True)
    new = proposed.read_text(encoding="utf-8").splitlines(keepends=True)
    diff = list(difflib.unified_diff(old, new, f"a/{target}", f"b/{target}"))
    if not diff:
        raise SystemExit(f"no difference for {target}")
    parts.append(f"diff --git a/{target} b/{target}\n")
    parts.extend(diff)
OUT.write_text("".join(parts), encoding="utf-8")
print("written", OUT, sum(1 for line in parts if line.startswith(("+", "-"))), "changed lines")
