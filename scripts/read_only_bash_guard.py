"""Keeps the Bash of the read-only agent roles read-only (ADR-0034, AER-05).

The Independent Reviewer and the Security Auditor keep Bash, because a review needs git and
the agent-configuration check, and Bash can write files. Their role files register this
script as a ``PreToolUse`` hook for Bash, so while either role runs as a Claude Code
subagent (or as a session started with ``claude --agent <role>``), every Bash command
passes through it first. It allows an allowlist of read-only commands and refuses the rest
with exit code 2, which blocks the call and shows the reason to the agent:

* any shell operator except a pipe between allowed filters, any substitution or expansion,
  and any input it cannot parse (it fails closed);
* any command, git subcommand or option that writes files, reads outside the repository,
  runs another program, or reaches the network.

The sandbox still confines what an allowed command can read. Standard library only, and
compatible with the system Python (3.9 or later), because hooks run before any project
environment exists:

    python3 -I scripts/read_only_bash_guard.py < hook-input.json
    python3 -I scripts/read_only_bash_guard.py --self-test
"""

from __future__ import annotations

import json
import sys

# git subcommands that only read. Options that write, run programs or read outside the
# repository are refused separately (GIT_FORBIDDEN_OPTIONS).
GIT_READ = frozenset(
    {
        "blame",
        "cat-file",
        "count-objects",
        "describe",
        "diff",
        "diff-tree",
        "for-each-ref",
        "grep",
        "log",
        "ls-files",
        "ls-tree",
        "merge-base",
        "name-rev",
        "range-diff",
        "rev-list",
        "rev-parse",
        "shortlog",
        "show",
        "show-ref",
        "status",
    }
)
# git subcommands that also write, allowed only in these read forms (None: no argument).
GIT_READ_FORMS: dict[str, frozenset[str | None]] = {
    "reflog": frozenset({None, "show"}),
    "worktree": frozenset({"list"}),
    "stash": frozenset({"list", "show"}),
    "remote": frozenset({None, "-v", "--verbose"}),
}
GIT_BRANCH_LIST_FLAGS = frozenset(
    {"-a", "--all", "-r", "--remotes", "-v", "-vv", "--verbose", "--no-color"}
)
# Matched with their abbreviations, which git's option parser accepts (`--fil` for
# `--file`), and short options inside clusters (`-iOcat` is `-i -O cat`).
GIT_FORBIDDEN_LONG = (
    "--output",  # writes a file
    "--ext-diff",  # runs an external diff program
    "--no-index",  # compares paths outside the repository
    "--contents",  # blame against an arbitrary file
    "--open-files-in-pager",  # grep runs a program
    "--exec",
    "--upload-pack",
    "--pathspec-from-file",
    "--filters",  # cat-file runs filter drivers
    "--textconv",
)
GIT_FORBIDDEN_SHORT = "O"  # grep -O runs a program
# Read-only utilities; the sandbox bounds what they can read.
READERS = frozenset(
    {
        "basename",
        "cat",
        "cd",
        "cmp",
        "column",
        "cut",
        "date",
        "diff",
        "dirname",
        "du",
        "echo",
        "egrep",
        "fgrep",
        "find",
        "grep",
        "head",
        "ls",
        "md5",
        "nl",
        "pwd",
        "readlink",
        "realpath",
        "rg",
        "sha256sum",
        "shasum",
        "sort",
        "stat",
        "tail",
        "tr",
        "true",
        "uname",
        "uniq",
        "wc",
        "which",
    }
)
# What may follow a pipe: filters that read standard input. Not jq: `jq -n env` prints
# the environment, which holds local session tokens.
FILTERS = frozenset(
    {"cat", "column", "cut", "egrep", "fgrep", "grep", "head", "nl", "sort", "tail", "tr"}
    | {"uniq", "wc"}
)
# uniq takes an output operand, and "-" or "-name" can be one (`uniq - -out` writes -out):
# only these flags, reading standard input.
UNIQ_OPTIONS = frozenset(
    {"-c", "-d", "-u", "-i", "--count", "--repeated", "--unique", "--ignore-case"}
)
SORT_FORBIDDEN_LONG = ("--output", "--temporary-directory", "--compress-program")
SORT_FORBIDDEN_SHORT = "oT"  # also inside clusters such as -ro
FIND_FORBIDDEN = frozenset(
    {"-delete", "-exec", "-execdir", "-ok", "-okdir", "-fls", "-fprint", "-fprint0", "-fprintf"}
)
EXACT_COMMANDS = (
    ("make", "agents-check"),
    ("make", "help"),
)
CHECKER = ("uv", "run", "--project", "apps/api", "python", "scripts/check_agent_config.py")
# Outside quotes these start redirections, lists, background jobs, subshells, comments,
# expansions or escapes, or are filename patterns, which the shell expands into arguments
# this guard never sees (`sort *` becomes `sort -o out in` next to such files). Inside
# double quotes, $ and ` still expand.
SHELL_OPERATORS = set(";&<>(){}\\`$#*?[\n\r")


class RefusedError(Exception):
    """A command the read-only roles may not run; the message says why."""


