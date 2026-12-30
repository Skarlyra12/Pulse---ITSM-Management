"""Runtime configuration.

All settings come from ``PULSE_*`` environment variables and are validated once, at
startup. There is deliberately no implicit ``.env`` lookup: Docker Compose sets the
variables for containers, and the Makefile exports the repository's root ``.env`` for
commands run on the host. Invalid configuration stops the process with a
message that names the offending variables but never echoes their values, because
those values can contain credentials.
"""

import tempfile
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import (
    Field,
    PostgresDsn,
    RedisDsn,
    SecretStr,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "PULSE_"

# Credentials used by the local Docker Compose stack. They are fine on a laptop and
# never acceptable in production.
DEVELOPMENT_PASSWORDS = frozenset({"pulse", "postgres", "password"})


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION = "production"


class LogFormat(StrEnum):
    CONSOLE = "console"
    JSON = "json"


class Mode(StrEnum):
    """How Pulse is exposed (ADR-0013)."""

    LOCAL = "local"  # single user on their own machine; everything allowed
    DEMO = "demo"  # anonymous public visitors; read-only


class ResourceNames(StrEnum):
    """How a recorded resource is shown: by its name or by a pseudonym (ADR-0048)."""

    RECORDED = "recorded"
    PSEUDONYMISED = "pseudonymised"


class ConfigurationError(RuntimeError):
    """Raised when the environment does not describe a valid configuration."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix=ENV_PREFIX,
        extra="ignore",
        frozen=True,
    )

    environment: Environment = Environment.DEVELOPMENT
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: LogFormat = LogFormat.CONSOLE
    database_url: PostgresDsn
    redis_url: RedisDsn
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=30)
    docs_enabled: bool = True
    mode: Mode = Mode.LOCAL
    # --- How resources are shown (ADR-0048). The key is a secret. Only the API needs it,
    # so its presence and length are checked where the API is created, not here.
    resource_names: ResourceNames = ResourceNames.RECORDED
    resource_pseudonym_key: SecretStr | None = None

    # --- Ingestion limits: every input is bounded before it is processed. -------------
    upload_dir: Path = Field(default_factory=lambda: Path(tempfile.gettempdir()) / "pulse-uploads")
    max_upload_bytes: int = Field(default=200 * 1024 * 1024, ge=1024)
    max_records: int = Field(default=2_000_000, ge=1)
    max_field_length: int = Field(default=4096, ge=16)
    max_nesting_depth: int = Field(default=16, ge=2, le=64)
    ingestion_lease_seconds: int = Field(default=300, ge=5)
    ingestion_max_attempts: int = Field(default=3, ge=1, le=10)
    # --- Recovery (ADR-0015): how often, and after how long, stuck work is picked up. ---
    reconcile_interval_seconds: int = Field(default=60, ge=5)
    reconcile_pending_seconds: int = Field(default=300, ge=0)
    orphan_upload_seconds: int = Field(default=3600, ge=60)
    # --- Discovery limits (ADR-0022): exceeding one is an error, never a smaller graph.
    discovery_max_events: int = Field(default=2_000_000, ge=1)
    discovery_max_activities: int = Field(default=5_000, ge=1)
    discovery_max_transitions: int = Field(default=100_000, ge=1)
    discovery_lease_seconds: int = Field(default=300, ge=5)
    discovery_max_attempts: int = Field(default=3, ge=1, le=10)
    provenance_timeout_ms: int = Field(default=5_000, ge=100, le=60_000)
    # --- Graph views (ADR-0025): the most one view may render; larger views are refused.
    graph_view_max_activities: int = Field(default=300, ge=1, le=5_000)
    graph_view_max_transitions: int = Field(default=1_500, ge=1, le=100_000)
    # --- Process analytics (ADR-0030): about 0.9 KiB per event at peak, measured; the
    # default keeps two concurrent jobs inside the worker's 3 GiB (resource budget).
    analytics_max_events: int = Field(default=1_000_000, ge=1)
    analytics_lease_seconds: int = Field(default=600, ge=5)
    analytics_max_attempts: int = Field(default=3, ge=1, le=10)
    # --- Process variants (ADR-0040). Like the analytics limit, this one only refuses: it is
    # not part of a result's identity. It stands once the benchmark has confirmed it.
    variants_max_events: int = Field(default=1_000_000, ge=1)
    variants_lease_seconds: int = Field(default=600, ge=5)
    variants_max_attempts: int = Field(default=3, ge=1, le=10)
    # Compared steps of one comparison (ADR-0041). Unlike the event limit it can change a result
    # (some variants stay unchecked), so it is part of a comparison's identity.
    variants_comparison_max_steps: int = Field(default=5_000_000, ge=1)
    # The budgets of a clustering (ADR-0042): the variants that take part, and the steps of one
    # variant. Both are part of a clustering's identity. The second also bounds a difference.
    # Both have a ceiling, so that a typo cannot start a computation that never ends: distances
    # grow with the square of the variants, and a difference, which any visitor can ask for, with
    # the square of the steps.
    variants_cluster_max_variants: int = Field(default=1_000, ge=1, le=10_000)
    variants_cluster_max_steps: int = Field(default=200, ge=1, le=1_000)
    # --- Reference models (ADR-0044): what an import accepts. They refuse only, so they are not
    # part of an identity. The bytes are the body limit of the import. The states are the built
    # states of the record's construction; transitions get twenty times as many.
    reference_model_max_bytes: int = Field(default=256 * 1024, ge=1, le=1024 * 1024)
    reference_model_max_blocks: int = Field(default=1_000, ge=1, le=10_000)
    reference_model_max_depth: int = Field(default=32, ge=1, le=64)
    reference_model_max_states: int = Field(default=10_000, ge=1, le=100_000)
    # --- Conformance checking (ADR-0046). Like the analytics limit, the event limit only
    # refuses: it is not part of a result's identity.
    conformance_max_events: int = Field(default=1_000_000, ge=1)
    # The rows of the deviation table of one result, counted before one is built. Also a limit
    # that only refuses: the job fails, nothing is cut, and no result within it changes.
    conformance_max_deviation_rows: int = Field(default=500_000, ge=1, le=10_000_000)
    conformance_lease_seconds: int = Field(default=600, ge=5)
    conformance_max_attempts: int = Field(default=3, ge=1, le=10)
    # The budgets of a check (ADR-0045): the pairs of one form and of one result, then the
    # size of one alignment search and of all of one result. They can change a result (a form
    # over a budget stays undetermined or unaligned), so all four are part of its identity.
    conformance_check_pairs_per_form: int = Field(default=100_000, ge=1, le=10_000_000)
    conformance_check_pairs_per_result: int = Field(default=10_000_000, ge=1, le=100_000_000)
    conformance_alignment_size_per_form: int = Field(default=1_000_000, ge=1, le=100_000_000)
    conformance_alignment_size_per_result: int = Field(default=20_000_000, ge=1, le=1_000_000_000)
    # --- Organisational analyses and SLA evaluations (ADR-0050). Refusals only: none is part
    # of a result's identity. The event limit, the lease and the attempts hold for both kinds
    # of job; the resources and the pairs are those of one analysis.
    organization_max_events: int = Field(default=1_000_000, ge=1)
    organization_max_resources: int = Field(default=5_000, ge=1, le=50_000)
    organization_max_pairs: int = Field(default=100_000, ge=1, le=1_000_000)
    organization_lease_seconds: int = Field(default=600, ge=5)
    organization_max_attempts: int = Field(default=3, ge=1, le=10)
    sla_rule_max_bytes: int = Field(default=16 * 1024, ge=1, le=256 * 1024)

    @model_validator(mode="after")
    def _enforce_conformance_budgets(self) -> Self:
        for per_form, per_result, name in (
            (
                self.conformance_check_pairs_per_form,
                self.conformance_check_pairs_per_result,
                "CONFORMANCE_CHECK_PAIRS",
            ),
            (
                self.conformance_alignment_size_per_form,
                self.conformance_alignment_size_per_result,
                "CONFORMANCE_ALIGNMENT_SIZE",
            ),
        ):
            if per_form > per_result:
                msg = (
                    f"{ENV_PREFIX}{name}_PER_FORM must not be greater than "
                    f"{ENV_PREFIX}{name}_PER_RESULT"
                )
                raise ValueError(msg)
        return self

    @field_validator("database_url", mode="before")
    @classmethod
    def _use_psycopg3_driver(cls, value: object) -> object:
        """Accept plain ``postgresql://`` URLs and pin the psycopg 3 driver.

        Pulse uses psycopg 3 for both the async API engine and the sync engines
        (Alembic, workers); any other driver would silently change behaviour.
        """
        if not isinstance(value, str):
            return value
        scheme, separator, rest = value.partition("://")
        if not separator:
            return value
        if scheme in {"postgres", "postgresql"}:
            return f"postgresql+psycopg://{rest}"
        if scheme != "postgresql+psycopg":
            msg = "use a postgresql:// or postgresql+psycopg:// URL (Pulse runs on psycopg 3)"
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _enforce_demo_safety(self) -> Self:
        # Release blocker RB-1: the docs page loads third-party assets, so the public demo
        # may not serve it until those assets are self-hosted.
        if self.mode is Mode.DEMO and self.docs_enabled:
            msg = f"{ENV_PREFIX}DOCS_ENABLED must be false when {ENV_PREFIX}MODE is 'demo'"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> Self:
        if self.environment is not Environment.PRODUCTION:
            return self
        problems: list[str] = []
        if self.log_format is not LogFormat.JSON:
            problems.append(f"{ENV_PREFIX}LOG_FORMAT must be 'json' in production")
        database_passwords = {host["password"] for host in self.database_url.hosts()}
        if database_passwords & (DEVELOPMENT_PASSWORDS | {None, ""}):
            problems.append(f"{ENV_PREFIX}DATABASE_URL uses a missing or development-only password")
        if problems:
            raise ValueError("; ".join(problems))
        return self


def load_settings() -> Settings:
    """Build settings from the environment, converting failures to ``ConfigurationError``."""
    try:
        return Settings()
    except ValidationError as exc:
        reasons = []
        for error in exc.errors(include_input=False, include_url=False):
            location = "".join(str(part) for part in error["loc"][:1]).upper()
            variable = f"{ENV_PREFIX}{location}" if location else "settings"
            reasons.append(f"{variable}: {error['msg']}")
        # `from None` drops the original ValidationError, whose text includes input values.
        raise ConfigurationError("Invalid configuration. " + "; ".join(reasons)) from None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, loaded on first use."""
    return load_settings()
