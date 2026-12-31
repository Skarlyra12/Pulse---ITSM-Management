"""SLA evaluations against real PostgreSQL: request, job, publication, stored result, totals,
lists and contract (ADR-0049, ADR-0050).

Expected values come from the hand fixtures in ``datasets/synthetic/sla-fixtures`` and from the
counts that ADR-0049 states for the committed ITSM log, never from the program's own output. A case
of which the log does not record whether the rule applies is in no other count and in neither end
of the compliance range.
"""

import csv
import json
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text, update
from sqlalchemy.exc import IntegrityError
from test_conformance import _can_lock
from test_conformance_models import PROBLEM
from test_discovery import (  # noqa: F401  # fixtures and helpers shared with discovery
    SYNTHETIC,
    import_dataset,
)
from test_ingestion_api import MAPPING
from test_organization import (
    ANALYSES,
    JOB,
    RESULT,
    Env,
    analysed,
    compare_recorded,
    environment,
    fixed_ids,
    get,
    imported,
    pages,
    refused,
    request,
    rows,
    run,
    scalar,
    stored_count,
    stored_row,
    without_reasons,
)
from test_sla_rules import (
    DATASET_SLA,
    RULE,
    RULES,
    TINY_RULES,
    delete_rule,
    evaluation_requested,
    import_rule,
    imported_rule,
    request_evaluation,
    stored_rules,
    tiny_rule,
)

from pulse.config import Mode, Settings
from pulse.leasing import Outcome
from pulse.modules.organization import identity, pipeline, service
from pulse.modules.organization import jobs as organization_jobs
from pulse.modules.organization.engine import SLA_CONFIG, Evaluation, evaluate
from pulse.modules.organization.models import OrganizationJob, SlaCase, SlaResult
from pulse.modules.organization.pipeline import FAILURE_TEXTS

pytestmark = pytest.mark.integration

FIXTURES = SYNTHETIC / "sla-fixtures"
RESULTS = "/api/v1/sla-results/{result_id}"
CASES = RESULTS + "/cases"
TABLES = ("sla_result", "sla_case")
CASE_COLUMNS = (
    "case_id",
    "verdict",
    "detail",
    "start_record",
    "end_record",
    "elapsed_us",
    "last_record",
    "end_at_start_instant",
    "attribute_changed",
)
# The logs written as CSV. The two of typed values are JSON and have a test of their own.
CSV_FIXTURES = (
    "applicability",
    "changes",
    "changes-unmarked",
    "conditions",
    "end-at-start-instant",
    "limit-boundary",
    "no-end",
    "starts",
    "tiny",
)
TYPED_FIXTURES = ("typed-numbers", "typed-other")

Import = Callable[..., uuid.UUID]


@pytest.fixture
def env(ingestion_settings: Settings, sync_engine: Engine) -> Iterator[Env]:
    with environment(ingestion_settings, sync_engine) as found:
        yield found


@pytest.fixture
def tiny(import_dataset: Import) -> uuid.UUID:  # noqa: F811
    return import_dataset(SYNTHETIC / "itsm-tiny" / "events.csv", "tiny", MAPPING)


def evaluated(env: Env, dataset: uuid.UUID, rule_id: str) -> dict[str, Any]:
    """An evaluation from request to stored result, as the API gives it."""
    job_id = evaluation_requested(env, dataset, rule_id)
    assert run(env, job_id) is Outcome.COMPLETED, get(env, JOB, job_id=job_id)
    of = get(env, JOB, job_id=job_id)["outcome_id"]
    result: dict[str, Any] = get(env, RESULTS, result_id=of)
    return result


def expected_of(name: str) -> dict[str, Any]:
    written = (FIXTURES / name / "expected.json").read_text(encoding="utf-8")
    expected: dict[str, Any] = without_reasons(json.loads(written))
    return expected


def of_fixture(import_dataset: Import, name: str) -> uuid.UUID:  # noqa: F811
    events = FIXTURES / name / expected_of(name)["events_file"]
    mapping = MAPPING
    if events.suffix == ".json":  # typed values; these logs name no resource
        mapping = {
            "case_id": "case_id",
            "activity": "activity",
            "timestamp": "timestamp",
            "lifecycle": "lifecycle",
            "attributes": ["priority"],
        }
    return import_dataset(events, name, mapping)


