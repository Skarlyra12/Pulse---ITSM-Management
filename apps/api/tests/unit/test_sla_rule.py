"""Reading an SLA rule document (ADR-0049): against the hand-written fixtures and by hand.

Every expected value was worked out from the record, not copied from the program. The pinned
checksum is the SHA-256 of canonical bytes written by hand, taken with ``shasum``.
"""

import hashlib
import json
import tracemalloc
from pathlib import Path
from typing import Any

import pytest

from pulse.modules.organization.engine import (
    FORMAT,
    FORMAT_VERSION,
    Condition,
    Rule,
    RuleLimits,
    RuleRefused,
    read_canonical,
    read_rule,
)
from pulse.modules.organization.engine import rule as rule_module

SYNTHETIC = Path(__file__).resolve().parents[4] / "datasets" / "synthetic"
FIXTURES = SYNTHETIC / "sla-fixtures" / "rules"

DEFAULTS = RuleLimits(max_bytes=16_384, max_field_length=4_096)

# The document of ADR-0049, as written there.
P1 = b"""{"format": "pulse-sla-rule", "version": 1, "name": "P1 resolved within 4 hours",
 "applies_to": [{"attribute": "priority", "values": ["P1"]}],
 "start": {"activity": "Register incident"},
 "end": {"activity": "Resolve"},
 "within_seconds": 14400}"""

Answer = tuple[str, int | None, int | None, str | None]


def body(**changed: object) -> bytes:
    """A document that is accepted, with other values for some members. ``None`` leaves one out."""
    document: dict[str, object] = {
        "format": FORMAT,
        "version": 1,
        "name": "x",
        "applies_to": [],
        "start": {"activity": "A"},
        "end": {"activity": "B"},
        "within_seconds": 60,
    }
    document |= changed
    held = {name: value for name, value in document.items() if value is not None}
    return json.dumps(held).encode()


def raw(member: str, text: str) -> bytes:
    """The same document with the value of one member written by hand."""
    return body(**{member: "@"}).replace(b'"@"', text.encode())


def condition(attribute: str = "priority", *values: str) -> dict[str, object]:
    return {"attribute": attribute, "values": list(values or ("P1",))}


def refusal(document: bytes, limits: RuleLimits = DEFAULTS) -> Answer:
    with pytest.raises(RuleRefused) as raised:
        read_rule(document, limits)
    refused = raised.value
    return (refused.rule, refused.limit, refused.count, refused.position)


def expected_of(name: str) -> dict[str, Any]:
    text = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = json.loads(text)
    return expected


def folders(kind: str) -> list[str]:
    return sorted(folder.name for folder in FIXTURES.iterdir() if kind in expected_of(folder.name))


ACCEPTED, REFUSED = folders("accepted"), folders("refused")


# --- the hand-written fixtures -------------------------------------------------------------


def test_every_fixture_is_read_by_the_tests_below() -> None:
    assert (len(ACCEPTED), len(REFUSED)) == (10, 30)
    assert sorted(folder.name for folder in FIXTURES.iterdir()) == ACCEPTED + REFUSED


@pytest.mark.parametrize("name", REFUSED)
def test_a_refused_fixture_is_refused_with_its_answer(name: str) -> None:
    expected = expected_of(name)
    document = (FIXTURES / name / "rule.json").read_bytes()
    wanted = expected["refused"]

    assert refusal(document, RuleLimits(**expected["limits"])) == (
        wanted["rule"],
        wanted["limit"],
        wanted["count"],
        wanted["position"],
    )


@pytest.mark.parametrize("name", ACCEPTED)
def test_an_accepted_fixture_has_its_columns(name: str) -> None:
    expected = expected_of(name)
    limits, wanted = RuleLimits(**expected["limits"]), expected["accepted"]
    documents = sorted((FIXTURES / name).glob("rule*.json"))
    assert documents

    for document in documents:
        rule = read_rule(document.read_bytes(), limits)
        assert wanted["format_version"] == FORMAT_VERSION
        assert (len(rule.conditions), rule.within_seconds) == (
            wanted["conditions"],
            wanted["within_seconds"],
        )
        assert rule.checksum == hashlib.sha256(rule.canonical).hexdigest()
        assert read_canonical(rule.canonical, rule.name) == rule
        if "document" in wanted:
            assert rule.canonical.decode() == wanted["document"]