class Words:
    """The words of each pipeline segment, as the shell would split them."""

    def __init__(self) -> None:
        self.segments: list[list[str]] = [[]]
        self.word: list[str] = []
        self.in_word = False

    def add(self, char: str) -> None:
        self.word.append(char)
        self.in_word = True

    def end_word(self) -> None:
        if self.in_word:
            self.segments[-1].append("".join(self.word))
            self.word, self.in_word = [], False

    def end_segment(self) -> None:
        self.end_word()
        if not self.segments[-1]:
            raise RefusedError("empty pipeline segment or '||'")
        self.segments.append([])


def quoted(char: str, quote: str, words: Words) -> str:
    """One character inside quotes; returns the quote still open, or ''."""
    if char == quote:
        return ""
    if quote == '"' and char in "$`\\":
        raise RefusedError(f"'{char}' inside double quotes expands")
    words.add(char)
    return quote


def unquoted(char: str, words: Words) -> str:
    """One character outside quotes; returns the quote it opens, or ''."""
    if char in "'\"":
        words.in_word = True
        return char
    if char in " \t":
        words.end_word()
    elif char == "|":
        words.end_segment()
    elif char in SHELL_OPERATORS:
        raise RefusedError(f"shell operator or pattern '{char}' outside quotes")
    elif char == "~" and not words.in_word:
        raise RefusedError("'~' at the start of a word expands to a home folder")
    else:
        words.add(char)
    return ""


def split_pipeline(command: str) -> list[list[str]]:
    """Split a command into pipeline segments of words, refusing anything else."""
    words, quote = Words(), ""
    for char in command:
        quote = quoted(char, quote, words) if quote else unquoted(char, words)
    if quote:
        raise RefusedError("unterminated quote")
    words.end_word()
    if not words.segments[-1]:
        raise RefusedError("empty command or trailing pipe")
    return words.segments


def option_hits(argument: str, longs: tuple[str, ...], shorts: str) -> bool:
    """Whether an argument is, abbreviates or extends a forbidden option, or is a cluster
    of short options that contains one."""
    if argument.startswith("--"):
        name = argument.split("=", 1)[0]
        return len(name) > 2 and any(
            option.startswith(name) or name.startswith(option) for option in longs
        )
    return argument.startswith("-") and any(char in argument[1:] for char in shorts)


def check_git(arguments: list[str]) -> None:
    """Read-only git subcommands only, with no option that writes or escapes."""
    while arguments and arguments[0] in ("--no-pager", "-P"):
        arguments = arguments[1:]
    if not arguments:
        raise RefusedError("git without a subcommand")
    subcommand, rest = arguments[0], arguments[1:]
    for argument in rest:
        if option_hits(argument, GIT_FORBIDDEN_LONG, GIT_FORBIDDEN_SHORT):
            raise RefusedError(f"git option {argument} writes, runs a program or reads outside")
    if subcommand in GIT_READ:
        return
    if subcommand in GIT_READ_FORMS:
        first = rest[0] if rest else None
        if first not in GIT_READ_FORMS[subcommand]:
            raise RefusedError(f"git {subcommand} {first or ''} is not a read-only form".strip())
        return
    if subcommand == "branch":
        if rest == ["--show-current"] or (rest and rest[0] in ("--list", "-l")):
            return
        if rest and all(argument in GIT_BRANCH_LIST_FLAGS for argument in rest):
            return
        raise RefusedError("git branch can create, move or delete branches")
    raise RefusedError(f"git {subcommand} is not a read-only git command")


def check_segment(words: list[str], position: int) -> None:
    """One command of a pipeline."""
    name, arguments = words[0], words[1:]
    if "/" in name or "=" in name:
        raise RefusedError(f"{name}: run commands by name, without paths or variable assignments")
    if position > 0 and name not in FILTERS:
        raise RefusedError(f"{name} may not read from a pipe")
    if name == "git":
        check_git(arguments)
    elif tuple(words) in EXACT_COMMANDS or tuple(words[: len(CHECKER)]) == CHECKER:
        return
    elif name not in READERS:
        raise RefusedError(f"{name} is not on the read-only allowlist")
    elif name == "find" and FIND_FORBIDDEN.intersection(arguments):
        raise RefusedError("find actions that write or run programs are refused")
    elif name == "rg" and any(argument.startswith("--pre") for argument in arguments):
        raise RefusedError("rg --pre runs a program")
    elif name == "sort" and any(
        option_hits(argument, SORT_FORBIDDEN_LONG, SORT_FORBIDDEN_SHORT) for argument in arguments
    ):
        raise RefusedError("sort can write files or run a compression program")
    elif name == "uniq" and not UNIQ_OPTIONS.issuperset(arguments):
        raise RefusedError("uniq with operands can write its output file")
    elif name == "cd" and len(arguments) > 1:
        raise RefusedError("cd takes one directory")


def verdict(command: str) -> str | None:
    """None when the command is allowed, else the reason it is refused."""
    try:
        for position, words in enumerate(split_pipeline(command)):
            check_segment(words, position)
    except RefusedError as reason:
        return str(reason)
    return None


