from collections.abc import Callable

import pytest
from pydantic import ValidationError

from pulse.config import (
    ConfigurationError,
    Environment,
    LogFormat,
    ResourceNames,
    Settings,
    load_settings,
)

SettingsFactory = Callable[..., Settings]


def test_plain_postgresql_urls_are_pinned_to_psycopg3(make_settings: SettingsFactory) -> None:
    settings = make_settings(database_url="postgresql://u:p@db:5432/pulse")

    assert str(settings.database_url) == "postgresql+psycopg://u:p@db:5432/pulse"


@pytest.mark.parametrize("scheme", ["postgresql+asyncpg", "postgresql+psycopg2"])
def test_other_postgresql_drivers_are_rejected(make_settings: SettingsFactory, scheme: str) -> None:
    with pytest.raises(ValidationError, match="psycopg 3"):
        make_settings(database_url=f"{scheme}://u:p@db/pulse")


@pytest.mark.parametrize("timeout", [0, -1, 31])
def test_readiness_timeout_must_be_positive_and_bounded(
    make_settings: SettingsFactory, timeout: float
) -> None:
    with pytest.raises(ValidationError, match="readiness_timeout_seconds"):
        make_settings(readiness_timeout_seconds=timeout)


def test_variant_settings_have_the_documented_defaults(make_settings: SettingsFactory) -> None:
    settings = make_settings()

    assert settings.variants_max_events == 1_000_000
    assert settings.variants_lease_seconds == 600
    assert settings.variants_max_attempts == 3
    assert settings.variants_comparison_max_steps == 5_000_000
    assert settings.variants_cluster_max_variants == 1_000
    assert settings.variants_cluster_max_steps == 200


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("variants_max_events", 0),
        ("variants_lease_seconds", 4),
        ("variants_max_attempts", 0),
        ("variants_max_attempts", 11),
        ("variants_comparison_max_steps", 0),
        ("variants_cluster_max_variants", 0),
        ("variants_cluster_max_steps", 0),
        ("variants_cluster_max_variants", 10_001),
        ("variants_cluster_max_steps", 1_001),
    ],
)
def test_variant_settings_are_bounded(
    make_settings: SettingsFactory, name: str, value: int
) -> None:
    with pytest.raises(ValidationError, match=name):
        make_settings(**{name: value})


def test_the_largest_cluster_budgets_are_accepted(make_settings: SettingsFactory) -> None:
    settings = make_settings(variants_cluster_max_variants=10_000, variants_cluster_max_steps=1_000)

    assert settings.variants_cluster_max_variants == 10_000
    assert settings.variants_cluster_max_steps == 1_000


def test_variant_settings_are_read_from_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PULSE_VARIANTS_MAX_EVENTS", "12345")
    monkeypatch.setenv("PULSE_VARIANTS_LEASE_SECONDS", "30")
    monkeypatch.setenv("PULSE_VARIANTS_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("PULSE_VARIANTS_COMPARISON_MAX_STEPS", "77")
    monkeypatch.setenv("PULSE_VARIANTS_CLUSTER_MAX_VARIANTS", "33")
    monkeypatch.setenv("PULSE_VARIANTS_CLUSTER_MAX_STEPS", "44")

    settings = load_settings()

    assert (settings.variants_max_events, settings.variants_lease_seconds) == (12345, 30)
    assert settings.variants_max_attempts == 2
    assert settings.variants_comparison_max_steps == 77
    assert settings.variants_cluster_max_variants == 33
    assert settings.variants_cluster_max_steps == 44


def test_reference_model_settings_have_the_documented_defaults(
    make_settings: SettingsFactory,
) -> None:
    settings = make_settings()

    assert settings.reference_model_max_bytes == 262_144
    assert settings.reference_model_max_blocks == 1_000
    assert settings.reference_model_max_depth == 32
    assert settings.reference_model_max_states == 10_000


@pytest.mark.parametrize(
    ("name", "ceiling"),
    [
        ("reference_model_max_bytes", 1_048_576),
        ("reference_model_max_blocks", 10_000),
        ("reference_model_max_depth", 64),
        ("reference_model_max_states", 100_000),
    ],
)
def test_reference_model_settings_are_bounded(
    make_settings: SettingsFactory, name: str, ceiling: int
) -> None:
    assert getattr(make_settings(**{name: ceiling}), name) == ceiling
    for refused in (0, ceiling + 1):
        with pytest.raises(ValidationError, match=name):
            make_settings(**{name: refused})


def test_reference_model_settings_are_read_from_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PULSE_REFERENCE_MODEL_MAX_BYTES", "1024")
    monkeypatch.setenv("PULSE_REFERENCE_MODEL_MAX_BLOCKS", "12")
    monkeypatch.setenv("PULSE_REFERENCE_MODEL_MAX_DEPTH", "7")
    monkeypatch.setenv("PULSE_REFERENCE_MODEL_MAX_STATES", "99")

    settings = load_settings()

    assert settings.reference_model_max_bytes == 1024
    assert settings.reference_model_max_blocks == 12
    assert settings.reference_model_max_depth == 7
    assert settings.reference_model_max_states == 99


def test_conformance_settings_have_the_documented_defaults(
    make_settings: SettingsFactory,
) -> None:
    settings = make_settings()

    assert settings.conformance_max_events == 1_000_000
    assert settings.conformance_max_deviation_rows == 500_000
    assert settings.conformance_lease_seconds == 600
    assert settings.conformance_max_attempts == 3
    assert settings.conformance_check_pairs_per_form == 100_000
    assert settings.conformance_check_pairs_per_result == 10_000_000
    assert settings.conformance_alignment_size_per_form == 1_000_000
    assert settings.conformance_alignment_size_per_result == 20_000_000


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("conformance_max_events", 0),
        ("conformance_max_deviation_rows", 0),
        ("conformance_max_deviation_rows", 10_000_001),
        ("conformance_lease_seconds", 4),
        ("conformance_max_attempts", 0),
        ("conformance_max_attempts", 11),
        ("conformance_check_pairs_per_form", 0),
        ("conformance_check_pairs_per_form", 10_000_001),
        ("conformance_check_pairs_per_result", 0),
        ("conformance_check_pairs_per_result", 100_000_001),
        ("conformance_alignment_size_per_form", 0),
        ("conformance_alignment_size_per_form", 100_000_001),
        ("conformance_alignment_size_per_result", 0),
        ("conformance_alignment_size_per_result", 1_000_000_001),
    ],
)
def test_conformance_settings_are_bounded(
    make_settings: SettingsFactory, name: str, value: int
) -> None:
    with pytest.raises(ValidationError, match=name):
        make_settings(**{name: value})