# --- the canonical document and the identity -----------------------------------------------


def test_the_document_of_the_record() -> None:
    rule = read_rule(P1, DEFAULTS)

    assert rule.canonical == (
        b'{"applies_to":[{"attribute":"priority","values":["P1"]}],"end":{"activity":"Resolve"},'
        b'"format":"pulse-sla-rule","start":{"activity":"Register incident"},"version":1,'
        b'"within_seconds":14400}'
    )
    assert rule == Rule(
        name="P1 resolved within 4 hours",
        canonical=rule.canonical,
        checksum="7061f1307c755953ca1d9228725d5898295b04066f3a8e1e45ae33fa5f31f990",
        conditions=(Condition("priority", ("P1",)),),
        start="Register incident",
        end="Resolve",
        within_seconds=14_400,
    )


def test_the_name_is_no_part_of_the_rule() -> None:
    one, other = read_rule(body(name="one"), DEFAULTS), read_rule(body(name="other"), DEFAULTS)

    assert (one.name, other.name) == ("one", "other")
    assert (one.canonical, one.checksum) == (other.canonical, other.checksum)


def test_conditions_and_values_are_in_the_order_of_their_bytes() -> None:
    # In UTF-8, U+FF5E is EF BD 9E and comes before U+1F600, which is F0 9F 98 80. In UTF-16 the
    # latter begins with D83D and would come first.
    written = [condition("\U0001f600"), condition("\uff5e", "é", "z", "Z")]
    rule = read_rule(body(applies_to=written), DEFAULTS)

    assert rule.conditions == (
        Condition("\uff5e", ("Z", "z", "é")),
        Condition("\U0001f600", ("P1",)),
    )
    assert "é".encode() in rule.canonical


def test_an_escape_and_the_character_itself_are_one_text() -> None:
    plain = raw("start", '{"activity":"é/\U0001f600"}')
    escaped = raw("start", r'{"activity":"\u00e9\/\ud83d\ude00"}')

    assert read_rule(plain, DEFAULTS) == read_rule(escaped, DEFAULTS)


def test_a_stored_rule_is_read_without_the_limits_of_an_import() -> None:
    values = [f"{number:02}{'v' * 5_000}" for number in range(50)]
    roomy = RuleLimits(max_bytes=1_000_000, max_field_length=10_000)
    document = body(applies_to=[condition("priority", *values)], start={"activity": "A" * 9_000})
    rule = read_rule(document, roomy)

    assert refusal(document)[0] == "too_large"
    assert read_canonical(rule.canonical, "x") == rule


@pytest.mark.parametrize(
    "document",
    [
        b"",
        b"[]",
        b"not json",
        P1,
        body(name=None),  # the members in another order, and white space
        read_rule(P1, DEFAULTS).canonical + b"\n",
        read_rule(P1, DEFAULTS).canonical.replace(b"P1", rb"\u00501"),
        read_rule(P1, DEFAULTS).canonical.replace(b":1,", b":2,"),
        read_rule(P1, DEFAULTS).canonical.replace(b"14400", b"0"),
        read_rule(P1, DEFAULTS).canonical.replace(b'["P1"]', b'["P2","P1"]'),
    ],
)
def test_bytes_that_are_no_canonical_document_are_an_internal_error(document: bytes) -> None:
    with pytest.raises(ValueError, match=r"^not a canonical rule document$") as raised:
        read_canonical(document, "x")

    assert raised.value.__context__ is None


# --- the order of the rules, and of the document -------------------------------------------


