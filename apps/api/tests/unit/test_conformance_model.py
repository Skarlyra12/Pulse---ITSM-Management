"""Reading a reference-model document (ADR-0044): against the hand fixtures and by hand.

Every expected value here was worked out from the record, not copied from the program. The two
pinned checksums are the SHA-256 of canonical bytes written by hand from the record's rules,
taken with ``shasum``.
"""

import json
import os
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from pulse.modules.conformance.engine import (
    FORMAT,
    FORMAT_VERSION,
    Machine,
    Model,
    ModelLimits,
    ModelRefused,
    read_canonical,
    read_document,
)
from pulse.modules.conformance.engine import model as model_module

FIXTURES = Path(__file__).resolve().parents[4] / "datasets" / "synthetic" / "conformance-fixtures"
SCENARIOS = FIXTURES.parent / "reference-models"

DEFAULTS = ModelLimits(
    max_bytes=262_144, max_blocks=1_000, max_depth=32, max_states=10_000, max_field_length=4_096
)

_FORMAT_TOKENS = {
    "format",
    "version",
    "name",
    "model",
    "activity",
    "sequence",
    "choice",
    "parallel",
    "repeat",
    "optional",
}

# The ITSM document of ADR-0044, as written there.
ITSM = b"""{"format": "pulse-process-model", "version": 1, "name": "Incident management",
 "model": {"sequence": [
   {"activity": "Register incident"}, {"activity": "Categorise"}, {"activity": "Assign to group"},
   {"optional": {"repeat": {"activity": "Reassign"}}}, {"optional": {"activity": "Escalate"}},
   {"activity": "Resolve"},
   {"optional": {"sequence": [{"activity": "Reopen"}, {"activity": "Resolve"}]}},
   {"activity": "Close"}]}}"""


def _fixtures(kind: str) -> list[str]:
    found = []
    for folder in sorted(FIXTURES.iterdir()):
        if folder.is_dir():
            expected = json.loads((folder / "expected.json").read_text())
            if kind in expected:
                found.append(folder.name)
    return found


def _read_fixture(name: str) -> tuple[bytes, ModelLimits, dict[str, Any]]:
    folder = FIXTURES / name
    expected = json.loads((folder / "expected.json").read_text())
    limits = ModelLimits(**expected["limits"]) if "limits" in expected else DEFAULTS
    return (folder / "model.json").read_bytes(), limits, expected


def _activity(name: str) -> dict[str, str]:
    return {"activity": name}


def _body(model: object, name: object = "x") -> bytes:
    document = {"format": FORMAT, "version": 1, "name": name, "model": model}
    return json.dumps(document, ensure_ascii=False).encode()


def _raw(model: str, name: str = '"x"') -> bytes:
    """A document whose model is written by hand, so that it can repeat a member."""
    return f'{{"format":"{FORMAT}","version":1,"name":{name},"model":{model}}}'.encode()


def _refusal(body: bytes, limits: ModelLimits = DEFAULTS) -> ModelRefused:
    with pytest.raises(ModelRefused) as raised:
        read_document(body, limits)
    return raised.value


def _answer(refused: ModelRefused) -> tuple[str, int | None, str | None, int | None, str | None]:
    return (refused.rule, refused.limit, refused.exceeded, refused.count, refused.position)


def _limits(**changed: int) -> ModelLimits:
    values = {
        "max_bytes": DEFAULTS.max_bytes,
        "max_blocks": DEFAULTS.max_blocks,
        "max_depth": DEFAULTS.max_depth,
        "max_states": DEFAULTS.max_states,
        "max_field_length": DEFAULTS.max_field_length,
    }
    return ModelLimits(**(values | changed))


def _states_after(machine: Machine, run: list[str]) -> int:
    state = machine.start
    for activity in run:
        following = machine.next(state, activity)
        assert following is not None, f"the model does not allow {run}"
        state = following
    return state


# --- the fixtures ------------------------------------------------------------------------------


@pytest.mark.parametrize("name", _fixtures("refused"))
def test_a_refused_fixture_is_refused_with_its_answer(name: str) -> None:
    body, limits, expected = _read_fixture(name)
    refused = expected["refused"]

    assert _answer(_refusal(body, limits)) == (
        refused["rule"],
        refused["limit"],
        refused["exceeded"],
        refused["count"],
        refused["position"],
    )


@pytest.mark.parametrize("name", _fixtures("model"))
def test_a_model_fixture_has_its_counts_states_and_canonical_form(name: str) -> None:
    body, limits, expected = _read_fixture(name)
    wanted = expected["model"]

    model = read_document(body, limits)

    assert model.name == wanted["name"]
    assert wanted["format_version"] == FORMAT_VERSION
    assert model.canonical == wanted["document"].encode()
    assert (model.blocks, model.activities, model.states, model.shortest_run) == (
        wanted["blocks"],
        wanted["activities"],
        wanted["states"],
        wanted["shortest_run"],
    )
    if "state_list" in wanted:
        _check_states(model, wanted)