@pytest.mark.parametrize("value", [1, 10_000_000])
def test_the_ends_of_the_deviation_row_limit_are_accepted(
    make_settings: SettingsFactory, value: int
) -> None:
    settings = make_settings(conformance_max_deviation_rows=value)

    assert settings.conformance_max_deviation_rows == value


def test_the_largest_conformance_budgets_are_accepted(make_settings: SettingsFactory) -> None:
    settings = make_settings(
        conformance_check_pairs_per_form=10_000_000,
        conformance_check_pairs_per_result=100_000_000,
        conformance_alignment_size_per_form=100_000_000,
        conformance_alignment_size_per_result=1_000_000_000,
    )

    assert settings.conformance_check_pairs_per_result == 100_000_000
    assert settings.conformance_alignment_size_per_result == 1_000_000_000


@pytest.mark.parametrize("kind", ["conformance_check_pairs", "conformance_alignment_size"])
def test_a_budget_of_a_form_above_that_of_a_result_is_refused(
    make_settings: SettingsFactory, kind: str
) -> None:
    equal = make_settings(**{f"{kind}_per_form": 50, f"{kind}_per_result": 50})
    assert getattr(equal, f"{kind}_per_form") == 50

    with pytest.raises(ValidationError, match=f"{kind.upper()}_PER_FORM must not be greater"):
        make_settings(**{f"{kind}_per_form": 51, f"{kind}_per_result": 50})


def test_conformance_settings_are_read_from_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PULSE_CONFORMANCE_MAX_EVENTS", "12345")
    monkeypatch.setenv("PULSE_CONFORMANCE_MAX_DEVIATION_ROWS", "6789")
    monkeypatch.setenv("PULSE_CONFORMANCE_LEASE_SECONDS", "30")
    monkeypatch.setenv("PULSE_CONFORMANCE_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("PULSE_CONFORMANCE_CHECK_PAIRS_PER_FORM", "11")
    monkeypatch.setenv("PULSE_CONFORMANCE_CHECK_PAIRS_PER_RESULT", "22")
    monkeypatch.setenv("PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_FORM", "33")
    monkeypatch.setenv("PULSE_CONFORMANCE_ALIGNMENT_SIZE_PER_RESULT", "44")

    settings = load_settings()

    assert (settings.conformance_max_events, settings.conformance_lease_seconds) == (12345, 30)
    assert settings.conformance_max_deviation_rows == 6789
    assert settings.conformance_max_attempts == 2
    assert settings.conformance_check_pairs_per_form == 11
    assert settings.conformance_check_pairs_per_result == 22
    assert settings.conformance_alignment_size_per_form == 33
    assert settings.conformance_alignment_size_per_result == 44


def test_organization_settings_have_the_documented_defaults(
    make_settings: SettingsFactory,
) -> None:
    settings = make_settings()

    assert settings.organization_max_events == 1_000_000
    assert settings.organization_max_resources == 5_000
    assert settings.organization_max_pairs == 100_000
    assert settings.organization_lease_seconds == 600
    assert settings.organization_max_attempts == 3
    assert settings.sla_rule_max_bytes == 16_384


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("organization_max_events", 0),
        ("organization_max_resources", 0),
        ("organization_max_resources", 50_001),
        ("organization_max_pairs", 0),
        ("organization_max_pairs", 1_000_001),
        ("organization_lease_seconds", 4),
        ("organization_max_attempts", 0),
        ("organization_max_attempts", 11),
        ("sla_rule_max_bytes", 0),
        ("sla_rule_max_bytes", 262_145),
    ],
)
def test_organization_settings_are_bounded(
    make_settings: SettingsFactory, name: str, value: int
) -> None:
    with pytest.raises(ValidationError, match=name):
        make_settings(**{name: value})