def instants_of(path: Path) -> list[datetime]:
    """The timestamp of each record of a fixture's log, in the order of the file."""
    if path.suffix == ".json":
        written = [row["timestamp"] for row in json.loads(path.read_text(encoding="utf-8"))]
    else:
        with path.open(newline="", encoding="utf-8") as source:
            written = [row["timestamp"] for row in csv.DictReader(source)]
    return [datetime.fromisoformat(value) for value in written]


# --- every total is a count over stored rows (AC-7) -------------------------------------------

_CASES = "SELECT count(*) FROM sla_case WHERE result_id = :id"
_EVENTS = "SELECT count(*) FROM event WHERE dataset_id = :dataset"
# One statement per count column of a result.
COUNTS = {
    "events": _EVENTS,
    "steps": f"{_EVENTS} AND (lifecycle IS NULL OR lifecycle = 'complete')",
    "cases": _CASES,
    "no_start": f"{_CASES} AND verdict = 'no_start'",
    "not_applicable_other_value": f"{_CASES} AND detail = 'other_value'",
    "not_applicable_not_recorded": f"{_CASES} AND detail = 'attribute_not_recorded'",
    "met": f"{_CASES} AND verdict = 'met'",
    "breached_end_recorded": f"{_CASES} AND detail = 'end_recorded'",
    "breached_end_not_recorded": f"{_CASES} AND detail = 'end_not_recorded'",
    "open": f"{_CASES} AND verdict = 'open'",
    "undetermined_order": f"{_CASES} AND detail = 'order'",
    "undetermined_attribute": f"{_CASES} AND detail = 'attribute'",
    "changed_applicable": f"{_CASES} AND attribute_changed "
    "AND (verdict IN ('met', 'breached', 'open') OR detail = 'order')",
    "changed_not_applicable": f"{_CASES} AND attribute_changed AND verdict = 'not_applicable'",
}


def recount(engine: Engine, result_id: str) -> None:
    result = rows(engine, "SELECT * FROM sla_result WHERE id = :id", id=result_id)[0]
    of = {"id": result_id, "dataset": result["dataset_id"]}
    for column, statement in COUNTS.items():
        assert result[column] == scalar(engine, statement, **of), column


def lists_agree(env: Env, result: dict[str, Any]) -> None:
    """Every figure of an evaluation opens onto a list of its length, and the four groups add up
    to the cases."""

    def cases(**narrowing: Any) -> int:
        return len(pages(env, CASES, narrowing, result_id=result["id"]))

    not_applicable = result["not_applicable"]
    assert cases() == result["cases"]
    assert cases(verdict="no_start") == result["no_start"]
    for detail, figure in not_applicable.items():
        assert cases(verdict="not_applicable", detail=detail) == figure, detail
    assert cases(verdict="met") == result["met"]
    assert cases(verdict="breached") == result["breached"]
    for detail, figure in result["breached_by"].items():
        assert cases(verdict="breached", detail=detail) == figure, detail
    assert cases(verdict="open") == result["open"]
    assert cases(verdict="undetermined", detail="order") == result["undetermined_order"]
    assert cases(verdict="undetermined", detail="attribute") == result["undetermined_attribute"]
    assert cases(applies="yes") == result["applicable"]
    assert cases(applies="no") == sum(not_applicable.values())
    assert cases(applies="not_recorded") == result["undetermined_attribute"]
    assert cases(applies="yes", attribute_changed=True) == result["changed"]["applicable"]
    assert cases(applies="no", attribute_changed=True) == result["changed"]["not_applicable"]
    assert result["applicable"] == (
        result["met"] + result["breached"] + result["open"] + result["undetermined_order"]
    )
    assert result["cases"] == (
        result["no_start"]
        + sum(not_applicable.values())
        + result["undetermined_attribute"]
        + result["applicable"]
    )


# --- the hand fixtures, stored and answered (AC-2, AC-19) -------------------------------------


