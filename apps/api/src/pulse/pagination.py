"""Opaque keyset-pagination cursors, shared by every paginated endpoint.

A cursor encodes the sort key of the last item of a page. Clients pass it back
unchanged; it is not a stable public format.
"""

import base64
import binascii
import json
from http import HTTPStatus
from typing import Any

from pulse.errors import PulseError


class InvalidCursorError(PulseError):
    status = HTTPStatus.BAD_REQUEST
    title = "Invalid cursor"
    code = "invalid-cursor"


def encode_cursor(key: list[Any]) -> str:
    raw = json.dumps(key, separators=(",", ":"), default=str)
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def decode_cursor(token: str, length: int) -> list[Any]:
    try:
        key = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
    except (ValueError, binascii.Error) as exc:
        raise InvalidCursorError("The cursor is not one this API issued.") from exc
    if (
        not isinstance(key, list)
        or len(key) != length
        or any(isinstance(part, str) and "\x00" in part for part in key)
    ):
        raise InvalidCursorError("The cursor is not one this API issued.")
    return key