def test_the_largest_organization_limits_are_accepted(make_settings: SettingsFactory) -> None:
    settings = make_settings(
        organization_max_resources=50_000,
        organization_max_pairs=1_000_000,
        sla_rule_max_bytes=262_144,
    )

    assert settings.organization_max_resources == 50_000
    assert settings.organization_max_pairs == 1_000_000
    assert settings.sla_rule_max_bytes == 262_144


def test_organization_settings_are_read_from_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PULSE_ORGANIZATION_MAX_EVENTS", "12345")
    monkeypatch.setenv("PULSE_ORGANIZATION_MAX_RESOURCES", "11")
    monkeypatch.setenv("PULSE_ORGANIZATION_MAX_PAIRS", "22")
    monkeypatch.setenv("PULSE_ORGANIZATION_LEASE_SECONDS", "30")
    monkeypatch.setenv("PULSE_ORGANIZATION_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("PULSE_SLA_RULE_MAX_BYTES", "1024")

    settings = load_settings()

    assert (settings.organization_max_events, settings.organization_lease_seconds) == (12345, 30)
    assert settings.organization_max_resources == 11
    assert settings.organization_max_pairs == 22
    assert settings.organization_max_attempts == 2
    assert settings.sla_rule_max_bytes == 1024


def test_resources_are_recorded_and_there_is_no_key_by_default(
    make_settings: SettingsFactory,
) -> None:
    settings = make_settings()

    assert settings.resource_names is ResourceNames.RECORDED
    assert settings.resource_pseudonym_key is None


def test_resource_settings_are_read_and_the_key_is_not_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = "-".join(["made", "up"] * 5)  # put together here: no key stands in the file
    monkeypatch.setenv("PULSE_RESOURCE_NAMES", "pseudonymised")
    monkeypatch.setenv("PULSE_RESOURCE_PSEUDONYM_KEY", key)

    settings = load_settings()

    assert settings.resource_names is ResourceNames.PSEUDONYMISED
    assert settings.resource_pseudonym_key is not None
    assert settings.resource_pseudonym_key.get_secret_value() == key
    assert key not in repr(settings)
    assert key not in str(settings.model_dump())


def test_an_unknown_way_to_show_resources_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PULSE_RESOURCE_NAMES", "hidden-value")

    with pytest.raises(ConfigurationError, match="PULSE_RESOURCE_NAMES") as refused:
        load_settings()

    assert "hidden-value" not in str(refused.value)


def test_production_requires_json_logs(make_settings: SettingsFactory) -> None:
    with pytest.raises(ValidationError, match="LOG_FORMAT must be 'json'"):
        make_settings(
            environment=Environment.PRODUCTION,
            log_format=LogFormat.CONSOLE,
            database_url="postgresql://pulse:a-real-secret@db/pulse",
        )


@pytest.mark.parametrize(
    "database_url",
    ["postgresql://pulse:pulse@db/pulse", "postgresql://pulse@db/pulse"],
    ids=["development-password", "no-password"],
)
def test_production_rejects_development_or_missing_database_password(
    make_settings: SettingsFactory, database_url: str
) -> None:
    with pytest.raises(ValidationError, match="development-only password"):
        make_settings(
            environment=Environment.PRODUCTION,
            log_format=LogFormat.JSON,
            database_url=database_url,
        )


def test_production_accepts_a_hardened_configuration(make_settings: SettingsFactory) -> None:
    settings = make_settings(
        environment=Environment.PRODUCTION,
        log_format=LogFormat.JSON,
        database_url="postgresql://pulse:a-real-secret@db/pulse",
    )

    assert settings.environment is Environment.PRODUCTION


def test_load_settings_reads_prefixed_environment_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PULSE_DATABASE_URL", "postgresql://u:p@envhost/pulse")
    monkeypatch.setenv("PULSE_READINESS_TIMEOUT_SECONDS", "5")

    settings = load_settings()

    assert settings.database_url.hosts()[0]["host"] == "envhost"
    assert settings.readiness_timeout_seconds == 5


def test_load_settings_names_missing_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PULSE_REDIS_URL")

    with pytest.raises(ConfigurationError, match="PULSE_REDIS_URL: Field required"):
        load_settings()


def test_configuration_errors_never_echo_values(monkeypatch: pytest.MonkeyPatch) -> None:
    marker = "hunter2-do-not-log"
    monkeypatch.setenv("PULSE_DATABASE_URL", f"postgresql+asyncpg://admin:{marker}@db/pulse")

    with pytest.raises(ConfigurationError) as raised:
        load_settings()

    assert "PULSE_DATABASE_URL" in str(raised.value)
    assert marker not in str(raised.value)
    assert raised.value.__cause__ is None
    assert raised.value.__suppress_context__