def a_fixture_is_evaluated_as_written(
    env: Env,
    import_dataset: Import,  # noqa: F811
    name: str,
) -> None:
    expected = expected_of(name)
    dataset = of_fixture(import_dataset, name)
    instants = instants_of(FIXTURES / name / expected["events_file"])

    def at(record: int | None) -> datetime | None:
        return None if record is None else instants[record - 1]

    def read(value: str | None) -> datetime | None:
        return None if value is None else datetime.fromisoformat(value)

    for wanted in expected["evaluations"]:
        label = wanted["rule_file"]
        rule = imported_rule(env, (FIXTURES / name / label).read_bytes())
        result = evaluated(env, dataset, rule["id"])
        of = {"id": result["id"]}
        cases = sorted(wanted["cases"], key=lambda row: row["case_id"])

        totals = rows(env.engine, "SELECT * FROM sla_result WHERE id = :id", **of)[0]
        assert {key: totals[key] for key in wanted["totals"]} == wanted["totals"], label
        stored = rows(
            env.engine,
            f"SELECT {', '.join(CASE_COLUMNS)} FROM sla_case "  # noqa: S608
            "WHERE result_id = :id ORDER BY case_id",
            **of,
        )
        by_hand = [{column: case[column] for column in CASE_COLUMNS} for case in cases]
        assert stored == by_hand, label

        listed = pages(env, CASES, result_id=result["id"])
        assert [{column: case[column] for column in CASE_COLUMNS} for case in listed] == stored
        for case in listed:
            assert read(case["started_at"]) == at(case["start_record"]), (label, case)
            assert read(case["ended_at"]) == at(case["end_record"]), (label, case)

        groups = {
            "no_start": result["no_start"],
            "does_not_apply": sum(result["not_applicable"].values()),
            "applicability_not_recorded": result["undetermined_attribute"],
            "applies": result["applicable"],
        }
        assert groups == wanted["groups"], label
        assert result["compliance"] == wanted["compliance"], label
        recount(env.engine, result["id"])
        lists_agree(env, result)


def test_every_fixture_is_read_by_the_tests_below() -> None:
    folders = sorted(folder.name for folder in FIXTURES.iterdir() if folder.is_dir())

    assert folders == sorted([*CSV_FIXTURES, *TYPED_FIXTURES, "rules"])