SELF_TEST = (
    # (command, allowed)
    ("git status --short", True),
    ("git --no-pager log --oneline -5", True),
    ("git diff main...HEAD -- scripts", True),
    ("git diff --stat a1b2c3 HEAD | tail -1", True),
    ("git log --format='%h %s' -3", True),
    ("git show --stat HEAD", True),
    ("git merge-base main HEAD", True),
    ("git branch --show-current", True),
    ("git branch -a", True),
    ("git worktree list", True),
    ("git stash list", True),
    ("git remote -v", True),
    ("git grep -n 'shared-agent-rules' -- AGENTS.md", True),
    ("grep -rn 'foo|bar' docs", True),
    ("rg -n 'x$' scripts", True),
    ("cat AGENTS.md", True),
    ("ls -la .claude", True),
    ("find docs -name '*.md' -type f", True),
    ("wc -l scripts/check_agent_config.py", True),
    ("grep -rn 'deny' --include='*.json' .claude", True),
    ("make agents-check", True),
    ("uv run --project apps/api python scripts/check_agent_config.py", True),
    ("cd apps/api", True),
    ("touch x", False),
    ("rm -rf dist", False),
    ("mkdir x", False),
    ("cp a b", False),
    ("sed -i s/a/b/ f", False),
    ("awk 'BEGIN{system(\"id\")}'", False),
    ("python3 -c 'print(1)'", False),
    ("/bin/cat AGENTS.md", False),
    ("FOO=1 git status", False),
    ("git commit -m x", False),
    ("git add .", False),
    ("git checkout main", False),
    ("git switch -c x", False),
    ("git branch new-branch", False),
    ("git branch -D old", False),
    ("git stash pop", False),
    ("git reflog expire --all", False),
    ("git worktree add ../x", False),
    ("git merge-tree --write-tree a b", False),
    ("git fetch origin", False),
    ("git push origin HEAD", False),
    ("git -C /tmp status", False),
    ("git -c core.pager=sh log", False),
    ("git diff --output=x HEAD", False),
    ("git diff --ext-diff HEAD", False),
    ("git diff --no-index a b", False),
    ("git blame --contents /etc/hosts README.md", False),
    ("git grep -Ocat x", False),
    ("echo x > f", False),
    ("echo x >> AGENTS.md", False),
    ("cat a; rm b", False),
    ("cat a && rm b", False),
    ("cat a || rm b", False),
    ("cat a & rm b", False),
    ("cat $(rm x)", False),
    ('cat "$HOME/x"', False),
    ("cat `rm x`", False),
    ("cat <f", False),
    ("git log\nrm x", False),
    ("ls -{e,x}", False),
    ("cat 'x", False),
    ("git log | sh", False),
    ("git log | xargs rm", False),
    ("cat f | tee out", False),
    ("find . -delete", False),
    ("find . -exec rm {} ;", False),
    ("sort -o out in", False),
    ("sort -ro out in", False),  # EP-00.1 review R-3: a short-option cluster
    ("sort --outp=out in", False),  # an abbreviated long option
    ("sort -rn in", True),
    ("sort *", False),  # R-4: the shell expands patterns into options
    ("ls docs/*.md", False),
    ("git log -- '*.py'", True),
    ("git grep -iOcat x", False),  # -O inside a cluster runs a program
    ("git diff --ext a b", False),  # abbreviation of --ext-diff
    ("git diff --no-ext-diff HEAD", True),
    ("git log --exit-code -1", True),
    ("sort --compress-program=sh in", False),
    ("uniq - -out", False),  # re-verification: "-out" is uniq's output operand
    ("sort a | uniq -c", True),
    ("cat ~", False),  # tilde expansion
    ("cat ~/x", False),
    ("git log HEAD~1 -1", True),
    ("jq -n env", False),
    ("grep -rn x --include=*.py .", False),
    ("uniq in out", False),
    ("rg --pre sh x", False),
    ("make lint", False),
    ("npm test", False),
    ("uv run pytest", False),
    ("", False),
)


def self_test() -> int:
    """Check the guard against its own table; exit 1 on any mismatch."""
    failures = [
        f"{'allowed' if expected else 'refused'} expected: {command!r} ({verdict(command)})"
        for command, expected in SELF_TEST
        if (verdict(command) is None) != expected
    ]
    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"read_only_bash_guard self-test: {len(SELF_TEST) - len(failures)}/{len(SELF_TEST)}")
    return 1 if failures else 0


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    try:
        event = json.load(sys.stdin)
        command = event["tool_input"]["command"] if event.get("tool_name") == "Bash" else None
    except (ValueError, KeyError, TypeError):
        print("read-only guard: unreadable hook input, refused", file=sys.stderr)
        return 2
    if command is None:
        return 0
    reason = verdict(str(command))
    if reason is None:
        return 0
    print(
        f"Refused by the read-only guard of this role ({reason}). Reviewers and auditors "
        "only read: use git status, diff, log, show or grep, cat, ls, find, grep or rg, and "
        "make agents-check. Report what you could not check instead of working around it.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
