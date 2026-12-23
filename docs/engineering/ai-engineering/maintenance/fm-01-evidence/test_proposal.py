"""Run the proposed checker against this repository and the proposed settings, then inject faults.

Run from the repository root:  python3 -I dist/fm01/test_proposal.py
The proposed checker is loaded with its repository root set to the current directory.
Shared rule 9 is not checked here: the proposed text lives in copies until the owner applies it.
"""

import copy
import importlib.util
import json
import shutil
import sys
from pathlib import Path

ROOT = Path.cwd()
PROPOSED = ROOT / "dist/fm01/proposed"
source = (PROPOSED / "scripts/check_agent_config.py").read_text(encoding="utf-8")
source = source.replace(
    "REPOSITORY = Path(__file__).resolve().parents[1]", f"REPOSITORY = Path({str(ROOT)!r})"
)
patched = ROOT / "dist/fm01/checker_under_test.py"
patched.write_text(source, encoding="utf-8")
spec = importlib.util.spec_from_file_location("checker_under_test", patched)
assert spec and spec.loader
checker = importlib.util.module_from_spec(spec)
sys.modules["checker_under_test"] = checker
spec.loader.exec_module(checker)

settings_path = PROPOSED / ".claude/settings.json"
base = json.loads(settings_path.read_text(encoding="utf-8"))
failures = 0


def problems(settings: dict) -> list[str]:
    path = ROOT / "dist/fm01/settings_under_test.json"
    path.write_text(json.dumps(settings), encoding="utf-8")
    return [
        *checker.check_settings(path),
        *checker.check_sandbox(path),
        *checker.check_stack_commands(),
    ]


def expect(name: str, found: list[str], needle: str | None) -> None:
    global failures
    ok = (not found) if needle is None else any(needle in p for p in found)
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        failures += 1
        for p in found:
            print("     ", p)


expect("the proposed settings and the scripts are consistent", problems(base), None)


def mutated(change) -> dict:
    data = copy.deepcopy(base)
    change(data)
    return data


CASES = [
    ("a wildcard allow for app-refresh", lambda d: d["permissions"]["allow"].append("Bash(make app-refresh *)"), "human-only"),
    ("the rehearsal allowed without a prompt", lambda d: d["permissions"]["allow"].append("Bash(make migration-rehearsal)"), "human-only"),
    ("the benchmark allowed without a prompt", lambda d: d["permissions"]["allow"].append("Bash(make bench-variants)"), "human-only"),
    ("docker compose allowed", lambda d: d["permissions"]["allow"].append("Bash(docker compose up *)"), "human-only"),
    ("all of make allowed", lambda d: d["permissions"]["allow"].append("Bash(make *)"), "not in the reviewed"),
    ("an allow rule that reaches an argument form", lambda d: d["permissions"]["allow"].append("Bash(make *app-refresh*)"), "must stay sandboxed"),
    ("the .env file writable from the sandbox", lambda d: d["sandbox"]["filesystem"]["denyWrite"].remove("./.env"), "denyWrite entry missing"),
    ("the rehearsal ask removed", lambda d: d["permissions"]["ask"].remove("Bash(make migration-rehearsal)"), "required ask rule missing"),
    ("the Makefile edit ask removed", lambda d: d["permissions"]["ask"].remove("Edit(/Makefile)"), "required ask rule missing"),
    ("the Compose file edit ask removed", lambda d: d["permissions"]["ask"].remove("Edit(/compose.yaml)"), "required ask rule missing"),
    ("scripts/stack writable from the sandbox", lambda d: d["sandbox"]["filesystem"]["denyWrite"].remove("./scripts/stack"), "denyWrite entry missing"),
    ("the Makefile writable from the sandbox", lambda d: d["sandbox"]["filesystem"]["denyWrite"].remove("./Makefile"), "denyWrite entry missing"),
    ("all of make excluded from the sandbox", lambda d: d["sandbox"]["excludedCommands"].append("make *"), "not reviewed"),
    ("app-refresh with arguments excluded from the sandbox", lambda d: d["sandbox"]["excludedCommands"].append("make app-refresh *"), "not reviewed"),
    ("git checkout of the Makefile no longer asks", lambda d: d["permissions"]["ask"].remove("Bash(git checkout *Makefile*)"), "required ask rule missing"),
]
for name, change, needle in CASES:
    expect("fault caught: " + name, problems(mutated(change)), needle)