# Each document breaks the rule that it is listed under and, but for the first, a later one too.
LATER = {
    "same_activity": body(end={"activity": "A"}),
    "invalid_limit": body(end={"activity": "A"}, within_seconds=0),
    "duplicate_condition": body(
        end={"activity": "A"}, within_seconds=0, applies_to=[condition(), condition()]
    ),
    "too_many_values": body(
        end={"activity": "A"}, within_seconds=0, applies_to=[condition("p", *["v"] * 51)]
    ),
    "too_many_conditions": body(
        end={"activity": "A"}, within_seconds=0, applies_to=[condition("p", *["v"] * 51)] * 5
    ),
    "invalid_name": body(
        end={"activity": "A"},
        within_seconds=0,
        applies_to=[condition("p", *["v"] * 51)] * 5,
        name="",
    ),
    "unsupported_format": body(name="", version=2, within_seconds=0),
    "wrong_shape": body(name="", version=2, within_seconds="0"),
    "duplicate_member": raw("start", '{"activity":1,"activity":2}'),
    "not_json": body(version=2) + b"]",
}


@pytest.mark.parametrize("rule", LATER)
def test_the_first_rule_that_fails_answers(rule: str) -> None:
    assert refusal(LATER[rule])[0] == rule


def test_a_body_over_the_limit_is_not_read() -> None:
    limits = RuleLimits(max_bytes=10, max_field_length=4_096)

    assert refusal(b"\xff" * 11, limits) == ("too_large", 10, None, None)
    assert refusal(b"\xff" * 10, limits) == ("not_json", None, None, None)


def test_the_first_failure_in_the_order_of_the_text_answers() -> None:
    # Both activities are wrong. The members are written with the end first, then the start.
    end_first = (
        b'{"end":{"activity":""},"start":{"activity":""},"name":"","format":"pulse-sla-rule",'
        b'"version":1,"applies_to":[{"values":[""],"attribute":""}],"within_seconds":1}'
    )
    assert refusal(end_first) == ("invalid_name", 4_096, None, "/end/activity")

    values_first = (
        b'{"applies_to":[{"values":["a",""],"attribute":""}],"end":{"activity":""},'
        b'"start":{"activity":""},"name":"","format":"pulse-sla-rule","version":1,'
        b'"within_seconds":1}'
    )
    assert refusal(values_first) == ("invalid_name", 4_096, None, "/applies_to/0/values/1")

    format_first = body(format="x", version=2)
    version_first = format_first.replace(
        b'"format": "x", "version": 2', b'"version": 2, "format": "x"'
    )
    assert version_first != format_first
    assert refusal(format_first) == ("unsupported_format", None, None, "/format")
    assert refusal(version_first) == ("unsupported_format", None, None, "/version")


# --- each rule by hand ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "document",
    [
        b"",
        b"  ",
        b"{",
        b"[1,]",
        b'{"a":1,}',
        b'{"a" 1}',
        b"{1:2}",
        b"[1 2]",
        b"[1}",
        b"1 2",
        b"01",
        b"+1",
        b"1.",
        b".5",
        b"NaN",
        b"-Infinity",
        b"'a'",
        b'"a',
        b'"\x01"',
        rb'"\x"',
        rb'"\u12"',
        b"tru",
        b"truefalse",
        b"\xff",
        b"\xef\xbb\xbf" + P1,
        P1.decode().encode("utf-16"),
        P1 + P1,
        b"/**/" + P1,
    ],
)
def test_what_is_not_one_json_value(document: bytes) -> None:
    assert refusal(document) == ("not_json", None, None, None)


@pytest.mark.parametrize(
    "text",
    [
        "0",
        "-0.5e+3",
        '""',
        r'"\"\\\/\b\f\n\r\t\u0041\ud83d\ude00"',
        '" é \U0001f600 "',
        "true",
        " [ ] ",
        "\t{\r\n}",
        '[1,[2,[]],{"a":{"b":[null,false]},"c":"d"}]',
        '{"a":[{"b":1},{"b":2}],"":0}',
        "[1,]",
        "[,1]",
        "{,}",
        '{"a"}',
        '{"a":}',
        "[[]",
        "[]]",
        "nul",
        "1 1",
        "-",
        "1e",
        "\x0b1",
        "\xa01",
    ],
)
def test_the_reader_of_json_agrees_with_the_standard_library(text: str) -> None:
    def plain(value: Any) -> Any:
        if isinstance(value, rule_module._Object):
            return {name: plain(item) for name, item in value.members}
        if isinstance(value, rule_module._Number):
            return float(value.text)
        return [plain(item) for item in value] if isinstance(value, list) else value

    try:
        wanted = [json.loads(text, parse_int=float)]
    except ValueError:
        wanted = []

    assert [plain(value) for value in rule_module._parse(text.encode())] == wanted


