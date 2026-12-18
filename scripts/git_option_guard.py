"""Asks before a command outside the sandbox reads a file, runs a program or leaves the machine.

It judges the two families that leave the sandbox and take free text: git writes, and
Orca orchestration commands, whose mail bodies used to prompt (see the end of this text).

git writes leave Claude Code's sandbox (ADR-0034), so their options that read a file the
agent names (`commit -F/--file`, `commit -t/--template`, `merge -F/--file`,
`--pathspec-from-file`) could read outside the repository, and `rebase -x/--exec` runs a
program. EP-00.1 first guarded them with ask rules, but a rule pattern matches the whole
command text: `Bash(git commit *-F*)` also matched commit messages that merely contain
"-F" (`X-Frame-Options`), and the `-F <file>` that agents fall back to when Claude Code's
`$(cat <<'EOF' ...)` message form fails in the sandbox. Every routine commit then waited
for the owner.

This hook reads the command as the shell splits it instead. It is registered in the
project settings as a `PreToolUse` hook for Bash and returns `ask` only when:

* `rebase` gets `-x`/`--exec`, in any spelling (always: it runs a program);
* a file option names a path that is outside the project, a secret file (`.env*`,
  `*.pem`, `*.key`), or written with `$`, a backtick or `~`, which it cannot resolve;
* a git command cannot be parsed (it fails closed).

Messages (`-m`, `--message`) are values, never options, so their text cannot prompt.
Short options are read inside clusters (`-aF file`, `-Ffile`) and long ones as the
abbreviations git accepts (`--fil`). Anything else is left to the permission rules.

For `orca` it asks when a command acts on another computer (`--on`, `--on-client`), mails
a bot, which acts outside the repository (`--to bot:...`), or runs on another Orca
environment (`--environment` other than `local`). The ask rules `orca orchestration send
*bot*` and `*--on*` it replaces matched mail bodies: a worker report that said
`git log --oneline` or "bottleneck" waited for the owner (EP-00.1, V6).
Standard library only, system Python 3.9 or later:

    python3 -I scripts/git_option_guard.py < hook-input.json
    python3 -I scripts/git_option_guard.py --self-test
"""

from __future__ import annotations

import fnmatch
import json
import os
import shlex
import sys