def _check_states(model: Model, wanted: dict[str, Any]) -> None:
    """The fixture's built states, transitions and states against the model's."""
    letters = wanted.get("letters", {})
    if "transitions" in wanted:
        transitions = [(f, letters.get(a, a), t) for f, a, t in wanted["transitions"]]
    else:
        source, target = wanted["transitions_from"], wanted["transitions_to"]
        transitions = [(source, letters.get(a, a), target) for a in wanted["transition_activities"]]
    assert model.built_states == len(wanted["built_states"])
    assert model.transitions == len(transitions)

    machine = model.machine()
    state_of: dict[int, int] = {}  # built state of the fixture -> state of the machine
    for entry in wanted["state_list"]:
        state = _states_after(machine, [letters.get(a, a) for a in entry["beginning"]])
        assert machine.may_end(state) is entry["may_end"]
        for built in entry["built_states"]:
            state_of[built] = state
    assert len(set(state_of.values())) == len(wanted["state_list"]) == model.states
    assert {(state_of[f], a, state_of[t]) for f, a, t in transitions} == {
        (state, activity, after)
        for state in range(model.states)
        for activity, after in machine.allowed(state).items()
    }

    run = [letters.get(a, a) for a in wanted["a_shortest_run"]]
    assert len(run) == model.shortest_run
    assert machine.may_end(_states_after(machine, run))


# --- ADR-0044's own numbers, and the machine ----------------------------------------------------


def test_the_itsm_document_of_the_record() -> None:
    model = read_document(ITSM, DEFAULTS)

    assert (model.built_states, model.states, model.shortest_run) == (10, 9, 5)
    assert (model.blocks, model.activities) == (15, 8)


def test_the_machine_refuses_what_the_model_does_not_allow() -> None:
    model = read_document(_body({"sequence": [_activity("A"), _activity("B")]}), DEFAULTS)
    walk = model.machine()

    assert walk.start == 0
    assert walk.activities == ("A", "B")
    assert walk.next(walk.start, "B") is None
    assert walk.next(walk.start, "no such activity") is None
    assert not walk.may_end(walk.start)
    assert walk.may_end(_states_after(walk, ["A", "B"]))
    assert dict(walk.allowed(_states_after(walk, ["A", "B"]))) == {}


def test_activities_are_in_utf8_byte_order() -> None:
    names = ["\U0001f680", "\uffff", "b", "B", "é"]

    model = read_document(_body({"choice": [_activity(n) for n in names]}), DEFAULTS)

    assert model.machine().activities == ("B", "b", "é", "\uffff", "\U0001f680")


# --- identity -------------------------------------------------------------------------------

# The name is left out, blocks stay as written, and a string has exactly the record's escapes:
# written here by hand. A change of this value means that every stored model has another identity.
ESCAPES_CANONICAL = (
    rb'{"format":"pulse-process-model","model":{"activity":"a\"b\\c\td\ne\u001f"},"version":1}'
)
ESCAPES_CHECKSUM = "0bcdd1a2bcc7449f57fca82954fc237b00d5fff91903bb929a5cfff7745c5d75"

# The ITSM document. A change means that a model imported before has another checksum, and so
# another ID: the canonical form has changed, which needs a new format version and a record.
ITSM_CHECKSUM = "186ca2aa3c43e0a11677fdd7850b31e398cdb02d343e53fbea52ea2df6bc27e1"


def test_a_name_is_written_with_exactly_the_records_escapes_and_its_checksum_is_pinned() -> None:
    body = _raw(r'{"activity":"a\"b\\c\u0009d\u000Ae\u001F"}')

    model = read_document(body, DEFAULTS)

    assert model.canonical == ESCAPES_CANONICAL
    assert model.checksum == ESCAPES_CHECKSUM
    assert model.machine().activities == ('a"b\\c\td\ne\x1f',)


def test_the_checksum_of_the_itsm_model_is_pinned() -> None:
    assert read_document(ITSM, DEFAULTS).checksum == ITSM_CHECKSUM


def test_the_same_model_with_members_in_another_order_has_one_checksum() -> None:
    first = read_document(_body({"sequence": [_activity("A"), _activity("B")]}), DEFAULTS)
    other = read_document(
        b'{"model":{"sequence":[{"activity":"A"},{"activity":"B"}]},"name":"another",'
        b' "version":1,\n "format":"pulse-process-model"}',
        DEFAULTS,
    )

    assert (first.checksum, first.canonical) == (other.checksum, other.canonical)
    assert first.name == "x"
    assert other.name == "another"


