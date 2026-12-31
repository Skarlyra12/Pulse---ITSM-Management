"""SLA rules against real PostgreSQL: import, refusal, list, deletion and contract (ADR-0049,
ADR-0050).

Expected values come from the hand fixtures in ``datasets/synthetic/sla-fixtures``, never from the
program's own output.
"""

import hashlib
import json
import uuid
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError
from test_conformance_models import PROBLEM, _until_a_session_waits_for
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    SYNTHETIC,
    import_dataset,
)
from test_ingestion_api import MAPPING
from test_organization import (
    JOB,
    Env,
    compare_recorded,
    environment,
    get,
    pages,
    refused,
    rows,
    run,
    scalar,
    stored_row,
)

from pulse.config import Settings
from pulse.leasing import Outcome
from pulse.modules.organization.models import SlaRule

pytestmark = pytest.mark.integration

RULES = "/api/v1/sla-rules"
RULE = RULES + "/{rule_id}"
DATASET_SLA = "/api/v1/datasets/{dataset_id}/sla"
RULE_FIXTURES = SYNTHETIC / "sla-fixtures" / "rules"
TINY_RULES = SYNTHETIC / "sla-fixtures" / "tiny"

Import = Callable[..., uuid.UUID]


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


@pytest.fixture
def tiny(import_dataset: Import) -> uuid.UUID:  # noqa: F811
    return import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING)


def tiny_rule(name: str = "rule-p1-within-4h.json") -> bytes:
    return (TINY_RULES / name).read_bytes()


def import_rule(env: Env, body: bytes) -> Any:
    return env.api.call("POST", RULES, content=body)


def imported_rule(env: Env, body: bytes) -> dict[str, Any]:
    response = import_rule(env, body)
    assert response.status_code in (200, 201), response.text
    rule: dict[str, Any] = response.json()
    return rule


def delete_rule(env: Env, rule_id: str) -> Any:
    return env.api.call("DELETE", RULE, RULE.format(rule_id=rule_id))


def request_evaluation(env: Env, dataset: uuid.UUID, rule_id: str, **kwargs: Any) -> Any:
    return env.api.call(
        "POST",
        DATASET_SLA,
        DATASET_SLA.format(dataset_id=dataset),
        content=json.dumps({"rule_id": rule_id}),
        **kwargs,
    )


def evaluation_requested(env: Env, dataset: uuid.UUID, rule_id: str) -> str:
    """The ID of a new pending job of an evaluation."""
    response = request_evaluation(env, dataset, rule_id)
    assert response.status_code == 202, response.text
    job_id: str = response.json()["id"]
    return job_id


def stored_rules(engine: Engine) -> int:
    count: int = scalar(engine, "SELECT count(*) FROM sla_rule")
    return count


# --- the rule fixtures (AC-8) -----------------------------------------------------------------


def folders(kind: str) -> list[str]:
    return sorted(folder.name for folder in RULE_FIXTURES.iterdir() if folder.name.startswith(kind))


