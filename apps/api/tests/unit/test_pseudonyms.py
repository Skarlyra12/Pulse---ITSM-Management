"""The label of a resource (ADR-0048): the code and its scope, the refusal to start without a
key, and the operation that says which of the two is in force.

The three expected codes were made with ``openssl`` and ``bc``, not with the code under test.
With ``k`` the made-up key below, ``id`` the dataset's ID as 32 hex digits and ``name`` the
recorded name:

    { printf 'pulse-resource-pseudonym/1\\0'; printf '%s' "$id" | xxd -r -p; printf '%s' "$name"; }
    | openssl dgst -sha256 -hmac "$k"

The first 15 hex digits of that digest are its first 60 bits. Written in base 32
(``echo "obase=32; ibase=16; <digits in upper case>" | bc``) as twelve digits, and each digit
read from Crockford's alphabet ``0123456789ABCDEFGHJKMNPQRSTVWXYZ``, they give the code.
"""

import re
import uuid
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from pulse.celery_app import create_celery_app
from pulse.config import ConfigurationError, Mode, ResourceNames, Settings, load_settings
from pulse.main import create_app
from pulse.pseudonyms import resource_label

SettingsFactory = Callable[..., Settings]

# Made up and put together here: no key stands in the file.
KEY = "-".join(["made", "up"] * 5)
OTHER_KEY = "-".join(["not", "real"] * 6)

FIRST = uuid.UUID("00000000-0000-4000-8000-000000000001")
SECOND = uuid.UUID("00000000-0000-4000-8000-000000000002")

CODE = re.compile(r"R-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}")


def pseudonymised(make_settings: SettingsFactory, key: str | None = KEY) -> Settings:
    return make_settings(
        resource_names=ResourceNames.PSEUDONYMISED,
        resource_pseudonym_key=None if key is None else SecretStr(key),
    )


@pytest.mark.parametrize(
    ("dataset", "name", "code"),
    [
        # first 60 bits 3087e074cf90993; base 32 digits 06 02 03 30 00 29 06 15 18 02 12 19
        (FIRST, "Service Desk L1", "R-623Y-0X6F-J2CK"),
        # the same name in another dataset: 5fe114de7f53576;
        # digits 11 31 16 17 09 23 19 31 10 13 11 22
        (SECOND, "Service Desk L1", "R-BZGH-9QKZ-ADBP"),
        # a name beyond ASCII, hashed as UTF-8: c2786f9d9400d28;
        # digits 24 09 28 06 31 07 12 20 00 03 09 08
        (FIRST, "Équipe réseau", "R-R9W6-Z7CM-0398"),
    ],
)
def test_a_code_is_the_first_60_bits_of_a_keyed_hash(
    make_settings: SettingsFactory, dataset: uuid.UUID, name: str, code: str
) -> None:
    assert resource_label(pseudonymised(make_settings), dataset, name) == code


def test_a_resource_keeps_its_code_and_its_dataset_and_key_scope_it(
    make_settings: SettingsFactory,
) -> None:
    settings = pseudonymised(make_settings)
    names = ["Sales", "sales", "Sales ", "Warehouse"]

    codes = [resource_label(settings, FIRST, name) for name in names]

    assert codes == [resource_label(pseudonymised(make_settings), FIRST, name) for name in names]
    assert len(set(codes)) == len(names)
    assert all(code is not None and CODE.fullmatch(code) for code in codes)
    assert set(codes).isdisjoint(resource_label(settings, SECOND, name) for name in names)
    changed = pseudonymised(make_settings, OTHER_KEY)
    assert set(codes).isdisjoint(resource_label(changed, FIRST, name) for name in names)


def test_a_missing_resource_stays_missing(make_settings: SettingsFactory) -> None:
    for settings in (make_settings(), pseudonymised(make_settings)):
        assert resource_label(settings, FIRST, None) is None
        assert resource_label(settings, None, None) is None


def test_recorded_names_are_sent_as_recorded(make_settings: SettingsFactory) -> None:
    assert resource_label(make_settings(), None, "Sales") == "Sales"
    assert resource_label(make_settings(), FIRST, "Sales") == "Sales"


def test_without_the_dataset_or_the_key_the_name_is_never_sent(
    make_settings: SettingsFactory,
) -> None:
    for settings, dataset in (
        (pseudonymised(make_settings), None),
        (pseudonymised(make_settings, None), FIRST),
    ):
        with pytest.raises(RuntimeError) as refused:
            resource_label(settings, dataset, "Sales")
        assert "Sales" not in str(refused.value)


@pytest.mark.parametrize("key", [None, "", KEY[:31]], ids=["absent", "empty", "31-characters"])
def test_the_api_does_not_start_without_a_long_enough_key(
    make_settings: SettingsFactory, capsys: pytest.CaptureFixture[str], key: str | None
) -> None:
    with pytest.raises(ConfigurationError, match="PULSE_RESOURCE_PSEUDONYM_KEY") as refused:
        create_app(pseudonymised(make_settings, key))

    output = capsys.readouterr()
    if key:
        assert key not in str(refused.value)
        assert key not in output.out + output.err


def test_a_key_of_32_characters_is_enough(make_settings: SettingsFactory) -> None:
    create_app(pseudonymised(make_settings, KEY[:32]))


def test_recorded_names_need_no_key(make_settings: SettingsFactory) -> None:
    create_app(make_settings(resource_names=ResourceNames.RECORDED))


def test_the_worker_loads_its_settings_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PULSE_RESOURCE_NAMES", "pseudonymised")

    settings = load_settings()
    create_celery_app(settings)

    assert settings.resource_names is ResourceNames.PSEUDONYMISED
    assert settings.resource_pseudonym_key is None


@pytest.mark.parametrize("mode", [Mode.LOCAL, Mode.DEMO])
@pytest.mark.parametrize("names", list(ResourceNames))
def test_the_presentation_operation_says_which_is_in_force(
    make_settings: SettingsFactory, names: ResourceNames, mode: Mode
) -> None:
    settings = make_settings(
        resource_names=names,
        resource_pseudonym_key=SecretStr(KEY),
        mode=mode,
        docs_enabled=mode is Mode.LOCAL,
    )

    response = TestClient(create_app(settings)).get("/api/v1/presentation")

    assert response.status_code == 200
    assert response.json() == {"resource_names": names.value}
    assert KEY not in response.text


def test_the_presentation_operation_is_a_read_without_parameters(
    make_settings: SettingsFactory,
) -> None:
    operations = create_app(make_settings()).openapi()["paths"]["/api/v1/presentation"]

    assert list(operations) == ["get"]
    assert "parameters" not in operations["get"]
    assert "requestBody" not in operations["get"]