@pytest.mark.parametrize(
    ("one", "another"),
    [
        (
            {"sequence": [_activity("A"), _activity("B")]},
            {"sequence": [{"sequence": [_activity("A")]}, _activity("B")]},
        ),
        (
            {"choice": [_activity("A"), _activity("B")]},
            {"choice": [_activity("B"), _activity("A")]},
        ),
        ({"choice": [_activity("A")]}, {"choice": [_activity("A"), _activity("A")]}),
    ],
)
def test_another_arrangement_of_blocks_is_another_model(one: object, another: object) -> None:
    first = read_document(_body(one), DEFAULTS)
    second = read_document(_body(another), DEFAULTS)

    assert first.checksum != second.checksum


def test_identity_and_states_do_not_depend_on_pythons_hash_seed() -> None:
    script = (
        "import json, sys\n"
        "from pulse.modules.conformance.engine import ModelLimits, read_document\n"
        "model = read_document(sys.argv[1].encode(), ModelLimits(262144, 1000, 32, 10000, 4096))\n"
        "machine = model.machine()\n"
        "print(model.checksum, model.built_states, model.states, model.shortest_run, [\n"
        "    (list(machine.allowed(s).items()), machine.may_end(s)) for s in range(model.states)\n"
        "])\n"
    )
    body = _body(
        {
            "parallel": [
                {"sequence": [_activity("A"), _activity("B")]},
                {"sequence": [_activity("A"), {"optional": _activity("C")}]},
                {"repeat": {"choice": [_activity("D"), _activity("E")]}},
            ]
        }
    ).decode()

    seen = {
        subprocess.run(  # noqa: S603
            [sys.executable, "-c", script, body],
            env={**os.environ, "PYTHONHASHSEED": seed},
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for seed in ("0", "1", "4242")
    }

    assert len(seen) == 1


# --- each limit at its value and one above ------------------------------------------------------


def test_bytes_at_the_limit_and_one_above() -> None:
    body = _body(_activity("A"))

    assert read_document(body, _limits(max_bytes=len(body))).blocks == 1
    assert _answer(_refusal(body, _limits(max_bytes=len(body) - 1))) == (
        "too_large",
        len(body) - 1,
        None,
        None,
        None,
    )


@pytest.mark.parametrize(
    ("name", "activity", "refused"),
    [
        ("n" * 200, "a" * 4096, None),
        ("n" * 201, "A", ("invalid_name", 200, None, None, "/name")),
        ("x", "a" * 4097, ("invalid_name", 4096, None, None, "/model/activity")),
        ("é" * 200, "\U0001f680" * 4096, None),  # characters, not bytes
    ],
)
def test_names_at_their_limits_and_one_above(
    name: str, activity: str, refused: tuple[object, ...] | None
) -> None:
    body = _body(_activity(activity), name)

    if refused is None:
        model = read_document(body, DEFAULTS)
        assert model.name == name
        assert model.machine().activities == (activity,)
    else:
        assert _answer(_refusal(body)) == refused


def test_blocks_at_the_limit_and_one_above() -> None:
    at = _body({"sequence": [_activity("A")] * 999})
    above = _body({"sequence": [_activity("A")] * 1000})

    assert read_document(at, DEFAULTS).blocks == 1000
    assert _answer(_refusal(above)) == ("too_many_blocks", 1000, None, 1001, None)


def _optional_chain(depth: int) -> dict[str, Any]:
    block: dict[str, Any] = _activity("A")
    for _ in range(depth - 1):
        block = {"optional": block}
    return block


def test_depth_at_the_limit_and_one_above() -> None:
    assert read_document(_body(_optional_chain(32)), DEFAULTS).blocks == 32
    assert _answer(_refusal(_body(_optional_chain(33)))) == (
        "too_deep",
        32,
        None,
        None,
        "/model" + "/optional" * 32,
    )


def test_lists_that_are_one_too_deep_are_refused_before_parsing() -> None:
    block: dict[str, Any] = _activity("A")
    for _ in range(31):
        block = {"sequence": [block]}
    assert read_document(_body(block), DEFAULTS).blocks == 32

    assert _answer(_refusal(_body({"sequence": [block]}))) == ("too_deep", 32, None, None, None)


@pytest.mark.parametrize(
    ("body", "rule"),
    [
        (b"[" * 65 + b"]" * 65, "wrong_shape"),  # 65 is not deeper than twice 32 plus one
        (b"[" * 66 + b"]" * 66, "too_deep"),
        (b'["' + b"[" * 100 + b'"]', "wrong_shape"),  # brackets in a string
        (b'["\\"' + b"[" * 100 + b'"]', "wrong_shape"),  # an escaped quote ends no string
        (b'["\\\\",' + b"[" * 100, "too_deep"),  # an escaped backslash: the string ends
        (b'"' + b"[" * 100, "not_json"),  # a string that never ends holds the rest
        (b"]" * 100 + b"[" * 66, "too_deep"),  # a bracket that closes nothing is not counted
    ],
)
def test_the_count_of_nesting_before_parsing(body: bytes, rule: str) -> None:
    assert _refusal(body).rule == rule


@pytest.mark.parametrize(
    "body",
    [
        _body(_optional_chain(500)),
        _raw("[" * 100_000 + "]" * 100_000),
        _raw('{"optional":' * 500 + '{"activity":"A"}' + "}" * 500),
        b"[" * 100_000,
    ],
)
def test_a_document_nested_very_deep_is_too_deep(body: bytes) -> None:
    assert _answer(_refusal(body)) == ("too_deep", 32, None, None, None)


# --- rule 2 and numbers -----------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"\xef\xbb\xbf" + _body(_activity("A")),  # RFC 8259 text has no byte order mark
        b"\xed\xa0\x80",  # an encoded surrogate is not UTF-8
        b'{"a":Infinity}',
        b'{"a":-Infinity}',
        b'{"a":01}',
        b'{"a":"\t"}',
    ],
)
def test_what_is_not_one_json_value(body: bytes) -> None:
    assert _answer(_refusal(body)) == ("not_json", None, None, None, None)


