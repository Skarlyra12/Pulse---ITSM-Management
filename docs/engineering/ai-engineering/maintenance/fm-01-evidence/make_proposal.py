"""Build the proposed FM-01 policy files from the current ones. Writes copies only.

Run from the repository root:  python3 -I dist/fm01/make_proposal.py
Output: dist/fm01/proposed/ (settings, checker, shared rule 9 in both files).
"""

import json
from pathlib import Path

OUT = Path("dist/fm01/proposed")
AUTO = ("app-refresh", "app-stop", "db-report")
ASKED = ("migration-rehearsal", "bench-variants", "db-report-role")
PATHS_EDIT = (
    "/Makefile",
    "/GNUmakefile",
    "/makefile",
    "/.env",
    "/compose.yaml",
    "/infrastructure/docker/**",
    "/scripts/stack/**",
)
PATHS_DENY_WRITE = (
    "./Makefile",
    "./GNUmakefile",
    "./makefile",
    "./.env",
    "./compose.yaml",
    "./infrastructure/docker",
    "./scripts/stack",
)
GIT_NAMES = ("Makefile", "GNUmakefile", "compose.yaml", "infrastructure/docker", "scripts/stack")


def replace_once(text: str, old: str, new: str) -> str:
    if text.count(old) != 1:
        raise SystemExit(f"expected exactly one occurrence of: {old!r} (found {text.count(old)})")
    return text.replace(old, new)


def settings() -> None:
    data = json.loads(Path(".claude/settings.json").read_text(encoding="utf-8"))
    permissions = data["permissions"]
    permissions["ask"] += [f"Bash(make {t})" for t in ASKED]
    permissions["ask"] += [
        f"Bash(git {command} *{name}*)"
        for command in ("checkout", "restore", "rm", "mv")
        for name in GIT_NAMES
    ]
    permissions["ask"] += [f"Edit({path})" for path in PATHS_EDIT]
    permissions["allow"] += [f"Bash(make {t})" for t in AUTO]
    sandbox = data["sandbox"]
    sandbox["excludedCommands"] += [f"make {t}" for t in (*AUTO, *ASKED)]
    sandbox["filesystem"]["denyWrite"] += list(PATHS_DENY_WRITE)
    target = OUT / ".claude/settings.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


CHECKER_RECIPES = '''

# FM-01: six stack commands with fixed recipes. Three run without a prompt, so what they
# run is pinned here: the recipe line, the one place that calls Compose, and its pinned
# project and file. Their inputs (Makefile, Compose file, Dockerfiles, scripts/stack) ask
# before an edit and cannot be written from the sandbox.
STACK_AUTO = ("app-refresh", "app-stop", "db-report")
STACK_ASKED = ("migration-rehearsal", "bench-variants", "db-report-role")
STACK_DIR = REPOSITORY / "scripts" / "stack"
STACK_COMPOSE = 'dc() {\\n    docker compose -p pulse -f compose.yaml "$@"\\n}'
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
    '\\'psql -X -At -U "$REPORT_ROLE" -d "$POSTGRES_DB" -c "select version_num from alembic_version"\\'',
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
        if line[:1] not in ("\\t", "#", ".") and ":" in head and "=" not in head:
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
            if not line.startswith("\\t"):
                break
            recipe.append(line)
        if recipe != [f"\\t@sh scripts/stack/{target}.sh"]:
            yield f"Makefile: the recipe of {target} is not the reviewed one"
        if not (STACK_DIR / f"{target}.sh").is_file():
            yield f"scripts/stack/{target}.sh is missing"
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
        code = "\\n".join(line for line in lines if not line.lstrip().startswith(("#", "--")))
        if code.count("docker compose") > (1 if script == library else 0):
            yield f"{where}: calls docker compose outside the pinned dc function"
        for word in STACK_FORBIDDEN:
            if word in code:
                yield f"{where}: contains {word!r}"
        if script.suffix == ".sh":
            used = set(re.findall(r"\\bdc ([a-z-]+)", code))
            extra = used - STACK_SUBCOMMANDS.get(script.name, set())
            if extra:
                yield f"{where}: Compose subcommands that are not reviewed: {sorted(extra)}"
    # Code only here too: a reviewed call kept as a comment must not count as present.
    fixed = "\\n".join(
        line
        for name in ("lib.sh", "app-refresh.sh", "app-stop.sh")
        if (STACK_DIR / name).is_file()
        for line in (STACK_DIR / name).read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    for wanted in STACK_READS:
        if fixed.count(wanted) != 1:
            yield f"scripts/stack: the reviewed call is missing or repeated: {wanted}"
    if re.search(r"\\balembic\\s+(?!heads\\b)", fixed):
        yield "scripts/stack: a fixed command runs alembic for more than reading the head"
    for script in sorted(path for path in STACK_DIR.rglob("*") if path.is_file()):
        if script.suffix not in (".sh", ".sql", ".py"):
            continue  # reported above, and it may not be text
        where = shown(script)
        code = "\\n".join(
            line
            for line in script.read_text(encoding="utf-8").splitlines()
            if not line.lstrip().startswith(("#", "--"))
        )
        if script.name in ("app-refresh.sh", "app-stop.sh") and "migrate" in code:
            yield f"{where}: names the migrate service"
        if script.suffix == ".sh" and script.name != "migration-rehearsal.sh" and "dropdb" in code:
            yield f"{where}: removes a database"
        if script != library and re.search(
            r"^\\s*(?:readonly\\s+|export\\s+)?(?:APP_SERVICES|REPORT_ROLE)=", code, re.MULTILINE
        ):
            yield f"{where}: changes the services or the role that lib.sh fixes"
'''


