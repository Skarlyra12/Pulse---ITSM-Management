"""How a recorded resource is shown: by its name or by its pseudonym (ADR-0048).

``PULSE_RESOURCE_NAMES`` decides it once, for the whole deployment. Every schema that sends
a resource calls :func:`resource_label` where it is built from a row; no other code decides
it. Pseudonyms are not anonymity: other fields of a log can still hold names.
"""

import hashlib
import hmac
import uuid
from collections.abc import Callable
from functools import partial
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from pulse.config import ResourceNames, Settings
from pulse.dependencies import get_app_settings

# The shortest key with which the API starts while names are pseudonymised.
MIN_KEY_LENGTH = 32

# What the code is for and which derivation made it, so that the same key used for anything
# else, or a later derivation, cannot give the same bytes.
_DERIVATION = b"pulse-resource-pseudonym/1\x00"
_CROCKFORD_BASE32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
_CODE_CHARACTERS = 12  # 60 bits
_GROUP = 4

# A recorded name, or none, to the label that is sent.
ResourceLabel = Callable[[str | None], str | None]


def resource_label(
    settings: Settings, dataset_id: uuid.UUID | None, name: str | None
) -> str | None:
    """The label of one resource of one dataset. A missing resource stays missing.

    ``dataset_id`` is needed only for a pseudonym, so a caller reads it only then. Without
    it, or without the key, this raises: it never falls back to the name.
    """
    if name is None:
        return None
    if settings.resource_names is ResourceNames.RECORDED:
        return name
    key = settings.resource_pseudonym_key
    if dataset_id is None or key is None:
        msg = "a pseudonym needs the dataset and the key"
        raise RuntimeError(msg)
    return _pseudonym(key.get_secret_value(), dataset_id, name)


def resource_labels(settings: Settings, dataset_id: uuid.UUID | None) -> ResourceLabel:
    """:func:`resource_label` for the rows of one dataset."""
    return partial(resource_label, settings, dataset_id)


def _pseudonym(key: str, dataset_id: uuid.UUID, name: str) -> str:
    message = _DERIVATION + dataset_id.bytes + name.encode()
    digest = hmac.new(key.encode(), message, hashlib.sha256).digest()
    bits = int.from_bytes(digest[:8]) >> 4  # the first 60 bits
    code = "".join(
        _CROCKFORD_BASE32[(bits >> (5 * place)) & 31]
        for place in reversed(range(_CODE_CHARACTERS))
    )
    return "R-" + "-".join(code[at : at + _GROUP] for at in range(0, _CODE_CHARACTERS, _GROUP))


# --- which of the two is in force -------------------------------------------------------------


class Presentation(BaseModel):
    """How this deployment shows what was recorded."""

    resource_names: ResourceNames = Field(
        description="`recorded`: a resource is shown by its name. `pseudonymised`: by a code "
        "that is the same on every answer about one dataset. Pseudonyms are not anonymity: "
        "other fields of a log can still hold names."
    )


router = APIRouter(prefix="/api/v1", tags=["presentation"])


@router.get("/presentation", summary="How this deployment shows resources")
async def get_presentation(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> Presentation:
    return Presentation(resource_names=settings.resource_names)