@pytest.mark.parametrize("name", CSV_FIXTURES)
def test_a_fixture_is_stored_and_answered_as_it_was_written_by_hand(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    a_fixture_is_evaluated_as_written(env, import_dataset, name)


@pytest.mark.parametrize("name", TYPED_FIXTURES)
def test_a_number_and_a_boolean_are_compared_as_text_and_a_list_or_object_is_another_value(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """AC-19, through the import and the read of events. An absent value and a JSON null are not
    recorded."""
    a_fixture_is_evaluated_as_written(env, import_dataset, name)


def test_a_case_of_unknown_applicability_is_in_no_count_of_the_rule(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """Two starts at the first instant differ on the condition (cases A1 and A2)."""
    rule = imported_rule(env, (FIXTURES / "applicability" / "rule.json").read_bytes())
    result = evaluated(env, of_fixture(import_dataset, "applicability"), rule["id"])

    def case_ids(**narrowing: Any) -> list[str]:
        listed = pages(env, CASES, narrowing, result_id=result["id"])
        return [case["case_id"] for case in listed]

    assert case_ids(applies="not_recorded") == ["A1", "A2"]
    assert case_ids(applies="yes") == ["A4"]
    assert (result["applicable"], result["undetermined_attribute"]) == (1, 2)
    assert result["compliance"] == {
        "met": 1,
        "decided": 1,
        "applicable": 1,
        "at_least": 1,
        "at_most": 1,
        "may_belong": 2,
    }


# --- one result for the same inputs (AC-6) ----------------------------------------------------


def test_the_three_files_of_one_log_give_one_checksum(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    rule = imported_rule(env, tiny_rule())
    results = [
        evaluated(env, imported(import_dataset, "itsm-small", suffix), rule["id"])
        for suffix in ("csv", "json", "xes")
    ]

    assert len({result["id"] for result in results}) == 3  # three datasets
    assert len({result["checksum"] for result in results}) == 1
    # The counts that ADR-0049 states for this log and this rule.
    first = results[0]
    assert (first["cases"], first["applicable"]) == (100, 6)
    assert first["not_applicable"] == {"other_value": 93, "attribute_not_recorded": 1}
    assert (first["met"], first["breached"]) == (3, 3)


def test_a_recomputed_evaluation_is_the_stored_one_and_a_different_one_fails_the_job(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]
    first = evaluated(env, tiny, rule_id)
    stored = stored_count(env.engine, TABLES)

    def forget() -> None:
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM organization_job"))

    forget()
    assert evaluated(env, tiny, rule_id) == first
    assert stored_count(env.engine, TABLES) == stored

    forget()
    monkeypatch.setattr(Evaluation, "checksum", lambda self: "f" * 64)
    job_id = evaluation_requested(env, tiny, rule_id)
    assert run(env, job_id) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"] == {
        "code": "checksum_mismatch",
        "detail": FAILURE_TEXTS["checksum_mismatch"],
    }
    assert get(env, RESULTS, result_id=first["id"]) == first
    assert stored_count(env.engine, TABLES) == stored


# --- requests, jobs and versions (AC-9, AC-10) ------------------------------------------------


def test_a_request_is_a_job_that_identical_requests_share(env: Env, tiny: uuid.UUID) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]
    first = request_evaluation(env, tiny, rule_id)
    second = request_evaluation(env, tiny, rule_id)

    assert (first.status_code, second.status_code) == (202, 202), first.text
    job_id = first.json()["id"]
    assert second.json()["id"] == job_id
    assert first.headers["location"] == JOB.format(job_id=job_id)
    assert env.queue.sent == [uuid.UUID(job_id)]
    assert (first.json()["kind"], first.json()["rule_id"]) == ("sla", rule_id)

    assert run(env, job_id) is Outcome.COMPLETED
    done = get(env, JOB, job_id=job_id)
    third = request_evaluation(env, tiny, rule_id)

    assert third.status_code == 200, third.text
    assert third.json() == done
    assert done["config"] == SLA_CONFIG
    assert {name for name, value in done["timings"].items() if value is not None} == {
        "retrieval_ms",
        "rule_ms",
        "evaluation_ms",
        "verification_ms",
        "serialization_ms",
        "persistence_ms",
        "end_to_end_ms",
    }
    listed = pages(env, DATASET_SLA, dataset_id=tiny)
    assert [item["id"] for item in listed] == [done["outcome_id"]]
    assert listed[0]["rule"] == {"id": rule_id, "name": "P1 resolved within 4 hours"}


def test_a_result_of_an_older_version_stays_beside_the_new_one(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]
    old = evaluated(env, tiny, rule_id)

    for module in (identity, pipeline, service):
        monkeypatch.setattr(module, "SLA_ALGORITHM_VERSION", "9.9.9")
    new = evaluated(env, tiny, rule_id)

    assert new["id"] != old["id"]
    assert (new["current"], new["algorithm_version"]) == (True, "9.9.9")
    assert get(env, RESULTS, result_id=old["id"]) == old | {"current": False}
    listed = pages(env, DATASET_SLA, {"limit": 1}, dataset_id=tiny)
    assert [(item["id"], item["current"]) for item in listed] == [
        (new["id"], True),
        (old["id"], False),
    ]


def test_evaluations_leave_with_their_dataset_and_then_the_rule_can(
    env: Env, tiny: uuid.UUID
) -> None:
    rule_id = imported_rule(env, tiny_rule())["id"]
    result = evaluated(env, tiny, rule_id)

    assert env.api.client.delete(f"/api/v1/datasets/{tiny}").status_code == 204

    assert stored_count(env.engine, TABLES) == 0
    assert scalar(env.engine, "SELECT count(*) FROM organization_job") == 0
    gone = env.api.call("GET", RESULTS, RESULTS.format(result_id=result["id"]))
    assert gone.status_code == 404
    assert gone.json()["type"] == f"{PROBLEM}sla-result-not-found"
    assert delete_rule(env, rule_id).status_code == 204


def test_parameters_that_no_case_can_have_together_are_refused(env: Env, tiny: uuid.UUID) -> None:
    of = evaluated(env, tiny, imported_rule(env, tiny_rule())["id"])["id"]
    path = CASES.format(result_id=of)

    for params in (
        {"verdict": "met", "detail": "order"},
        {"verdict": "breached", "detail": "other_value"},
        {"verdict": "met", "applies": "no"},
    ):
        response = env.api.call("GET", CASES, path, params=params)
        assert response.status_code == 422, (params, response.text)
        assert response.json()["type"] == f"{PROBLEM}invalid-sla-request"
    first = get(env, CASES, {"limit": 1}, result_id=of)["next_cursor"]
    other = env.api.call("GET", CASES, path, params={"cursor": first, "applies": "yes"})
    assert other.status_code == 400, other.text
    assert other.json()["type"] == f"{PROBLEM}cursor-mismatch"
    unknown = env.api.call("GET", CASES, CASES.format(result_id=uuid.uuid4()))
    assert unknown.status_code == 404, unknown.text
    assert unknown.json()["type"] == f"{PROBLEM}sla-result-not-found"


def test_a_read_that_takes_too_long_is_stopped(
    ingestion_settings: Settings, sync_engine: Engine, tiny: uuid.UUID
) -> None:
    impatient = ingestion_settings.model_copy(update={"provenance_timeout_ms": 200})
    with environment(impatient, sync_engine) as env:
        of = evaluated(env, tiny, imported_rule(env, tiny_rule())["id"])["id"]
        reads = (
            (DATASET_SLA, DATASET_SLA.format(dataset_id=tiny)),
            (RESULTS, RESULTS.format(result_id=of)),
            (CASES, CASES.format(result_id=of)),
        )
        for template, path in reads:
            with sync_engine.connect() as other:
                other.execute(text("LOCK TABLE sla_result IN ACCESS EXCLUSIVE MODE"))

                response = env.api.call("GET", template, path)

                other.rollback()
            assert response.status_code == 503, (template, response.text)
            assert response.json()["type"] == f"{PROBLEM}provenance-timeout"


# --- demo mode (AC-11) ------------------------------------------------------------------------


def test_demo_mode_refuses_the_four_writes_and_serves_what_is_stored(
    env: Env, tiny: uuid.UUID, ingestion_settings: Settings
) -> None:
    analysis = analysed(env, tiny)
    rule_id = imported_rule(env, tiny_rule())["id"]
    result = evaluated(env, tiny, rule_id)
    unused = imported_rule(env, tiny_rule("rule-all-within-3h.json"))["id"]
    demo_settings = ingestion_settings.model_copy(update={"mode": Mode.DEMO, "docs_enabled": False})

    with environment(demo_settings, env.engine) as demo:
        for response in (
            request(demo, tiny),
            import_rule(demo, tiny_rule("rule-p2-within-90m.json")),
            delete_rule(demo, unused),
            request_evaluation(demo, tiny, unused),
        ):
            assert response.status_code == 403, response.text
            assert response.json()["type"] == f"{PROBLEM}demo-read-only"
        assert demo.queue.sent == []
        assert get(demo, RESULT, result_id=analysis["id"]) == analysis
        assert get(demo, RESULTS, result_id=result["id"]) == result
        assert get(demo, RULE, rule_id=unused)["deletable"] is True
        assert len(pages(demo, RULES)) == 2
        assert len(pages(demo, ANALYSES, dataset_id=tiny)) == 1
        assert len(pages(demo, DATASET_SLA, dataset_id=tiny)) == 1
        assert len(pages(demo, CASES, result_id=result["id"])) == result["cases"]

    elsewhere = delete_rule_from_another_site(env, unused)
    assert elsewhere.status_code == 403, elsewhere.text
    assert elsewhere.json()["type"] == f"{PROBLEM}cross-origin-write"
    assert stored_rules(env.engine) == 2


def delete_rule_from_another_site(env: Env, rule_id: str) -> Any:
    return env.api.call(
        "DELETE", RULE, RULE.format(rule_id=rule_id), headers={"origin": "https://evil.example"}
    )


# --- the lease and publication (AC-9) ---------------------------------------------------------


def _claimed_by_another(env: Env, job_id: str) -> bool:
    with env.engine.begin() as connection:
        return organization_jobs.claim(connection, uuid.UUID(job_id), "worker-b", 300) is not None


def _requested(env: Env, dataset: uuid.UUID) -> tuple[str, str]:
    """A rule and a pending job of an evaluation under it."""
    rule_id = imported_rule(env, tiny_rule())["id"]
    return rule_id, evaluation_requested(env, dataset, rule_id)


def test_an_evaluation_longer_than_its_lease_keeps_it(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, job_id = _requested(env, tiny)
    short = env.settings.model_copy(update={"organization_lease_seconds": 1})
    real = evaluate
    taken: list[bool] = []

    def slow(events: Any, rule: Any, progress: Callable[[], None]) -> Any:
        for _ in range(4):
            time.sleep(0.4)
            progress()
            taken.append(_claimed_by_another(env, job_id))
        return real(events, rule, progress)

    monkeypatch.setattr(pipeline, "evaluate", slow)

    assert run(env, job_id, short) is Outcome.COMPLETED
    assert taken == [False] * 4


def test_an_attempt_that_loses_its_lease_stores_nothing(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, job_id = _requested(env, tiny)
    real = Evaluation.checksum

    def checksum(self: Evaluation) -> str:
        found = real(self)
        with env.engine.begin() as connection:
            connection.execute(update(OrganizationJob).values(lease_owner="worker-b"))
        return found

    monkeypatch.setattr(Evaluation, "checksum", checksum)

    assert run(env, job_id) is Outcome.SKIPPED

    assert stored_count(env.engine, TABLES) == 0
    job = get(env, JOB, job_id=job_id)
    assert (job["status"], job["error"]) == ("running", None)


def test_publication_holds_the_job_the_dataset_and_the_rule(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Looked at before the first row of the result is written, so that no foreign key has
    locked anything yet. A deletion of the rule that meets it is answered with 409."""
    rule_id, job_id = _requested(env, tiny)
    free: list[list[str]] = []
    deletions: list[int] = []
    real = pipeline._publish_evaluation

    def looking(*arguments: Any) -> None:
        held: tuple[tuple[str, str | uuid.UUID], ...] = (
            ("organization_job", job_id),
            ("dataset", tiny),
            ("sla_rule", rule_id),
        )
        free.append([table for table, row_id in held if _can_lock(env.engine, table, row_id)])
        deletions.append(delete_rule(env, rule_id).status_code)
        real(*arguments)

    monkeypatch.setattr(pipeline, "_publish_evaluation", looking)

    assert run(env, job_id) is Outcome.COMPLETED
    assert free == [[]]
    assert deletions == [409]
    assert stored_rules(env.engine) == 1


@pytest.mark.parametrize("gone", ["before the attempt", "before publication"])
def test_a_rule_that_is_gone_ends_the_job(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch, gone: str
) -> None:
    """The API does not delete a rule that a pending job names: the row is removed past it."""
    _, job_id = _requested(env, tiny)

    def remove() -> None:
        with env.engine.begin() as connection:
            connection.execute(text("DELETE FROM sla_rule"))

    if gone == "before the attempt":
        remove()
    else:
        real = Evaluation.checksum

        def checksum(self: Evaluation) -> str:
            found = real(self)
            remove()
            return found

        monkeypatch.setattr(Evaluation, "checksum", checksum)

    assert run(env, job_id) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"] == {
        "code": "rule_not_found",
        "detail": FAILURE_TEXTS["rule_not_found"],
    }
    assert stored_count(env.engine, TABLES) == 0


def test_a_broken_invariant_stores_nothing(
    env: Env, tiny: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, job_id = _requested(env, tiny)
    monkeypatch.setattr(
        pipeline, "evaluation_violations", lambda *_, **__: ["a count differs: 1 and 2"]
    )

    assert run(env, job_id) is Outcome.FAILED

    assert get(env, JOB, job_id=job_id)["error"]["code"] == "invariant_violation"
    assert stored_count(env.engine, TABLES) == 0


# --- what the database refuses (AC-10, AC-12) -------------------------------------------------


def test_a_result_and_its_cases_cannot_be_changed(env: Env, tiny: uuid.UUID) -> None:
    evaluated(env, tiny, imported_rule(env, tiny_rule())["id"])

    for table in TABLES:
        assert scalar(env.engine, f"SELECT count(*) FROM {table}") > 0, table  # noqa: S608
        key = "id" if table == "sla_result" else "result_id"
        with pytest.raises(IntegrityError, match="immutable"), env.engine.begin() as connection:
            connection.execute(text(f"UPDATE {table} SET {key} = {key}"))  # noqa: S608


def test_the_tables_refuse_rows_that_contradict_themselves(env: Env, tiny: uuid.UUID) -> None:
    rule_id = imported_rule(env, tiny_rule("rule-all-within-3h.json"))["id"]
    evaluated(env, tiny, rule_id)
    engine = env.engine

    result = stored_row(engine, SlaResult)
    fresh = result | {"id": uuid.uuid4(), "cache_key": "a" * 64}
    applicable = result["met"] + result["breached_end_recorded"]
    for constraint, changed in (
        ("outcomes", {"met": result["met"] + 1}),
        ("changed_applicable", {"changed_applicable": applicable + 1}),
        ("changed_not_applicable", {"changed_not_applicable": 1}),
    ):
        refused(engine, SlaResult, fresh | changed, f"ck_sla_result_{constraint}")
    refused(engine, SlaResult, result | {"id": uuid.uuid4()}, "uq_sla_result_cache_key")

    met = stored_row(engine, SlaCase, SlaCase.case_id == "INC-1") | {"case_id": "another"}
    no_end = {"end_record": None, "end_us": None, "elapsed_us": None}
    no_start = no_end | {"verdict": "no_start", "start_record": None, "start_us": None}
    for constraint, changed in (
        ("verdict", no_end | {"verdict": "x"}),
        ("detail", {"detail": "end_recorded"}),
        ("start", {"start_record": None}),
        ("end", no_end),
        ("end", {"elapsed_us": None}),
        ("last_record", {"last_record": 1}),
        ("shared_instant", no_start | {"end_at_start_instant": True}),
        ("attribute_changed", no_start | {"attribute_changed": True}),
    ):
        refused(engine, SlaCase, met | changed, f'ck_sla_case_{constraint}"')
    # A rule that a result names cannot leave past the API either.
    with pytest.raises(IntegrityError, match="fk_sla_result_rule_id"), engine.begin() as connection:
        connection.execute(text("DELETE FROM sla_rule"))


# --- the answers that the interface tests read -------------------------------------------------


def test_the_recorded_answers_of_an_evaluation_are_what_the_api_gives(
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """The committed ITSM log of 100 cases under "P1 resolved within 4 hours", with the setting
    ``recorded``. On a difference the new answers are written to
    ``dist/organization-responses/`` for the engineer to review and copy."""
    dataset = imported(import_dataset, "itsm-small")
    rule_id = imported_rule(env, tiny_rule())["id"]
    pending = request_evaluation(env, dataset, rule_id).json()
    assert run(env, pending["id"]) is Outcome.COMPLETED
    completed = get(env, JOB, job_id=pending["id"])
    of = completed["outcome_id"]
    other = imported_rule(env, (TINY_RULES / "rule-p2-within-90m.json").read_bytes())["id"]
    failing = evaluation_requested(env, dataset, other)
    with env.engine.begin() as connection:  # past the API, which refuses it
        connection.execute(text("DELETE FROM sla_rule WHERE id = :id"), {"id": other})
    assert run(env, failing) is Outcome.FAILED
    in_use = delete_rule(env, rule_id)
    assert in_use.status_code == 409, in_use.text
    answers = {
        "evaluation-job-pending": pending,
        "evaluation-job-completed": completed,
        "evaluation-job-failed": get(env, JOB, job_id=failing),
        "evaluations-of-dataset": get(env, DATASET_SLA, dataset_id=dataset),
        "evaluation": get(env, RESULTS, result_id=of),
        "evaluation-cases": get(env, CASES, {"applies": "yes"}, result_id=of),
        "evaluation-cases-not-applicable": get(
            env, CASES, {"applies": "no", "limit": 5}, result_id=of
        ),
        "sla-rule-with-a-result": get(env, RULE, rule_id=rule_id),
        "sla-rule-in-use": in_use.json(),
    }

    assert answers["evaluation-job-failed"]["error"]["code"] == "rule_not_found"
    compare_recorded(answers, fixed_ids(str(dataset), pending["id"], failing, of))


@pytest.mark.parametrize("name", ["applicability", "changes", "end-at-start-instant", "no-end"])
def test_the_recorded_answers_of_a_fixture_are_what_the_api_gives(
    name: str,
    env: Env,
    import_dataset: Import,  # noqa: F811
) -> None:
    """What the pages say beside a verdict: unrecorded applicability, a changed value, an end at
    the start's instant and a breach without a recorded end."""
    dataset = of_fixture(import_dataset, name)
    (wanted,) = expected_of(name)["evaluations"]
    rule = imported_rule(env, (FIXTURES / name / wanted["rule_file"]).read_bytes())
    of = evaluated(env, dataset, rule["id"])["id"]
    answers = {
        f"evaluation-{name}": get(env, RESULTS, result_id=of),
        f"evaluation-{name}-cases": get(env, CASES, result_id=of),
    }

    compare_recorded(answers, fixed_ids(str(dataset), of))