@pytest.mark.parametrize("version", ["1" * 5_000, "1e999999", "-1", "0", "1E0", "10e-1"])
def test_any_number_but_1_as_written_is_another_version(version: str) -> None:
    body = _body(_activity("A")).replace(b'"version": 1', f'"version": {version}'.encode())

    assert _answer(_refusal(body)) == ("unsupported_format", None, None, None, "/version")


# --- the order of the rules, and of the failures of one rule ------------------------------------


@pytest.mark.parametrize(
    ("body", "limits", "answer"),
    [
        (
            _raw('{"sequence":5,"sequence":[]}'),
            DEFAULTS,
            ("duplicate_member", None, None, None, "/model"),
        ),
        (
            _raw('{"sequence":[{"activity":""},{"activity":"B"}]}'),
            _limits(max_blocks=2),
            ("invalid_name", 4096, None, None, "/model/sequence/0/activity"),
        ),
        (
            _raw('{"optional":{"optional":{"optional":{"choice":[]}}}}'),
            _limits(max_depth=3),
            ("too_deep", 3, None, None, "/model/optional/optional/optional"),
        ),
        (
            _raw('{"repeat":{"optional":{"activity":"A"}}}'),
            _limits(max_states=1),
            ("empty_repetition", None, None, None, "/model"),
        ),
        (
            _raw('{"sequence":[{"activity":""},{"activity":""}]}'),
            DEFAULTS,
            ("invalid_name", 4096, None, None, "/model/sequence/0/activity"),
        ),
        (
            _raw('{"activity":""}', name='""'),
            DEFAULTS,
            ("invalid_name", 200, None, None, "/name"),
        ),
    ],
)
def test_the_earlier_rule_and_then_the_first_place_answer(
    body: bytes, limits: ModelLimits, answer: tuple[object, ...]
) -> None:
    assert _answer(_refusal(body, limits)) == answer


@pytest.mark.parametrize(
    ("body", "position"),
    [
        (_raw('{"activity":"A","Secret":{"a":1,"a":2}}'), "/model"),
        (_raw('{"activity":"A","Secret":[[{"a":1,"a":2}]]}'), "/model"),
        (_raw('{"sequence":{"Secret":{"a":1,"a":2}}}'), "/model/sequence"),
        (_raw('{"activity":{"Secret":{"a":1,"a":2}}}'), "/model/activity"),
        (_raw('[{"a":1,"a":2}]'), "/model/0"),
        (_raw('{"activity":"A"}', name='{"Secret":1,"Secret":2}'), "/name"),
    ],
)
def test_a_repeated_member_is_reported_through_the_formats_members_only(
    body: bytes, position: str
) -> None:
    assert _answer(_refusal(body)) == ("duplicate_member", None, None, None, position)


# --- no answer holds a submitted value ----------------------------------------------------------

SECRETS = [
    "Зарегистрировать инцидент",
    "受付を登録する",
    "تسجيل الحادث",
    'say "no" \\ now',
    "\U0001f680 launch",
    "ß" * 4096,
]