def checker() -> None:
    text = Path("scripts/check_agent_config.py").read_text(encoding="utf-8")
    # 1. the rule model: a trailing " *" also matches the bare command (permissions reference)
    text = replace_once(
        text,
        '    parts = rule[len("Bash(") : -1].split("*")\n'
        '    return re.compile("^" + ".*".join(map(re.escape, parts)) + "$", re.DOTALL)\n',
        '    body = rule[len("Bash(") : -1]\n'
        "    # A `*` at the end with a space before it also matches the bare command:\n"
        "    # `Bash(make up *)` matches `make up`. So an argument form cannot be denied or\n"
        "    # asked without catching the command itself (FM-01 security audit, B1).\n"
        '    bare = body.endswith(" *")\n'
        '    parts = (body[:-2] if bare else body).split("*")\n'
        '    tail = "( .*)?$" if bare else "$"\n'
        '    return re.compile("^" + ".*".join(map(re.escape, parts)) + tail, re.DOTALL)\n',
    )
    # 2. governance names for git writes
    text = replace_once(
        text,
        '    "git_option_guard",\n)\n_GIT_GOVERNANCE_WRITES',
        '    "git_option_guard",\n'
        "    # FM-01: what the unprompted stack commands execute\n"
        '    "Makefile",\n    "GNUmakefile",\n    "compose.yaml",\n'
        '    "infrastructure/docker",\n    "scripts/stack",\n'
        ")\n_GIT_GOVERNANCE_WRITES",
    )
    # 3. ask: the three commands that ask once, and edits of the inputs
    text = replace_once(
        text,
        '        "Bash(make services *)",  # AER-04\n        *COMPOSE_ASK,  # AER-04\n',
        '        "Bash(make services *)",  # AER-04\n'
        "        *(  # FM-01: one prompt for a whole rehearsal, benchmark suite or role setup\n"
        '            f"Bash(make {target})"\n'
        '            for target in ("migration-rehearsal", "bench-variants", "db-report-role")\n'
        "        ),\n"
        "        *COMPOSE_ASK,  # AER-04\n",
    )
    text = replace_once(
        text,
        '                "/scripts/git_option_guard.py",\n            )\n        ),\n    }\n)\n_ORCA_ROUTINE',
        '                "/scripts/git_option_guard.py",\n'
        "                # FM-01: the inputs of the stack commands\n"
        '                "/Makefile",\n                "/GNUmakefile",\n                "/makefile",\n'
        '                "/.env",\n                "/compose.yaml",\n'
        '                "/infrastructure/docker/**",\n                "/scripts/stack/**",\n'
        "            )\n        ),\n    }\n)\n_ORCA_ROUTINE",
    )
    # 4. allow: the three exact commands
    text = replace_once(
        text,
        '                "agents-check",\n            )\n        ),\n',
        '                "agents-check",\n'
        "                # FM-01: fixed recipes, exact text; see check_stack_commands\n"
        '                "app-refresh",\n                "app-stop",\n                "db-report",\n'
        "            )\n        ),\n",
    )
    # 5. forbidden allow prefixes: no wildcard form and none of the asked ones
    text = replace_once(
        text,
        '    "Bash(make services",\n    "Bash(rm",\n',
        '    "Bash(make services",\n'
        '    "Bash(make app-refresh ",\n    "Bash(make app-stop ",\n    "Bash(make db-report ",\n'
        '    "Bash(make db-report-role",\n    "Bash(make migration-rehearsal",\n'
        '    "Bash(make bench-variants",\n'
        '    "Bash(rm",\n',
    )
    # 6. excluded commands, exact
    text = replace_once(
        text,
        '        "make e2e",  # a browser against the local stack\n',
        '        "make e2e",  # a browser against the local stack\n'
        "        # FM-01: exact, so a longer command stays in the sandbox\n"
        '        *(f"make {target}" for target in ("app-refresh", "app-stop", "db-report")),\n'
        '        *(\n'
        '            f"make {target}"\n'
        '            for target in ("migration-rehearsal", "bench-variants", "db-report-role")\n'
        "        ),\n",
    )
    # 7. sandbox write denies
    text = replace_once(
        text,
        '        "./scripts/git_option_guard.py",\n    }\n)\n# Sandbox settings that widen it',
        '        "./scripts/git_option_guard.py",\n'
        "        # FM-01\n"
        '        "./Makefile",\n        "./GNUmakefile",\n        "./makefile",\n'
        '        "./.env",\n        "./compose.yaml",\n'
        '        "./infrastructure/docker",\n        "./scripts/stack",\n'
        "    }\n)\n# Sandbox settings that widen it",
    )
    # 8. routine and gated examples
    text = replace_once(
        text,
        '    "make check",\n    *COMPOSE_STATUS,\n)',
        '    "make check",\n    "make app-refresh",\n    "make app-stop",\n    "make db-report",\n'
        "    *COMPOSE_STATUS,\n)",
    )
    text = replace_once(
        text,
        '    "docker compose ps --env-file other.env",\n)',
        '    "docker compose ps --env-file other.env",\n'
        "    # FM-01: the commands that ask once\n"
        '    "make migration-rehearsal",\n    "make bench-variants",\n    "make db-report-role",\n'
        ")",
    )
    text = replace_once(
        text,
        '            yield f"settings: no ask or deny rule covers {command!r}"\n',
        '            yield f"settings: no ask or deny rule covers {command!r}"\n'
        "    for command in STACK_SANDBOXED:\n"
        '        if any(p is not None and p.match(command) for _, p in compiled["allow"]):\n'
        '            yield f"settings: an allow rule covers {command!r}, which must stay sandboxed"\n',
    )
    # 9. the recipe check
    text = replace_once(text, "\n\ndef main(argv:", CHECKER_RECIPES + "\n\ndef main(argv:")
    text = replace_once(
        text, "        *check_adrs(),\n    ]", "        *check_adrs(),\n        *check_stack_commands(),\n    ]"
    )
    target = OUT / "scripts/check_agent_config.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