def expected_of(name: str, member: str) -> dict[str, Any]:
    written = (RULE_FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = json.loads(written)[member]
    return {key: value for key, value in expected.items() if key != "why"}


@pytest.mark.parametrize("name", folders("refused-"))
def test_a_refused_document_is_answered_with_its_rule_and_nothing_is_stored(
    name: str, env: Env
) -> None:
    expected = expected_of(name, "refused")

    response = import_rule(env, (RULE_FIXTURES / name / "rule.json").read_bytes())

    answer = response.json()
    if expected["rule"] == "too_large":  # the platform's body limit, which reads nothing
        assert response.status_code == 413, response.text
        assert answer["type"] == f"{PROBLEM}body-too-large"
        assert "rule" not in answer
    else:
        assert response.status_code == 422, response.text
        assert answer["type"] == f"{PROBLEM}sla-rule-not-valid"
        assert {member: answer[member] for member in expected} == expected
    assert stored_rules(env.engine) == 0


@pytest.mark.parametrize("name", folders("accepted-"))
def test_an_accepted_document_is_stored_and_answered(name: str, env: Env) -> None:
    expected = expected_of(name, "accepted")
    body = (RULE_FIXTURES / name / "rule.json").read_bytes()

    response = import_rule(env, body)

    assert response.status_code == 201, response.text
    answer = response.json()
    assert response.headers["location"] == RULE.format(rule_id=answer["id"])
    stored = rows(env.engine, "SELECT * FROM sla_rule")[0]
    assert {column: stored[column] for column in expected} == expected
    document = json.loads(stored["document"])
    assert answer["rule"] == {name: document[name] for name in ("applies_to", "start", "end")}
    assert answer["name"] == json.loads(body)["name"]
    assert answer["submitted_sha256"] == hashlib.sha256(body).hexdigest()
    assert answer["checksum"] == stored["checksum"]
    assert (answer["results"], answer["live_jobs"], answer["deletable"]) == (0, 0, True)
    assert get(env, RULE, rule_id=answer["id"]) == answer


def test_the_same_content_is_the_same_rule_under_its_first_name(env: Env) -> None:
    folder = RULE_FIXTURES / "accepted-canonical"
    first = import_rule(env, (folder / "rule.json").read_bytes())
    second = import_rule(env, (folder / "rule-reordered.json").read_bytes())

    assert (first.status_code, second.status_code) == (201, 200), second.text
    assert second.json() == first.json()
    assert second.json()["name"] == "P1 in the north network"
    assert stored_rules(env.engine) == 1


def test_the_byte_limit_is_the_setting(ingestion_settings: Settings, sync_engine: Engine) -> None:
    body = tiny_rule()
    for limit, status in ((len(body) - 1, 413), (len(body), 201)):
        limited = ingestion_settings.model_copy(update={"sla_rule_max_bytes": limit})
        with environment(limited, sync_engine) as env:
            response = import_rule(env, body)

        assert response.status_code == status, (limit, response.text)
    assert stored_rules(sync_engine) == 1


def test_a_refusal_does_not_send_back_the_submitted_number(env: Env) -> None:
    body = (RULE_FIXTURES / "refused-within-one-over" / "rule.json").read_bytes()

    response = import_rule(env, body)

    assert response.status_code == 422, response.text
    assert "315360001" not in response.text


# --- the list ---------------------------------------------------------------------------------


def test_the_rules_are_listed_newest_first(env: Env) -> None:
    names = ("rule-all-within-3h.json", "rule-p1-within-4h.json", "rule-p2-within-90m.json")
    made = [imported_rule(env, tiny_rule(name)) for name in names]

    listed = pages(env, RULES, {"limit": 1})

    assert [item["id"] for item in listed] == [rule["id"] for rule in made[::-1]]
    assert listed == pages(env, RULES, {"limit": 100})
    assert listed[0] == {key: made[-1][key] for key in listed[0]}
    bad = env.api.call("GET", RULES, params={"cursor": "not-a-cursor"})
    assert bad.status_code == 400, bad.text
    assert bad.json()["type"] == f"{PROBLEM}invalid-cursor"


# --- the request of an evaluation -------------------------------------------------------------


def test_unknown_rules_and_datasets_are_not_found(env: Env, tiny: uuid.UUID) -> None:
    unknown = str(uuid.uuid4())
    rule_id = imported_rule(env, tiny_rule())["id"]

    for response, code in (
        (env.api.call("GET", RULE, RULE.format(rule_id=unknown)), "sla-rule-not-found"),
        (delete_rule(env, unknown), "sla-rule-not-found"),
        (request_evaluation(env, tiny, unknown), "sla-rule-not-found"),
        (request_evaluation(env, uuid.uuid4(), rule_id), "dataset-not-found"),
    ):
        assert response.status_code == 404, response.text
        assert response.json()["type"] == f"{PROBLEM}{code}"
    assert env.queue.sent == []


@pytest.mark.parametrize(
    "body",
    [
        "",
        "[]",
        "{}",
        '{"rule_id": "Kept-Private"}',
        '{"rule_id": "00000000-0000-4000-8000-000000000000", "Kept-Private": 1}',
    ],
)
def test_a_body_that_is_not_the_request_is_refused_without_quoting_it(
    env: Env, tiny: uuid.UUID, body: str
) -> None:
    path = DATASET_SLA.format(dataset_id=tiny)

    response = env.api.call("POST", DATASET_SLA, path, content=body)

    assert response.status_code == 422, response.text
    assert response.json()["type"] == f"{PROBLEM}invalid-sla-request"
    assert "Kept-Private" not in response.text
    assert env.queue.sent == []


def test_a_dataset_over_the_event_limit_is_refused_with_the_limit(
    ingestion_settings: Settings, sync_engine: Engine, tiny: uuid.UUID
) -> None:
    limited = ingestion_settings.model_copy(update={"organization_max_events": 23})
    with environment(limited, sync_engine) as env:
        rule_id = imported_rule(env, tiny_rule())["id"]

        response = request_evaluation(env, tiny, rule_id)

        assert response.status_code == 422, response.text
        assert response.json()["type"] == f"{PROBLEM}dataset-too-large"
        assert "23" in response.json()["detail"]
        assert env.queue.sent == []


# --- deletion (AC-10) -------------------------------------------------------------------------


def test_a_rule_that_nothing_names_is_deleted(env: Env) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]

    assert delete_rule(env, rule_id).status_code == 204

    assert stored_rules(env.engine) == 0
    gone = env.api.call("GET", RULE, RULE.format(rule_id=rule_id))
    assert gone.status_code == 404, gone.text