def test_the_depth_of_a_document_has_no_limit_of_its_own() -> None:
    # Far deeper than the interpreter's own limit, and within the limit of bytes.
    depth = 8_000

    assert refusal(b"[" * depth + b"]" * depth) == ("wrong_shape", None, None, "")
    assert refusal(b"[" * depth) == ("not_json", None, None, None)
    deep = "[" * 4_000 + '{"a":1,"a":2}' + "]" * 4_000
    assert refusal(raw("name", f'{{"other":{deep}}}'))[0] == "duplicate_member"


def peak_of_reading(depth: int) -> tuple[int, int]:
    """The bytes of a body that is ``depth`` arrays deep with ``depth`` items in the innermost, and
    the peak of memory that reading it allocates."""
    document = ("[" * depth + ",".join("0" * depth) + "]" * depth).encode()
    limits = RuleLimits(max_bytes=262_144, max_field_length=4_096)
    tracemalloc.start()
    try:
        assert refusal(document, limits) == ("wrong_shape", None, None, "")
        return len(document), tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_nothing_is_built_that_grows_faster_than_the_bytes() -> None:
    # Four times the depth and the width: four times the memory, not sixteen.
    (small_bytes, small), (large_bytes, large) = peak_of_reading(2_048), peak_of_reading(8_192)

    assert (small_bytes, large_bytes) == (8_191, 32_767)
    assert large < 8 * small, (small, large)
    # Under four times the 77 bytes for each byte of the body that the reader was measured at.
    assert large < 300 * large_bytes, (small, large)


@pytest.mark.parametrize(
    ("document", "position"),
    [
        (b'{"name":1,"name":2}', ""),
        (b'{"name":1,"n\\u0061me":1}', ""),
        (raw("start", '{"activity":"A","activity":"A"}'), "/start"),
        (raw("applies_to", '[{},{"values":1,"values":2}]'), "/applies_to/1"),
        # Array indexes count as the format's own, also those under `values`.
        (
            raw("applies_to", '[{"attribute":"p","values":[[[{"a":1,"a":2}]]]}]'),
            "/applies_to/0/values/0/0/0",
        ),
        # Inside a member that the format does not have: its name is submitted, so it is cut off.
        (raw("start", '{"secret":{"a":1,"a":2}}'), "/start"),
        (raw("applies_to", '[{"secret":[{"a":1,"a":2}]}]'), "/applies_to/0"),
        (b'{"secret":[[{"a":1,"a":2}]]}', ""),
        # The first in the order of the text.
        (b'{"end":{"b":1,"b":2},"start":{"a":1,"a":2}}', "/end"),
    ],
)
def test_the_position_of_a_repeated_member(document: bytes, position: str) -> None:
    assert refusal(document) == ("duplicate_member", None, None, position)


