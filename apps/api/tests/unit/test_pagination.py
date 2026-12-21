"""Scoped keyset cursors (review finding F-10)."""

import base64
import json

import pytest

from pulse.pagination import (
    CursorMismatchError,
    InvalidCursorError,
    cursor_scope,
    decode_cursor,
    encode_cursor,
)

ACTIVITIES = cursor_scope("model-activities/1", "model-a", None)


def test_a_cursor_round_trips_within_its_scope() -> None:
    token = encode_cursor([7], scope=ACTIVITIES)

    assert decode_cursor(token, 1, scope=ACTIVITIES) == [7]


@pytest.mark.parametrize(
    "other",
    [
        cursor_scope("model-transitions/1", "model-a"),  # another list
        cursor_scope("model-activities/1", "model-b", None),  # another model
        cursor_scope("model-activities/1", "model-a", "start"),  # another filter
        cursor_scope("model-activities/2", "model-a", None),  # another sort contract
    ],
)
def test_a_cursor_is_refused_by_any_other_list(other: str) -> None:
    token = encode_cursor([7], scope=ACTIVITIES)

    with pytest.raises(CursorMismatchError):
        decode_cursor(token, 1, scope=other)


def test_none_and_empty_parameters_are_different_scopes() -> None:
    assert cursor_scope("dataset-events/1", "d", None) != cursor_scope("dataset-events/1", "d", "")


def test_a_cursor_in_the_earlier_unscoped_format_is_refused_not_reinterpreted() -> None:
    legacy = base64.urlsafe_b64encode(json.dumps([7]).encode()).decode().rstrip("=")

    with pytest.raises(InvalidCursorError, match="first page"):
        decode_cursor(legacy, 1, scope=ACTIVITIES)


def test_the_scope_is_not_readable_from_the_token() -> None:
    token = encode_cursor([7], scope=cursor_scope("dataset-events/1", "secret-case"))
    payload = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode()

    assert "secret-case" not in payload


@pytest.mark.parametrize(
    "document",
    [
        "[" * 100_000,  # nested arrays, never closed
        "[" * 100_000 + "]" * 100_000,  # nested arrays, closed
        '{"v":2,"k":' + "[" * 100_000 + "]" * 100_000 + "}",  # nested inside a payload
    ],
)
def test_a_deeply_nested_cursor_is_refused_not_a_server_error(document: str) -> None:
    token = base64.urlsafe_b64encode(document.encode()).decode().rstrip("=")

    with pytest.raises(InvalidCursorError) as refused:
        decode_cursor(token, 1, scope=ACTIVITIES)
    assert refused.value.status == 400
    assert refused.value.code == "invalid-cursor"


@pytest.mark.parametrize("value", [2**63, 2**64, -(2**63) - 1])
def test_an_integer_outside_64_bits_is_refused(value: int) -> None:
    token = encode_cursor([value], scope=ACTIVITIES)
    with pytest.raises(InvalidCursorError) as refused:
        decode_cursor(token, 1, scope=ACTIVITIES)
    assert str(value) not in str(refused.value)


@pytest.mark.parametrize("value", [0, 2**31, 2**63 - 1, -(2**63)])
def test_an_integer_inside_64_bits_is_accepted(value: int) -> None:
    token = encode_cursor([value], scope=ACTIVITIES)
    assert decode_cursor(token, 1, scope=ACTIVITIES) == [value]