def _documents_that_name(secret: str) -> list[tuple[str, bytes, ModelLimits]]:
    s = json.dumps(secret, ensure_ascii=False)
    step = _activity(secret)
    pair = {"sequence": [step, step]}
    return [
        ("duplicate_member", _raw(f'{{"activity":{s},"activity":{s}}}'), DEFAULTS),
        ("duplicate_member", _raw(f'{{"activity":"A",{s}:{{{s}:1,{s}:2}}}}'), DEFAULTS),
        ("wrong_shape", _raw(f'{{"activity":{s},{s}:1}}'), DEFAULTS),
        ("wrong_shape", _raw(f"{{{s}:{s}}}"), DEFAULTS),
        ("unsupported_format", _body(step).replace(FORMAT.encode(), s[1:-1].encode()), DEFAULTS),
        ("invalid_name", _body(_activity(secret + "\x00"), secret[:200]), DEFAULTS),
        ("invalid_name", _body(step, secret[:100] + "x" * 201), DEFAULTS),
        ("too_many_blocks", _body(pair, secret[:200]), _limits(max_blocks=2)),
        ("too_deep", _body(pair, secret[:200]), _limits(max_depth=1)),
        ("empty_block", _body({"sequence": [step, {"choice": []}]}), DEFAULTS),
        ("empty_repetition", _body({"repeat": {"optional": step}}), DEFAULTS),
        ("too_many_states", _body(pair, secret[:200]), _limits(max_states=1)),
        ("too_many_states", _body(_repeated(step, 11), secret[:200]), DEFAULTS),  # its size
    ]


@pytest.mark.parametrize("secret", SECRETS, ids=lambda s: f"{s[:12]!r}-{len(s)}")
def test_no_answer_holds_a_submitted_value(secret: str) -> None:
    for rule, body, limits in _documents_that_name(secret):
        refused = _refusal(body, limits)

        assert refused.rule == rule
        assert refused.args == (rule,)
        assert refused.__context__ is None
        assert refused.__cause__ is None
        assert refused.exceeded in (None, "built_states", "transitions", "state_size")
        for token in (refused.position or "").split("/")[1:]:
            assert token in _FORMAT_TOKENS or token.isdigit()


def test_an_accepted_models_repr_holds_no_submitted_value() -> None:
    model = read_document(_body(_activity("Secret step"), "Secret name"), DEFAULTS)

    assert "Secret" not in repr(model)
    assert "Secret" not in repr(model.machine())


# --- rule 11 ----------------------------------------------------------------------------------


def _choice(prefix: str, count: int) -> dict[str, Any]:
    return {"choice": [_activity(f"{prefix}{i:02}") for i in range(count)]}


@pytest.mark.parametrize(
    ("model", "answer"),
    [
        # 41 transitions pass the limit of 40 at the first state, whose readings all reach one
        # state. A third built state follows only later: transitions are named.
        (
            {"sequence": [_choice("c", 41), _activity("z")]},
            ("too_many_states", 40, "transitions", None, None),
        ),
        # The third built state is reached by the second reading, long before the transitions.
        (
            {"sequence": [_activity("a"), _choice("c", 41)]},
            ("too_many_states", 2, "built_states", None, None),
        ),
        # The 41st reading is also the first to reach a third state: states are compared first.
        (
            {"choice": [*_choice("c", 40)["choice"], {"sequence": [_activity(n) for n in "yw"]}]},
            ("too_many_states", 2, "built_states", None, None),
        ),
    ],
)
def test_the_limit_that_the_walk_passes_first_is_named(
    model: object, answer: tuple[object, ...]
) -> None:
    assert _answer(_refusal(_body(model), _limits(max_states=2))) == answer


def test_fourteen_activities_in_parallel_have_too_many_built_states() -> None:
    model = {"parallel": [_activity(f"a{i:02}") for i in range(14)]}

    assert _answer(_refusal(_body(model))) == (
        "too_many_states",
        10_000,
        "built_states",
        None,
        None,
    )


def test_thirteen_choices_in_parallel_have_too_many_transitions() -> None:
    model = {"parallel": [_choice(f"p{i:02}-", 75) for i in range(13)]}

    assert _answer(_refusal(_body(model))) == (
        "too_many_states",
        200_000,
        "transitions",
        None,
        None,
    )


def test_one_reading_per_transition(monkeypatch: pytest.MonkeyPatch) -> None:
    # 2**13 = 8,192 built states inside the parallel part, then one for each of the 980 that
    # follow. Transitions: 13 * 2**12 = 53,248 inside, then 980.
    model = {
        "sequence": [
            {"parallel": [_activity(f"p{i:02}") for i in range(13)]},
            *(_activity(f"s{i:03}") for i in range(980)),
        ]
    }
    results: list[int] = []
    read: Callable[..., int] = model_module._Expressions.read

    def counting(expressions: object, expression: int, activity: int) -> int:
        results.append(read(expressions, expression, activity))
        return results[-1]

    monkeypatch.setattr(model_module._Expressions, "read", counting)

    accepted = read_document(_body(model), DEFAULTS)

    assert accepted.blocks == 995
    assert (accepted.built_states, accepted.transitions) == (9_172, 54_228)
    assert (accepted.states, accepted.shortest_run) == (9_172, 993)
    assert len(results) == 54_228
    assert model_module._NOTHING not in results  # no activity was tried that cannot begin