@pytest.mark.parametrize(
    ("document", "position"),
    [
        (b"1", ""),
        (b"[]", ""),
        (b"{}", ""),
        (body(name=None), ""),
        (body(secret=1), ""),
        (body(format=1), "/format"),
        (body(version="1"), "/version"),
        (body(version=True), "/version"),
        (body(name=1), "/name"),
        (raw("name", "null"), "/name"),
        (body(applies_to={}), "/applies_to"),
        (body(applies_to=["priority"]), "/applies_to/0"),
        (body(applies_to=[condition(), {"attribute": "p"}]), "/applies_to/1"),
        (body(applies_to=[condition() | {"secret": 1}]), "/applies_to/0"),
        (body(applies_to=[{"attribute": 1, "values": ["v"]}]), "/applies_to/0/attribute"),
        (body(applies_to=[{"attribute": "p", "values": "v"}]), "/applies_to/0/values"),
        (body(applies_to=[{"attribute": "p", "values": []}]), "/applies_to/0/values"),
        (body(applies_to=[{"attribute": "p", "values": ["v", 1]}]), "/applies_to/0/values/1"),
        (body(start="A"), "/start"),
        (body(start={}), "/start"),
        (body(start={"activity": "A", "secret": 1}), "/start"),
        (body(end={"activity": ["B"]}), "/end/activity"),
        (body(within_seconds="60"), "/within_seconds"),
        (body(within_seconds=[60]), "/within_seconds"),
    ],
)
def test_the_position_of_a_wrong_shape(document: bytes, position: str) -> None:
    assert refusal(document) == ("wrong_shape", None, None, position)


@pytest.mark.parametrize("version", ["0", "-1", "2", "1.0", "1e0", "10"])
def test_only_version_1_written_as_1_is_read(version: str) -> None:
    wanted = ("unsupported_format", None, None, "/version")

    assert refusal(raw("version", version)) == wanted


NAMES = [
    ("name", "/name", 200),
    ("attribute", "/applies_to/0/attribute", 255),
    ("value", "/applies_to/0/values/0", 4_096),
    ("start", "/start/activity", 4_096),
    ("end", "/end/activity", 4_096),
]


def naming(kind: str, text: str) -> bytes:
    if kind == "attribute":
        return body(applies_to=[condition(text)])
    if kind == "value":
        return body(applies_to=[condition("p", text)])
    return body(**{kind: text if kind == "name" else {"activity": text}})


@pytest.mark.parametrize(("kind", "position", "limit"), NAMES)
def test_a_name_at_its_limit_and_one_character_above(kind: str, position: str, limit: int) -> None:
    # A character outside the first plane is one character, as it is for the import of a log.
    # Written as an escape it takes 12 bytes, so the limit of bytes is raised here.
    limits = RuleLimits(max_bytes=100_000, max_field_length=4_096)

    for letter in ("x", "\U0001f600"):
        read_rule(naming(kind, letter * limit), limits)
        answer = refusal(naming(kind, letter * (limit + 1)), limits)
        assert answer == ("invalid_name", limit, None, position)


@pytest.mark.parametrize(("kind", "position", "limit"), NAMES)
@pytest.mark.parametrize("text", ["", "a\x00b", "a\ud800", "\udc00a"])
def test_a_name_that_cannot_be_stored(kind: str, position: str, limit: int, text: str) -> None:
    assert refusal(naming(kind, text)) == ("invalid_name", limit, None, position)


@pytest.mark.parametrize("space", [" ", "\t", "\n", "\xa0", "\u2003"])
def test_white_space_that_the_import_of_a_log_would_remove(space: str) -> None:
    for kind, position in (("start", "/start/activity"), ("end", "/end/activity")):
        for text in (space, f"{space}Resolve", f"Resolve{space}"):
            assert refusal(naming(kind, text)) == ("invalid_name", 4_096, None, position)
        read_rule(naming(kind, f"Re{space}solve"), DEFAULTS)
    wanted = ("invalid_name", 4_096, None, "/applies_to/0/values/0")
    assert refusal(naming("value", space * 2)) == wanted
    # A value keeps the white space around it in the import, and a label is for people.
    kept = read_rule(naming("value", f"{space}P1"), DEFAULTS)
    assert kept.conditions[0].values == (f"{space}P1",)
    read_rule(naming("name", space), DEFAULTS)
    read_rule(naming("attribute", space), DEFAULTS)


def test_the_setting_of_the_field_length_is_the_limit_of_activities_and_values() -> None:
    limits = RuleLimits(max_bytes=16_384, max_field_length=5)

    read_rule(body(name="longer than five", start={"activity": "abcde"}), limits)
    for kind, position in (("start", "/start/activity"), ("value", "/applies_to/0/values/0")):
        assert refusal(naming(kind, "abcdef"), limits) == ("invalid_name", 5, None, position)


