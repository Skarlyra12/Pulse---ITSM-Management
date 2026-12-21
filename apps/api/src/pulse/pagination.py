"""Opaque keyset-pagination cursors, shared by every paginated endpoint.

A cursor encodes the sort key of the last item of a page, and the *scope* it was issued
for: the list (resource and parameters, such as a case filter) and the version of that
list's sort contract. Clients pass it back unchanged; it is not a stable public format.

A cursor is accepted only by the list that issued it. One presented to another list, to
the same list with other parameters, or after the sort contract changed, is refused with
``cursor-mismatch`` instead of being reinterpreted. Cursors in an earlier format are
refused with ``invalid-cursor``.
"""

import base64
import binascii
import hashlib
import json
from http import HTTPStatus
from typing import Any

from pulse.errors import PulseError

CURSOR_FORMAT = 2  # 1 was an unscoped JSON list (Phases 01-02 before review 02)
INT32_MAX = 2_147_483_647  # the largest value of an ``Integer`` column
_INT64_MIN, _INT64_MAX = -(2**63), 2**63 - 1  # PostgreSQL ``bigint``: SQL refuses more


class InvalidCursorError(PulseError):
    status = HTTPStatus.BAD_REQUEST
    title = "Invalid cursor"
    code = "invalid-cursor"


class CursorMismatchError(PulseError):
    status = HTTPStatus.BAD_REQUEST
    title = "Cursor issued for another list"
    code = "cursor-mismatch"


def cursor_scope(name: str, *parameters: object) -> str:
    """A list's identity: its name and sort-contract version (``"model-activities/1"``),
    then every parameter that shapes it. JSON keeps ``None`` and ``""`` apart."""
    return json.dumps([name, *(None if p is None else str(p) for p in parameters)])


def _tag(scope: str) -> str:
    return hashlib.sha256(scope.encode()).hexdigest()[:16]


def encode_cursor(key: list[Any], *, scope: str) -> str:
    payload = {"v": CURSOR_FORMAT, "s": _tag(scope), "k": key}
    raw = json.dumps(payload, separators=(",", ":"), default=str)
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(token: str, length: int, *, scope: str) -> list[Any]:
    try:
        payload = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    except (ValueError, binascii.Error, RecursionError) as exc:  # RecursionError: deep nesting
        raise InvalidCursorError("The cursor is not one this API issued.") from exc
    if not isinstance(payload, dict) or payload.get("v") != CURSOR_FORMAT:
        raise InvalidCursorError(
            "The cursor is not one this API issues; request the first page again."
        )
    if payload.get("s") != _tag(scope):
        raise CursorMismatchError(
            "The cursor was issued for another list, filter or sort order; request the "
            "first page again."
        )
    key = payload.get("k")
    if (
        not isinstance(key, list)
        or len(key) != length
        or any(isinstance(part, str) and "\x00" in part for part in key)
        or any(isinstance(part, int) and not _INT64_MIN <= part <= _INT64_MAX for part in key)
    ):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return key