def test_a_rule_is_not_deleted_while_a_job_or_a_result_names_it(env: Env, tiny: uuid.UUID) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]
    job_id = evaluation_requested(env, tiny, rule_id)

    def refused_with(results: int, live_jobs: int) -> None:
        rule = get(env, RULE, rule_id=rule_id)
        assert (rule["results"], rule["live_jobs"]) == (results, live_jobs)
        assert rule["deletable"] is False
        response = delete_rule(env, rule_id)
        assert response.status_code == 409, response.text
        answer = response.json()
        assert answer["type"] == f"{PROBLEM}sla-rule-in-use"
        assert (answer["results"], answer["live_jobs"]) == (results, live_jobs)

    refused_with(results=0, live_jobs=1)
    assert run(env, job_id) is Outcome.COMPLETED
    refused_with(results=1, live_jobs=0)
    assert stored_rules(env.engine) == 1


def test_a_rule_that_only_a_failed_job_names_can_be_deleted(env: Env, tiny: uuid.UUID) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]
    job_id = evaluation_requested(env, tiny, rule_id)
    limited = env.settings.model_copy(update={"organization_max_events": 1})
    assert run(env, job_id, limited) is Outcome.FAILED

    assert delete_rule(env, rule_id).status_code == 204

    assert get(env, JOB, job_id=job_id)["rule_id"] == rule_id  # the failed job stays readable


def test_a_deletion_that_meets_a_held_rule_is_refused_at_once(env: Env) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]

    with env.engine.connect() as holder:
        holder.execute(text("SELECT 1 FROM sla_rule FOR KEY SHARE"))  # as a publication does

        response = delete_rule(env, rule_id)

        holder.rollback()
    assert response.status_code == 409, response.text
    assert response.json()["type"] == f"{PROBLEM}sla-rule-in-use"
    assert response.json()["detail"] == (
        "A request or a publication of an evaluation holds the rule at this moment. "
        "The rule is named by 0 results and 0 jobs that are pending or running."
    )
    assert (response.json()["results"], response.json()["live_jobs"]) == (0, 0)
    assert delete_rule(env, rule_id).status_code == 204


@pytest.mark.parametrize(("ending", "status"), [("commit", 404), ("rollback", 202)])
def test_a_request_waits_for_a_deletion_that_holds_the_rule(
    env: Env, tiny: uuid.UUID, ending: str, status: int
) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]

    with ThreadPoolExecutor(max_workers=1) as pool, env.engine.connect() as deletion:
        backend = deletion.execute(text("SELECT pg_backend_pid()")).scalar_one()
        deletion.execute(text("DELETE FROM sla_rule"))
        pending = pool.submit(request_evaluation, env, tiny, rule_id)
        _until_a_session_waits_for(env.engine, backend, pending)
        getattr(deletion, ending)()
        response = pending.result(timeout=30)

    assert response.status_code == status, response.text
    assert scalar(env.engine, "SELECT count(*) FROM organization_job") == (status == 202)


# --- what the database refuses (AC-12) --------------------------------------------------------


def test_a_stored_rule_cannot_be_changed_or_contradict_its_format(env: Env) -> None:
    imported_rule(env, tiny_rule())

    with pytest.raises(IntegrityError, match="immutable"), env.engine.begin() as connection:
        connection.execute(text("UPDATE sla_rule SET name = name"))
    row = stored_row(env.engine, SlaRule)
    other = row | {"id": uuid.uuid4(), "checksum": "a" * 64}
    refused(env.engine, SlaRule, other | {"format_version": 2}, "ck_sla_rule_format_version")
    refused(env.engine, SlaRule, row | {"id": uuid.uuid4()}, "uq_sla_rule_checksum")


# --- the answers that the interface tests read -------------------------------------------------


def test_the_recorded_answers_of_the_rules_are_what_the_api_gives(env: Env) -> None:
    names = ("rule-all-within-3h.json", "rule-p1-within-4h.json", "rule-p2-within-90m.json")
    made = [imported_rule(env, tiny_rule(name)) for name in names]
    refusal = import_rule(
        env, (RULE_FIXTURES / "refused-too-many-values" / "rule.json").read_bytes()
    )
    answers = {
        "sla-rules": get(env, RULES),
        "sla-rule": get(env, RULE, rule_id=made[1]["id"]),
        "sla-rule-not-valid": refusal.json(),
    }

    assert refusal.status_code == 422, refusal.text
    compare_recorded(answers, {})