def test_conditions_at_the_limit_and_one_above() -> None:
    written = [condition(f"a{number}") for number in range(5)]

    assert len(read_rule(body(applies_to=written[:4]), DEFAULTS).conditions) == 4
    assert refusal(body(applies_to=written)) == ("too_many_conditions", 4, 5, None)


def test_values_at_the_limit_and_one_above() -> None:
    values = [f"v{number}" for number in range(52)]
    at_limit = [condition("a", *values[:50]), condition("b", *values[:50])]

    assert len(read_rule(body(applies_to=at_limit), DEFAULTS).conditions[1].values) == 50
    above = [condition("a"), condition("b", *values)]
    assert refusal(body(applies_to=above)) == ("too_many_values", 50, 52, "/applies_to/1")


def test_the_later_of_two_equal_texts_is_named() -> None:
    twice = [condition("a"), condition("b"), condition("a")]
    assert refusal(body(applies_to=twice)) == (
        "duplicate_condition",
        None,
        None,
        "/applies_to/2/attribute",
    )
    values = [condition("a", "x"), condition("b", "x", "y", "x")]
    assert refusal(body(applies_to=values)) == (
        "duplicate_condition",
        None,
        None,
        "/applies_to/1/values/2",
    )
    # An attribute and its value, or one value under two attributes, are no repetition.
    read_rule(body(applies_to=[condition("a", "a", "b"), condition("b", "a", "b")]), DEFAULTS)


def test_a_limit_that_is_no_whole_number_of_the_range() -> None:
    wanted = ("invalid_limit", 315_360_000, None, "/within_seconds")

    # The last has more digits than the interpreter converts.
    for written in ("0", "-0", "-60", "60.0", "6e1", "0.5", "315360001", "1" + "0" * 5_000):
        assert refusal(raw("within_seconds", written)) == wanted


def test_the_smallest_and_the_largest_limit() -> None:
    assert read_rule(body(within_seconds=1), DEFAULTS).within_seconds == 1
    assert read_rule(body(within_seconds=315_360_000), DEFAULTS).within_seconds == 315_360_000


def test_two_activities_that_differ_only_in_case_differ() -> None:
    read_rule(body(end={"activity": "a"}), DEFAULTS)

    assert refusal(body(end={"activity": "A"})) == ("same_activity", None, None, None)


# --- no submitted value leaves the reader --------------------------------------------------


PRIVATE = "Kept-Private"


@pytest.mark.parametrize(
    "document",
    [
        PRIVATE.encode(),
        PRIVATE.encode() + b"\xff",
        json.dumps({PRIVATE: {"a": 1}}).encode(),
        f'{{"{PRIVATE}":1,"{PRIVATE}":2}}'.encode(),
        raw("start", f'{{"{PRIVATE}":{{"a":1,"a":2}}}}'),
        body(format=PRIVATE),
        body(name=PRIVATE * 20),
        body(within_seconds=PRIVATE),
        body(applies_to=[condition(PRIVATE, PRIVATE, PRIVATE)]),
        body(start={"activity": PRIVATE}, end={"activity": PRIVATE}),
        body(start={"activity": f" {PRIVATE}"}),
    ],
)
def test_a_refusal_holds_no_submitted_value(document: bytes) -> None:
    with pytest.raises(RuleRefused) as raised:
        read_rule(document, DEFAULTS)
    refused = raised.value

    assert PRIVATE not in f"{refused!r} {refused.args} {vars(refused)}"
    # A decoding error would hold the whole body.
    assert refused.__context__ is None
    assert refused.__cause__ is None


def test_the_text_of_a_rule_holds_no_submitted_value() -> None:
    document = body(
        name=PRIVATE, applies_to=[condition(PRIVATE, PRIVATE)], start={"activity": PRIVATE}
    )

    assert PRIVATE not in repr(read_rule(document, DEFAULTS))