RULE_OLD = (
    "one stack, its volumes and its ports. Starting, rebuilding or stopping it (`make up`,\n"
    "   `make services`, `make down`, `docker compose ...`) needs the human's approval. Never\n"
    "   erase volumes (`docker compose down -v`)."
)
RULE_NEW = (
    "one stack, its volumes and its ports. Starting, migrating or stopping it (`make up`,\n"
    "   `make services`, `make down`, `docker compose ...`) needs the human's approval. Three\n"
    "   fixed commands need none: `make app-refresh` and `make app-stop` rebuild, restart or\n"
    "   stop the four application services without running the migration service, and\n"
    "   `make db-report` reads sizes and counts. They take no arguments. Never erase volumes\n"
    "   (`docker compose down -v`)."
)


def rules() -> None:
    for source, name in ((".claude/rules/ai-engineering.md", "ai-engineering.md"), ("AGENTS.md", "AGENTS.md")):
        text = replace_once(Path(source).read_text(encoding="utf-8"), RULE_OLD, RULE_NEW)
        (OUT / name).write_text(text, encoding="utf-8")


ADR_AMENDMENT = """
## Amendment: fixed stack commands (FM-01, 2026-12-22)

Phase 05 asked the owner at least 28 times for routine stack work that G1 had already
authorized. Six `make` targets with fixed recipes replace it
([design](../engineering/ai-engineering/maintenance/fm-01-routine-stack-commands.md)).

- `make app-refresh`, `make app-stop` and `make db-report` are allowed as exact commands and
  run outside the sandbox. They rebuild, restart or stop the four application services without
  the migration service, and read sizes and counts through a role that can only read.
- `make migration-rehearsal`, `make bench-variants` and `make db-report-role` ask once.
- Every Compose rule stays. A fixed command with anything before or after it matches no
  rule and stays in the sandbox. It cannot be denied: a rule ending in a space and a
  wildcard also matches the bare command.
- What the commands execute is protected like the governance files: the Makefile (and the
  names make would prefer to it), `compose.yaml`, the Dockerfiles, `scripts/stack/` and `.env`.
  The checker compares the recipes.

**Limits.** The protection of these files is the tripwire of AER-22, not a wall: an
unsandboxed git command can still rewrite a tracked file. The commands add no ability that
`make test` does not already give, since it runs the phase's code outside the sandbox; they
remove the prompt before a restart. Shared rule 9 is narrowed accordingly.
"""


def adr() -> None:
    source = Path("docs/adr/0034-least-privilege-agent-permissions.md")
    (OUT / "adr-0034.md").write_text(
        source.read_text(encoding="utf-8").rstrip("\n") + "\n" + ADR_AMENDMENT, encoding="utf-8"
    )


if __name__ == "__main__":
    settings()
    checker()
    rules()
    adr()
    print("written to", OUT)
