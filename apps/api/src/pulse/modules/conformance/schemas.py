"""HTTP contract of conformance checking: the reference models.

Times are UTC. A stored model is its summary and the block of its canonical document. Every list is
``items`` and ``next_cursor``.
"""

import json
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from pulse.errors import ProblemDetail
from pulse.modules.conformance import models as rows
from pulse.modules.conformance import service

# --- the refusal of a document ---------------------------------------------------------------

RefusalRule = Literal[
    "not_json",
    "duplicate_member",
    "wrong_shape",
    "unsupported_format",
    "invalid_name",
    "too_many_blocks",
    "too_deep",
    "empty_block",
    "empty_repetition",
    "too_many_states",
]
# Whose limit ``limit`` is, for ``too_many_states``. A further limit of that rule is one more value.
ExceededLimit = Literal["built_states", "transitions"]


class ReferenceModelProblem(ProblemDetail):
    """Why a document is refused (ADR-0044, rules 2 to 11). No member holds a submitted value."""

    rule: RefusalRule
    limit: int | None = Field(description="The limit that was passed. Null for a rule without one.")
    exceeded: ExceededLimit | None = Field(
        description="For `too_many_states`: which limit `limit` is. Null for every other rule."
    )
    count: int | None = Field(description="For `too_many_blocks`: the number of blocks.")
    position: str | None = Field(
        description="A JSON Pointer (RFC 6901) to the value that breaks the rule, cut back to the "
        'format\'s own members; `""` is the whole document. Null for a rule without one.'
    )


# --- the blocks of a model -------------------------------------------------------------------


class _Block(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActivityBlock(_Block):
    activity: str


class SequenceBlock(_Block):
    sequence: list["Block"]


class ChoiceBlock(_Block):
    choice: list["Block"]


class ParallelBlock(_Block):
    parallel: list["Block"]


class RepeatBlock(_Block):
    repeat: "Block"


class OptionalBlock(_Block):
    optional: "Block"


type Block = (
    ActivityBlock | SequenceBlock | ChoiceBlock | ParallelBlock | RepeatBlock | OptionalBlock
)

for _kind in (SequenceBlock, ChoiceBlock, ParallelBlock, RepeatBlock, OptionalBlock):
    _kind.model_rebuild()


# --- reference models ------------------------------------------------------------------------


class ReferenceModelSummary(BaseModel):
    id: uuid.UUID
    name: str = Field(description="A label, given by the first import of this content.")
    format_version: int
    blocks: int = Field(description="The blocks of the model, activities included.")
    activities: int = Field(description="Distinct activity names.")
    states: int = Field(description="The states of the model's runs (ADR-0044).")
    shortest_run: int = Field(description="The fewest steps of any run.")
    checksum: str = Field(description="SHA-256 of the canonical document.")
    created_at: datetime

    @classmethod
    def of(cls, model: rows.ReferenceModel) -> "ReferenceModelSummary":
        return cls(**_summary(model))


def _summary(model: rows.ReferenceModel) -> dict[str, Any]:
    return {
        "id": model.id,
        "name": model.name,
        "format_version": model.format_version,
        "blocks": model.blocks,
        "activities": model.activities,
        "states": model.states,
        "shortest_run": model.shortest_run,
        "checksum": model.checksum,
        "created_at": model.created_at,
    }


class ReferenceModel(ReferenceModelSummary):
    model: Block = Field(description="The block of the canonical document, as it was written.")
    submitted_sha256: str = Field(
        description="SHA-256 of the body of the first import, as it was sent."
    )
    results: int = Field(description="Stored results that name the model.")
    live_jobs: int = Field(description="Pending or running jobs that name the model.")
    deletable: bool = Field(description="Nothing names the model, so it can be deleted.")

    @classmethod
    def detailed(cls, detail: service.ModelDetail) -> "ReferenceModel":
        model, usage = detail.model, detail.usage
        return cls.model_validate(
            {
                **_summary(model),
                "model": json.loads(model.document)["model"],
                "submitted_sha256": model.submitted_sha256,
                "results": usage.results,
                "live_jobs": usage.live_jobs,
                "deletable": usage.deletable,
            }
        )


class ReferenceModelPage(BaseModel):
    items: list[ReferenceModelSummary]
    next_cursor: str | None
