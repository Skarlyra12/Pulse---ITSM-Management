from collections.abc import Callable, Iterator
from http import HTTPStatus

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from pulse.config import Settings
from pulse.errors import PROBLEM_JSON, PulseError
from pulse.main import create_app


class EventLogNotFoundError(PulseError):
    status = HTTPStatus.NOT_FOUND
    title = "Event log not found"
    code = "event-log-not-found"


@pytest.fixture
def client(make_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    app: FastAPI = create_app(make_settings())

    @app.get("/test/domain-error")
    async def domain_error() -> None:
        raise EventLogNotFoundError("No event log with id 42.")

    @app.get("/test/http-error")
    async def http_error() -> None:
        raise HTTPException(status_code=409, detail="Already importing.")

    @app.get("/test/nonstandard-status")
    async def nonstandard_status() -> None:
        raise HTTPException(status_code=499, detail="Client closed the request.")

    @app.get("/test/validated")
    async def validated(limit: int) -> dict[str, int]:
        return {"limit": limit}

    @app.get("/test/crash")
    async def crash() -> None:
        msg = "internal state the client must not see"
        raise RuntimeError(msg)

    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def test_domain_errors_become_typed_problems(client: TestClient) -> None:
    response = client.get("/test/domain-error")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_JSON
    body = response.json()
    assert body["type"] == "urn:pulse:problem:event-log-not-found"
    assert body["title"] == "Event log not found"
    assert body["status"] == 404
    assert body["detail"] == "No event log with id 42."
    assert body["instance"] == "/test/domain-error"
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_http_exceptions_become_problems(client: TestClient) -> None:
    response = client.get("/test/http-error")

    assert response.status_code == 409
    assert response.json() == {
        "type": "about:blank",
        "title": "Conflict",
        "status": 409,
        "detail": "Already importing.",
        "instance": "/test/http-error",
        "request_id": response.headers["X-Request-ID"],
    }


def test_unknown_routes_return_404_problem(client: TestClient) -> None:
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"] == PROBLEM_JSON
    assert response.json()["title"] == "Not Found"
    assert "detail" not in response.json()


def test_wrong_method_keeps_the_allow_header(client: TestClient) -> None:
    response = client.post("/health/live")

    assert response.status_code == 405
    assert response.headers["allow"] == "GET"
    assert response.json()["title"] == "Method Not Allowed"


def test_validation_errors_list_violations_without_echoing_input(client: TestClient) -> None:
    response = client.get("/test/validated", params={"limit": "not-a-number"})

    assert response.status_code == 422
    body = response.json()
    assert body["title"] == "Unprocessable Content"
    assert body["errors"] == [
        {
            "location": "query.limit",
            "message": "Input should be a valid integer, unable to parse string as an integer",
            "code": "int_parsing",
        }
    ]
    assert "not-a-number" not in response.text


def test_unexpected_errors_hide_internals_but_keep_the_request_id(client: TestClient) -> None:
    response = client.get("/test/crash", headers={"X-Request-ID": "trace-me-123"})

    assert response.status_code == 500
    assert response.headers["content-type"] == PROBLEM_JSON
    assert response.headers["X-Request-ID"] == "trace-me-123"
    body = response.json()
    assert body["title"] == "Internal Server Error"
    assert body["request_id"] == "trace-me-123"
    assert "internal state" not in response.text


def test_non_standard_status_codes_still_produce_a_problem(client: TestClient) -> None:
    response = client.get("/test/nonstandard-status")

    assert response.status_code == 499
    assert response.headers["content-type"] == PROBLEM_JSON
    assert response.json()["title"] == "HTTP 499"


def test_the_openapi_document_describes_errors_as_problem_details(client: TestClient) -> None:
    document = client.get("/openapi.json").json()

    problem = {PROBLEM_JSON: {"schema": {"$ref": "#/components/schemas/ProblemDetail"}}}
    responses = document["paths"]["/test/validated"]["get"]["responses"]
    assert "422" not in responses  # covered by 4XX, not FastAPI's HTTPValidationError
    assert responses["4XX"]["content"] == problem
    assert responses["5XX"]["content"] == problem
    schemas = document["components"]["schemas"]
    assert "ProblemDetail" in schemas
    assert "HTTPValidationError" not in schemas


def test_only_problem_bodies_are_documented_as_problem_json() -> None:
    from pulse.main import create_app  # noqa: PLC0415  # the real routes, not the test app

    document = create_app().openapi()

    ready = document["paths"]["/health/ready"]["get"]["responses"]["503"]["content"]
    assert list(ready) == ["application/json"]  # a readiness report, not a problem
    graph = document["paths"]["/api/v1/models/{model_id}/graph"]["get"]["responses"]["422"]
    assert list(graph["content"]) == [PROBLEM_JSON]