def test_a_long_sequence_of_optional_activities_needs_no_recursion() -> None:
    # After the j-th activity the rest of the sequence is left: 500 states, and from each one
    # transition per activity that is still to come.
    model = {"sequence": [{"optional": _activity(f"a{i:03}")} for i in range(499)]}

    accepted = read_document(_body(model), DEFAULTS)

    assert accepted.blocks == 999
    assert (accepted.states, accepted.shortest_run) == (500, 0)
    assert accepted.transitions == 499 * 500 // 2


# --- rule 11: the size of one expression (amendment of 2026-12-25) ----------------------------

# Twice the default block limit of 1,000.
TOO_LARGE_A_STATE = ("too_many_states", 2_000, "state_size", None, None)


def _branches(count: int) -> dict[str, Any]:
    """Parallel branches: the same first activity, then one of its own."""
    return {
        "parallel": [
            {"sequence": [_activity("Acknowledge"), _activity(f"Review {i:02}")]}
            for i in range(1, count + 1)
        ]
    }


def _repeated(block: object, times: int) -> object:
    for _ in range(times):
        block = {"repeat": block}
    return block


def _same_optionals(count: int) -> dict[str, Any]:
    return {"sequence": [{"optional": _activity("A")}] * count}


def _count_readings(monkeypatch: pytest.MonkeyPatch, most: int) -> list[int]:
    """The activity of each reading. A reading after the ``most`` expected fails the test before
    it is made, so that a limit that does not stop the walk builds nothing further."""
    made: list[int] = []
    read: Callable[..., int] = model_module._Expressions.read

    def counting(expressions: object, expression: int, activity: int) -> int:
        assert len(made) < most, "the walk was not stopped"
        made.append(activity)
        return read(expressions, expression, activity)

    monkeypatch.setattr(model_module._Expressions, "read", counting)
    return made