# Faults in the scripts themselves: the checker reads a changed copy of scripts/stack.
HEADS = "dc run --rm --no-deps -T api alembic heads </dev/null"
MIGRATING = "dc run --rm --no-deps -T api sh -c 'alembic upgrade head; alembic heads' </dev/null"


def with_scripts(change) -> list[str]:
    copy_dir = ROOT / "dist/fm01/stack_under_test"
    shutil.rmtree(copy_dir, ignore_errors=True)
    shutil.copytree(ROOT / "scripts/stack", copy_dir)
    change(copy_dir)
    real = checker.STACK_DIR
    checker.STACK_DIR = copy_dir
    try:
        return list(checker.check_stack_commands())
    finally:
        checker.STACK_DIR = real
        shutil.rmtree(copy_dir, ignore_errors=True)


def rewrite(name: str, old: str, new: str):
    def change(folder: Path) -> None:
        text = (folder / name).read_text(encoding="utf-8")
        assert text.count(old) == 1, (name, old)
        (folder / name).write_text(text.replace(old, new), encoding="utf-8")

    return change


SCRIPT_CASES = [
    ("the head read migrates, the reviewed call kept as a comment", rewrite("lib.sh", HEADS, MIGRATING + ") ||\n# " + HEADS + "\n    listed=$(true"), "reviewed call is missing"),
    ("the head read migrates", rewrite("lib.sh", HEADS, MIGRATING), "reviewed call is missing"),
    ("a second alembic call beside the reviewed one", rewrite("app-refresh.sh", "dc build api web", "dc build api web\ndc run --rm api alembic upgrade head"), "runs alembic"),
    ("app-stop takes the stack down", rewrite("app-stop.sh", "dc stop $APP_SERVICES", "dc stop $APP_SERVICES\ndc down"), "not reviewed"),
    ("a file that is not text beside the scripts", lambda folder: (folder / "x.pyc").write_bytes(b"\xff\xfe\x00"), "unexpected file"),
]
expect("the unchanged copy of the scripts is accepted", with_scripts(lambda folder: None), None)
for name, change, needle in SCRIPT_CASES:
    expect("script fault caught: " + name, with_scripts(change), needle)

# The current, unchanged settings must fail the proposed checker (the change is all or nothing).
current = json.loads((ROOT / ".claude/settings.json").read_text(encoding="utf-8"))
expect("the current settings are refused by the proposed checker", problems(current), "missing")

# Rule matching, as the checker models it: what is allowed, asked and denied.
deny = [checker.bash_rule(r) for r in base["permissions"]["deny"]]
ask = [checker.bash_rule(r) for r in base["permissions"]["ask"]]
allow = [checker.bash_rule(r) for r in base["permissions"]["allow"]]


def verdict(command: str) -> str:
    for kind, rules in (("deny", deny), ("ask", ask), ("allow", allow)):
        if any(p is not None and p.match(command) for p in rules):
            return kind
    return "no rule"


MATCHES = [
    ("make app-refresh", "allow"),
    ("make app-stop", "allow"),
    ("make db-report", "allow"),
    ("make migration-rehearsal", "ask"),
    ("make bench-variants", "ask"),
    ("make db-report-role", "ask"),
    ("make app-refresh APP_SERVICES=migrate", "no rule"),
    ("make app-refresh up", "no rule"),
    ("make app-stop SHELL=/tmp/x", "no rule"),
    ("make db-report -f other.mk", "no rule"),
    ("make migration-rehearsal --from base", "no rule"),
    ("make bench-variants X=1", "no rule"),
    ("make db-report-role X=1", "no rule"),
    ("make -f other.mk app-refresh", "no rule"),
    ("make SHELL=/tmp/x app-refresh", "no rule"),
    ("make up", "ask"),
    ("docker compose up -d", "ask"),
    ("docker compose down -v --remove-orphans", "deny"),
    ("git checkout main -- Makefile", "ask"),
    ("git restore compose.yaml", "ask"),
    ("git rm scripts/stack/lib.sh", "ask"),
]
for command, wanted in MATCHES:
    got = verdict(command)
    ok = got == wanted
    failures += 0 if ok else 1
    print(("PASS " if ok else "FAIL ") + f"{command!r}: {got}" + ("" if ok else f" (expected {wanted})"))

excluded = set(base["sandbox"]["excludedCommands"])
for command in ("make app-refresh", "make app-stop", "make db-report"):
    ok = command in excluded and f"{command} *" not in excluded
    failures += 0 if ok else 1
    print(("PASS " if ok else "FAIL ") + f"excluded exactly, without a wildcard: {command}")

print("FAILURES:", failures)
sys.exit(1 if failures else 0)
