"""What a user tells Pulse about a source file: field mapping and parsing options."""

from enum import StrEnum
from typing import Literal, Self
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from pulse.modules.event_logs.service import SourceFormat


class ValidationPolicy(StrEnum):
    # Any rejected record fails the whole import; nothing is published.
    STRICT = "strict"
    # Rejected records are reported (never dropped silently) and valid ones are published.
    PERMISSIVE = "permissive"


Encoding = Literal["utf-8", "utf-8-sig", "utf-16", "latin-1", "cp1252"]


class CsvOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    delimiter: str = Field(default=",", min_length=1, max_length=1)
    quote_char: str = Field(default='"', min_length=1, max_length=1)
    encoding: Encoding = "utf-8"


class FieldMapping(BaseModel):
    """Names of the source fields that hold each canonical attribute.

    For XES the defaults are the standard extension keys; trace attributes are addressed
    as ``case:<key>``.
    """

    model_config = ConfigDict(extra="forbid")

    case_id: str = Field(min_length=1, max_length=255)
    activity: str = Field(min_length=1, max_length=255)
    timestamp: str = Field(min_length=1, max_length=255)
    resource: str | None = Field(default=None, min_length=1, max_length=255)
    lifecycle: str | None = Field(default=None, min_length=1, max_length=255)
    attributes: list[str] = Field(default_factory=list, max_length=256)

    @model_validator(mode="after")
    def _each_field_has_one_role(self) -> Self:
        roles = [self.case_id, self.activity, self.timestamp, self.resource, self.lifecycle]
        names = [name for name in roles if name is not None] + self.attributes
        duplicates = sorted({name for name in names if names.count(name) > 1})
        if duplicates:
            msg = f"each source field may be mapped once; repeated: {', '.join(duplicates)}"
            raise ValueError(msg)
        return self

    def source_fields(self) -> list[str]:
        roles = [self.case_id, self.activity, self.timestamp, self.resource, self.lifecycle]
        return [name for name in roles if name is not None] + self.attributes


XES_DEFAULT_MAPPING = FieldMapping(
    case_id="case:concept:name",
    activity="concept:name",
    timestamp="time:timestamp",
    resource="org:resource",
    lifecycle="lifecycle:transition",
)


class IngestionOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dataset_name: str = Field(min_length=1, max_length=200)
    format: SourceFormat | None = Field(
        default=None, description="Declared format; must match the content. Detected if omitted."
    )
    csv: CsvOptions = Field(default_factory=CsvOptions)
    mapping: FieldMapping
    timestamp_format: str | None = Field(
        default=None,
        max_length=64,
        description="strftime pattern for non-ISO timestamps. ISO 8601 when omitted.",
    )
    assume_timezone: str | None = Field(
        default=None,
        max_length=64,
        description="IANA zone for timestamps without an offset. Without it they are rejected.",
    )
    policy: ValidationPolicy = ValidationPolicy.STRICT

    @field_validator("dataset_name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            msg = "dataset_name must not be blank"
            raise ValueError(msg)
        return value

    @field_validator("assume_timezone")
    @classmethod
    def _known_zone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                msg = f"unknown time zone {value!r}"
                raise ValueError(msg) from exc
        return value
