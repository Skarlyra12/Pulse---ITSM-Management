"""EP-03.2: check a codebase map against the source commit it claims to describe.

    python3 -I docs/engineering/ai-engineering/benchmarks/ep032/kit/validate_map.py \
        MAP_REVISION OLD_MAP_REVISION SOURCE_COMMIT

Paths: every backticked token that looks like a file or folder must exist at the source
commit, under the repository root or one of the map's usual roots. Identifiers: every
backticked identifier the refresh introduced must occur in the source.
"""

from __future__ import annotations

import re
import subprocess
import sys

ROOTS = ("", "apps/api/", "apps/api/src/", "apps/api/src/pulse/", "apps/api/src/pulse/modules/",
         "apps/api/src/pulse/modules/discovery/", "apps/api/src/pulse/modules/ingestion/",
         "apps/api/src/pulse/modules/event_logs/", "apps/web/", "apps/web/src/",
         "apps/web/src/components/explorer/", "apps/web/src/lib/", "docs/", "tests/e2e/")
EXTENSIONS = (".py", ".ts", ".tsx", ".css", ".md", ".json", ".yaml", ".yml", ".toml", ".mjs")
TICK = re.compile(r"`([^`\n]+)`")
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{3,}$")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def paths_in(text: str) -> set[str]:
    found = set()
    for token in TICK.findall(text):
        token = token.strip().rstrip(".,;:")
        if any(c in token for c in "<>{}*() =\"") or token.startswith(("http", "-", "/")):
            continue
        if token.startswith(("application/", "text/")):  # MIME types, not paths
            continue
        if "/" in token or token.endswith(EXTENSIONS):
            found.add(token)
    return found


def check(text: str, files: set[str], dirs: set[str]) -> tuple[list[str], list[str]]:
    ok, missing = [], []
    for path in sorted(paths_in(text)):
        clean = path.rstrip("/")
        hit = any(root + clean in files or root + clean in dirs for root in ROOTS)
        if not hit and "/" not in clean:  # a bare file name: anywhere in the tree
            hit = any(f.rsplit("/", 1)[-1] == clean for f in files)
        (ok if hit else missing).append(path)
    return ok, missing


def main() -> int:
    new_rev, old_rev, source = sys.argv[1:4]
    files = set(git("ls-tree", "-r", "--name-only", source).splitlines())
    dirs = {"/".join(f.split("/")[:i]) for f in files for i in range(1, f.count("/") + 1)}
    new = git("show", f"{new_rev}:docs/CODEBASE_MAP.md") if new_rev != "WORKTREE" else open("docs/CODEBASE_MAP.md").read()
    old = git("show", f"{old_rev}:docs/CODEBASE_MAP.md")
    for name, text in (("previous map", old), ("refreshed map", new)):
        ok, missing = check(text, files, dirs)
        print(f"{name}: {len(ok)} path references resolve at {source[:7]}, {len(missing)} do not: {missing}")
    added = {t for t in TICK.findall(new) if IDENT.match(t)} - {t for t in TICK.findall(old) if IDENT.match(t)}
    absent, commits = [], []
    for ident in sorted(added):
        if re.fullmatch(r"[0-9a-f]{7,40}", ident):  # a commit id: it must exist
            ok = subprocess.run(["git", "cat-file", "-e", f"{ident}^{{commit}}"], capture_output=True).returncode == 0
            (commits if ok else absent).append(ident)
            continue
        hit = subprocess.run(["git", "grep", "-q", "-F", ident, source, "--", "apps", "packages", "compose.yaml", "tests", ".env.example"],
                             capture_output=True).returncode == 0
        if not hit:
            absent.append(ident)
    print(f"commit ids named by the refresh, all existing: {commits}")
    print(f"identifiers introduced by the refresh: {len(added)}; found in the source: {len(added) - len(absent)}; absent: {absent}")
    return 1 if absent else 0


if __name__ == "__main__":
    sys.exit(main())