def _keep_expressions(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Every table of expressions that an import makes."""
    tables: list[Any] = []
    create: Callable[..., None] = model_module._Expressions.__init__

    def keeping(expressions: object, max_size: int) -> None:
        create(expressions, max_size)
        tables.append(expressions)

    monkeypatch.setattr(model_module._Expressions, "__init__", keeping)
    return tables


def _written_out_sizes(expressions: Any) -> list[int]:
    """The activity occurrences of each expression, counted through its parts, which are all
    numbered before it."""
    sizes: list[int] = []
    for kind, content in zip(expressions.kind, expressions.content, strict=True):
        if kind == "a":
            sizes.append(1)
        elif kind == "*":
            sizes.append(sizes[content])
        else:
            sizes.append(sum(sizes[part] for part in content or ()))
    return sizes


@pytest.mark.parametrize(
    ("branches", "readings"),
    [
        # With n branches the model's expression has size 2n. The first reading of Acknowledge
        # gives n alternatives of size 2n - 1, the second C(n, 2) of size 2n - 2.
        # 12: 276, then 1,452, then twelve Review readings of one alternative each, then
        # C(12, 3) = 220 alternatives of size 21: 4,620, at the 15th reading.
        (12, 15),
        # 16: 496, then 120 alternatives of size 30: 3,600, at the 2nd reading.
        (16, 2),
        # 30: 1,770, then 435 alternatives of size 58: 25,230, at the 2nd reading.
        (30, 2),
    ],
)
def test_branches_with_one_first_activity_are_refused_for_their_size(
    monkeypatch: pytest.MonkeyPatch, branches: int, readings: int
) -> None:
    made = _count_readings(monkeypatch, readings)
    tables = _keep_expressions(monkeypatch)

    assert _answer(_refusal(_body(_branches(branches)))) == TOO_LARGE_A_STATE
    assert len(made) == readings  # the last one is the refused one

    # Nothing above the limit was kept, and the size kept is that of the written expression.
    (expressions,) = tables
    assert expressions.size == _written_out_sizes(expressions)
    assert max(expressions.size) <= 2_000


def test_an_expression_above_the_limit_is_built_no_further(monkeypatch: pytest.MonkeyPatch) -> None:
    # 333 branches: the first reading would unite 333 alternatives of size 665. The fourth
    # passes 2,000, and the other 329 are never formed.
    formed: list[int] = []
    exchange: Callable[..., int] = model_module._Expressions._exchange

    def counting(expressions: object, parts: tuple[int, ...], place: int, read: int) -> int:
        formed.append(place)
        return exchange(expressions, parts, place, read)

    monkeypatch.setattr(model_module._Expressions, "_exchange", counting)

    assert _answer(_refusal(_body(_branches(333)))) == TOO_LARGE_A_STATE
    assert len(formed) == 4


@pytest.mark.parametrize(
    ("accepted", "largest", "refused", "readings_to_the_refusal"),
    [
        # What the record names. Nine such branches: C(9, 4) = 126 alternatives of size 14.
        # (Ten are the fixture refused-size-of-ten-branches.)
        (_branches(9), 1_764, _branches(10), 13),
        # A repetition doubles the size: ten give 1,024, eleven give 2,048 before any reading.
        (_repeated(_activity("A"), 10), 1_024, _repeated(_activity("A"), 11), 0),
        # n optional blocks of one activity: the first reading unites every later rest of the
        # sequence, n(n - 1)/2 in size.
        (_same_optionals(63), 1_953, _same_optionals(64), 1),
    ],
    ids=["branches", "repetitions", "optional-blocks"],
)
def test_what_the_size_limit_accepts_and_refuses(
    monkeypatch: pytest.MonkeyPatch,
    accepted: object,
    largest: int,
    refused: object,
    readings_to_the_refusal: int,
) -> None:
    with monkeypatch.context() as patch:
        tables = _keep_expressions(patch)
        read_document(_body(accepted), DEFAULTS)
    assert max(tables[0].size) == largest

    made = _count_readings(monkeypatch, readings_to_the_refusal)
    assert _answer(_refusal(_body(refused))) == TOO_LARGE_A_STATE
    assert len(made) == readings_to_the_refusal


# --- rule 10: the empty run through sequences, parallel blocks and repetitions ----------------


def _optional(name: str) -> dict[str, Any]:
    return {"optional": _activity(name)}


@pytest.mark.parametrize(
    "inner",
    [
        # Both parts may be left out, so the whole may be empty.
        {"parallel": [_optional("A"), _optional("B")]},
        {"sequence": [_optional("A"), _optional("B")]},
        # A repetition of what may be empty may be empty: the outer one is the first in the text.
        {"repeat": _optional("A")},
    ],
)
def test_a_repeat_of_what_has_the_empty_run_is_refused(inner: object) -> None:
    assert _answer(_refusal(_body({"repeat": inner}))) == (
        "empty_repetition",
        None,
        None,
        None,
        "/model",
    )


def test_a_repeat_of_a_sequence_with_one_part_that_must_occur_is_accepted() -> None:
    # The runs are one or more of "A, then perhaps B". With R = A.{ε|B}, the built states are
    # A.{ε|B}.R* (the start), {ε|B}.R* (after A) and R* (after B): A leads to the second from
    # all three, and B from the second to the third. No two have the same completions.
    model = read_document(
        _body({"repeat": {"sequence": [_activity("A"), _optional("B")]}}), DEFAULTS
    )

    assert (model.blocks, model.activities) == (5, 2)
    assert (model.built_states, model.transitions, model.states, model.shortest_run) == (3, 4, 3, 1)
    machine = model.machine()
    assert [(dict(machine.allowed(s)), machine.may_end(s)) for s in range(model.states)] == [
        ({"A": 1}, False),
        ({"A": 1, "B": 2}, True),
        ({"A": 1}, True),
    ]


def test_a_repeat_of_a_parallel_block_with_one_part_that_must_occur_is_accepted() -> None:
    # Each round needs A, so no round is empty, whatever becomes of B.
    model = read_document(
        _body({"repeat": {"parallel": [_activity("A"), _optional("B")]}}), DEFAULTS
    )

    assert (model.blocks, model.shortest_run) == (5, 1)


# --- a stored document, read again --------------------------------------------------------------


def _everything(model: Model) -> tuple[object, ...]:
    """Every member of a model but its name, the machine written out."""
    machine = model.machine()
    return (
        model.canonical,
        model.checksum,
        model.blocks,
        model.activities,
        model.built_states,
        model.transitions,
        model.states,
        model.shortest_run,
        machine.activities,
        machine.start,
        [(list(machine.allowed(s).items()), machine.may_end(s)) for s in range(model.states)],
    )


def _accepted_documents() -> list[Any]:
    documents = [(name, *_read_fixture(name)[:2]) for name in _fixtures("model")]
    scenarios = sorted(SCENARIOS.glob("*.json"))
    documents += [(path.name, path.read_bytes(), DEFAULTS) for path in scenarios]
    return [pytest.param(body, limits, id=name) for name, body, limits in documents]


def test_the_three_scenario_models_are_there_to_be_read() -> None:
    assert [path.name for path in sorted(SCENARIOS.glob("*.json"))] == [
        "itsm.json",
        "o2c.json",
        "onboarding.json",
    ]


@pytest.mark.parametrize(("body", "limits"), _accepted_documents())
def test_a_stored_document_is_the_model_that_was_imported(body: bytes, limits: ModelLimits) -> None:
    imported = read_document(body, limits)

    stored = read_canonical(imported.canonical, "another name")

    assert stored.name == "another name"
    assert _everything(stored) == _everything(imported)


@pytest.mark.parametrize(
    ("body", "raised"),
    [
        (_body({"sequence": [_activity("A")] * 1000}), _limits(max_blocks=1001)),
        (_body(_optional_chain(33)), _limits(max_depth=33)),
        (_body(_activity("a" * 4097)), _limits(max_field_length=4097)),
        (
            _body({"sequence": [_activity("a" * 4000)] * 70}),
            _limits(max_bytes=400_000),
        ),
        (
            _body({"parallel": [_activity(f"a{i:02}") for i in range(14)]}),
            _limits(max_states=20_000),
        ),
        # The size of one expression follows the block limit: 2,048 in the model's own, and up
        # to C(10, 5) alternatives of size 15 after a reading.
        (_body(_repeated(_activity("A"), 11)), _limits(max_blocks=1_024)),
        (_body(_branches(10)), _limits(max_blocks=2_000)),
    ],
    ids=[
        "blocks",
        "depth",
        "name-length",
        "bytes",
        "built-states",
        "size-of-own-expression",
        "size-after-a-reading",
    ],
)
def test_a_stored_document_is_read_under_no_limit(body: bytes, raised: ModelLimits) -> None:
    # Imported under a higher limit; under the defaults, a limit that was lowered since.
    _refusal(body, DEFAULTS)
    imported = read_document(body, raised)

    assert _everything(read_canonical(imported.canonical, "x")) == _everything(imported)


def _stored(model: str) -> bytes:
    return f'{{"format":"pulse-process-model","model":{model},"version":1}}'.encode()


# Written by hand from the record's rules: keys sorted, no space, é and / as themselves, and
# U+001F as a lowercase escape.
CANONICAL = _stored('{"sequence":[{"activity":"é/"},{"activity":"a\\u001f"}]}')


def test_the_canonical_document_written_by_hand_is_read() -> None:
    assert read_canonical(CANONICAL, "x").machine().activities == ("a\x1f", "é/")


@pytest.mark.parametrize(
    "document",
    [
        # Valid JSON for the same model, written in another way.
        b'{"model":{"activity":"Secret"},"format":"pulse-process-model","version":1}',
        CANONICAL.replace(b'"version":1', b'"version": 1'),
        CANONICAL + b"\n",
        CANONICAL.replace(b'"version":1', b'"name":"Secret","version":1'),
        CANONICAL.replace(b'"version":1', b'"version":1,"name":5'),
        CANONICAL.replace("é".encode(), b"\\u00e9"),
        CANONICAL.replace(b"/", b"\\/"),
        CANONICAL.replace(b"\\u001f", b"\\u001F"),
        CANONICAL.replace(b'"version":1', b'"version":1.0'),
        CANONICAL.replace(b'"version":1', b'"version":2'),
        CANONICAL.replace(b'"version":1', b'"version":1,"version":1'),
        CANONICAL.replace(b"pulse-process-model", b"Secret"),
        # Not a document at all.
        b"",
        b"Secret",
        b"[]",
        b"\xff",
        b"\xef\xbb\xbf" + CANONICAL,
        b'{"format":"pulse-process-model","version":1}',
        _stored('{"Secret":"A"}'),
        _stored('{"optional":' * 100_000),
        # Written as this module would write it, and accepted by no import.
        _stored('{"sequence":[]}'),
        _stored('{"repeat":{"optional":{"activity":"Secret"}}}'),
        _stored('{"activity":""}'),
        _stored('{"activity":"Secret\\u0000"}'),
        _stored('{"activity":"Secret\\ud800"}'),
    ],
)
def test_bytes_that_are_not_a_canonical_document_are_an_error_without_them(
    document: bytes,
) -> None:
    with pytest.raises(ValueError, match=r"^not a canonical model document$") as raised:
        read_canonical(document, "x")

    assert type(raised.value) is ValueError
    assert raised.value.args == ("not a canonical model document",)
    assert raised.value.__context__ is None
    assert raised.value.__cause__ is None


# --- a long sequence ------------------------------------------------------------------------


def test_a_sequence_of_999_activities_is_read_without_recursion() -> None:
    # 999 activities and the sequence: 1,000 blocks, the limit. The expression nests 999 deep;
    # one built state before each activity and one after the last.
    model = read_document(
        _body({"sequence": [_activity(f"a{i:03}") for i in range(999)]}), DEFAULTS
    )

    assert model.blocks == 1_000
    assert (model.built_states, model.transitions) == (1_000, 999)
    assert (model.states, model.shortest_run) == (1_000, 999)
    assert _everything(read_canonical(model.canonical, "x")) == _everything(model)
