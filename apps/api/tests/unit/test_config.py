from collections.abc import Callable

import pytest
from pydantic import ValidationError

from pulse.config import ConfigurationError, Environment, LogFormat, Settings, load_settings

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