# Per subcommand: short options that take a value, short options with an optional value
# that must be attached, the risky short options, and the long options (name -> takes a
# value). Risky long options are listed separately, with what they do.
SHORT_VALUE = {"commit": "mFtCc", "merge": "mFsX", "rebase": "xsXC"}
SHORT_OPTIONAL = {"commit": "Su", "merge": "S", "rebase": "S"}
RISKY_SHORT = {
    "commit": {"F": "file", "t": "file"},
    "merge": {"F": "file"},
    "rebase": {"x": "exec"},
}
LONG_VALUE = {
    "commit": {
        "message",
        "file",
        "template",
        "author",
        "date",
        "reuse-message",
        "reedit-message",
        "fixup",
        "squash",
        "trailer",
        "cleanup",
        "pathspec-from-file",
    },
    "merge": {"message", "file", "strategy", "strategy-option", "into-name", "cleanup"},
    "rebase": {"exec", "onto", "strategy", "strategy-option", "whitespace"},
}
RISKY_LONG = {
    "commit": {"file": "file", "template": "file", "pathspec-from-file": "file"},
    "merge": {"file": "file"},
    "rebase": {"exec": "exec"},
}
PATHSPEC_FILE = "pathspec-from-file"  # reads a file in every subcommand that has it
GLOBAL_VALUE = {"-c", "-C", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
SECRET_NAMES = (".env", ".env.*", "*.pem", "*.key")
OPERATORS = frozenset({";", "&", "&&", "|", "||", "|&", ";;", "(", ")", "\n"})


class AskError(Exception):
    """The command needs the owner's approval; the message says why."""


def segments(command: str) -> list[list[str]]:
    """The simple commands of a command line, as the shell splits them."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>()\n")
    lexer.whitespace = " \t\r"  # an unquoted newline separates commands, as in the shell
    lexer.whitespace_split = True
    lexer.commenters = ""
    parts: list[list[str]] = [[]]
    try:
        for token in lexer:
            if token in OPERATORS:
                parts.append([])
            else:
                parts[-1].append(token)
    except ValueError as error:  # unterminated quote and the like
        raise AskError(f"cannot parse the command ({error})") from error
    return [part for part in parts if part]


def check_file(value: str, cwd: str, project: str, what: str) -> None:
    """A file a git option reads must be a non-secret file inside the project."""
    if value == "-":
        return  # standard input
    if any(char in value for char in "$`") or value.startswith("~"):
        raise AskError(f"{what} {value!r} is not a literal path")
    path = os.path.realpath(os.path.join(cwd, value))
    if not (path == project or path.startswith(project + os.sep)):
        raise AskError(f"{what} {value!r} is outside the project")
    if any(fnmatch.fnmatch(os.path.basename(path), name) for name in SECRET_NAMES):
        raise AskError(f"{what} {value!r} is a secret file")


def long_option(subcommand: str, name: str) -> tuple[str | None, bool]:
    """(risk, takes_value) for a long option or its abbreviation."""
    risky = dict(RISKY_LONG.get(subcommand, {}))
    risky[PATHSPEC_FILE] = "file"
    hits = [option for option in risky if option.startswith(name)]
    if name and hits:
        return risky[hits[0]], True
    known = LONG_VALUE.get(subcommand, set())
    return None, bool(name) and any(option.startswith(name) for option in known)


def check_git(arguments: list[str], cwd: str, project: str) -> None:
    """Ask if this git command reads a file or runs a program through an option."""
    index = 0
    while index < len(arguments) and arguments[index].startswith("-"):  # global options
        option = arguments[index].split("=", 1)[0]
        if option == "-C" and index + 1 < len(arguments):
            cwd = os.path.join(cwd, arguments[index + 1])
        index += 2 if option in GLOBAL_VALUE and "=" not in arguments[index] else 1
    if index >= len(arguments):
        return
    subcommand, rest = arguments[index], arguments[index + 1 :]
    position = 0
    while position < len(rest):
        argument = rest[position]
        position += 1
        if argument == "--":
            break
        if argument.startswith("--"):
            name, has_value, value = argument[2:].partition("=")
            risk, takes_value = long_option(subcommand, name)
            if takes_value and not has_value and position < len(rest):
                value = rest[position]
                position += 1
            if risk == "exec":
                raise AskError(f"git {subcommand} --{name} runs a program")
            if risk == "file":
                check_file(value, cwd, project, f"git {subcommand} --{name}")
        elif argument.startswith("-") and len(argument) > 1:
            for offset, char in enumerate(argument[1:], start=2):
                attached = argument[offset:]
                if char in SHORT_OPTIONAL.get(subcommand, ""):
                    break  # its optional value, if any, is the rest of the cluster
                if char not in SHORT_VALUE.get(subcommand, ""):
                    continue
                value = attached
                if not value and position < len(rest):
                    value = rest[position]
                    position += 1
                risk = RISKY_SHORT.get(subcommand, {}).get(char)
                if risk == "exec":
                    raise AskError(f"git {subcommand} -{char} runs a program")
                if risk == "file":
                    check_file(value, cwd, project, f"git {subcommand} -{char}")
                break  # the value ends the cluster


def check_orca(arguments: list[str]) -> None:
    """Ask if this Orca command acts on another computer, a bot or another environment."""
    position = 0
    while position < len(arguments):
        argument = arguments[position]
        position += 1
        if not argument.startswith("--"):
            continue
        name, has_value, value = argument[2:].partition("=")
        if not has_value and position < len(arguments) and not arguments[position].startswith("--"):
            value = arguments[position]  # every Orca flag is a long one
            position += 1
        if name in ("on", "on-client"):
            raise AskError(f"orca --{name} acts on another computer")
        if name == "to" and value.startswith("bot:"):
            raise AskError(f"orca --to {value} mails a bot, which acts outside the repository")
        if name == "environment" and value != "local":
            raise AskError(f"orca --environment {value} runs on another Orca server")


def decision(command: str, cwd: str, project: str) -> str | None:
    """The reason to ask, or None to leave the command to the permission rules."""
    if "git" not in command and "orca" not in command:
        return None
    try:
        for words in segments(command):
            start = 0
            while start < len(words) and "=" in words[start] and not words[start].startswith("-"):
                start += 1  # leading variable assignments
            program = os.path.basename(words[start]) if start < len(words) else ""
            if program == "git":
                check_git(words[start + 1 :], cwd, project)
            elif program == "orca":
                check_orca(words[start + 1 :])
    except AskError as reason:
        return str(reason)
    return None


PROJECT = "/work/pulse"
SELF_TEST = (
    # (command, asks)
    ("git commit -m 'fix(api): set X-Frame-Options on every response'", False),
    ("git commit -m 'docs: mention --file, --template, -t and -F'", False),
    ('git commit -m "feat: x" -m "Co-Authored-By: Claude <noreply@anthropic.com>"', False),
    ("git commit -m \"$(cat <<'EOF'\nfeat: x\n\nmentions -F /etc/hosts\nEOF\n)\"", False),
    ("git commit -am 'quick fix'", False),
    ("git commit -F dist/commit-msg.txt", False),
    ("git commit --file=dist/commit-msg.txt", False),
    ("git commit -F -", False),
    ("git commit -t dist/template.txt", False),
    ("git merge --no-ff -m 'Merge the X-Forwarded-For fix' task-branch", False),
    ("git rebase main", False),
    ("git rebase -i main", False),
    ("git add -A", False),
    ("git status --short", False),
    ("git log -F --grep=x", False),  # -F is --fixed-strings for log, not a file
    ("ls -la", False),
    ("git commit -F /etc/hosts", True),
    ("git commit --file /etc/hosts", True),
    ("git commit --fil=/etc/hosts", True),
    ("git commit -aF /etc/hosts", True),
    ("git commit -F/etc/hosts", True),
    ("git commit -t/etc/hosts", True),
    ("git commit --te=../outside.txt", True),
    ("git commit -m ok -F ~/notes.txt", True),
    ('git commit -F "$HOME/notes.txt"', True),
    ("git commit -F dist/key.pem", True),
    ("git commit -F .env", True),
    ("git merge -F /etc/hosts task-branch", True),
    ("git rebase -x 'make test' main", True),
    ("git rebase --exec=true main", True),
    ("git rebase --ex true main", True),
    ("git rebase -ix true main", True),
    ("git add --pathspec-from-file=/etc/hosts", True),
    ("git restore --pathspec-from-file /etc/hosts", True),
    ("FOO=1 git commit -F /etc/hosts", True),
    ("git add x\ngit commit -F /etc/hosts", True),  # a newline separates commands
    ("git add x && git commit -F /etc/hosts", True),
    ("git -C .. commit -F x/msg.txt", True),
    ("git commit -m 'unterminated", True),
    # Orca: mail bodies are values (V6: a worker report saying --oneline waited)
    (
        "orca orchestration send --to dispatch:ctx_1 --type worker_done --subject done "
        "--body 'ran git log --oneline -3; the bottleneck ranking; both commits; --on'",
        False,
    ),
    ("orca orchestration ask --to dispatch:ctx_1 --subject 'bot: --on' --body x", False),
    ("orca orchestration task-list --environment local --ready", False),
    ("orca orchestration worker-start --spec-file s.md --worktree new-child --agent codex", False),
    ("orca orchestration send --to bot:helper --subject x --body y", True),
    ("orca orchestration send --to 'bot:helper' --subject x", True),
    ("orca orchestration send --to=bot:helper --subject x", True),
    ("orca orchestration send --on laptop --to term_1 --subject x", True),
    ("orca orchestration send --on-client laptop --to bot:1 --subject x", True),
    ("orca orchestration reply --id m1 --on server --body x", True),
    ("orca orchestration worker-start --on server --spec-file s.md --agent claude", True),
    ("orca orchestration task-list --environment staging", True),
    ("/Applications/Orca.app/Contents/Resources/bin/orca orchestration send --to bot:x", True),
)


def self_test() -> int:
    """Check the hook against its own table; exit 1 on any mismatch."""
    failures = [
        f"{'ask' if expected else 'no ask'} expected: {command!r} ({reason})"
        for command, expected in SELF_TEST
        for reason in [decision(command, PROJECT, PROJECT)]
        if (reason is not None) != expected
    ]
    for failure in failures:
        print(failure, file=sys.stderr)
    print(f"git_option_guard self-test: {len(SELF_TEST) - len(failures)}/{len(SELF_TEST)}")
    return 1 if failures else 0


def main() -> int:
    if sys.argv[1:] == ["--self-test"]:
        return self_test()
    try:
        event = json.load(sys.stdin)
        command = event["tool_input"]["command"] if event.get("tool_name") == "Bash" else None
        cwd = str(event.get("cwd") or os.getcwd())
    except (ValueError, KeyError, TypeError):
        reason: str | None = "unreadable hook input"
    else:
        if command is None:
            return 0
        project = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or cwd)
        reason = decision(str(command), cwd, project)
    if reason is None:
        return 0
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "ask",
                    "permissionDecisionReason": f"git option guard: {reason}",
                }
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
