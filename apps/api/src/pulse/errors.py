"""Centralised error handling.

Every error response is an RFC 9457 Problem Details document
(``application/problem+json``). Domain code raises a ``PulseError`` subclass, and HTTP
and validation errors are converted here. Nothing outside this module builds an error
response by hand.

One deliberate exception: ``GET /health/ready`` answers 503 with its readiness report,
because "not ready" is a state the caller asked about, not a failed request.
"""

from collections.abc import Callable, Mapping
from http import HTTPStatus
from typing import Any, ClassVar

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from pulse.observability import REQUEST_ID_HEADER

PROBLEM_JSON = "application/problem+json"
PROBLEM_TYPE_PREFIX = "urn:pulse:problem:"

# RFC 9110 names, fixed here so titles do not change with the Python version
# (3.13 renamed 422's phrase).
_TITLE_OVERRIDES = {HTTPStatus.UNPROCESSABLE_ENTITY: "Unprocessable Content"}


def status_title(status_code: int) -> str:
    """The reason phrase for a status code, or a neutral title for non-standard codes."""
    try:
        status = HTTPStatus(status_code)
    except ValueError:
        return f"HTTP {status_code}"
    return _TITLE_OVERRIDES.get(status, status.phrase)


class FieldViolation(BaseModel):
    """One invalid input. The submitted value is never echoed back."""

    location: str = Field(examples=["body.name"])
    message: str
    code: str = Field(examples=["missing"])


class ProblemDetail(BaseModel):
    """RFC 9457 problem details, with Pulse extension members."""

    type: str = Field(
        default="about:blank",
        description="URI identifying the problem type; 'about:blank' for plain HTTP errors.",
    )
    title: str
    status: int
    detail: str | None = None
    instance: str | None = Field(default=None, description="The request path.")
    request_id: str | None = Field(
        default=None, description="Correlates this response with server logs."
    )
    errors: list[FieldViolation] | None = None


class PulseError(Exception):
    """Base class for errors that domain modules raise deliberately.

    Subclasses set ``status``, ``title`` and a stable ``code``. The code becomes the
    problem ``type`` (``urn:pulse:problem:<code>``), so clients can branch on it.
    """

    status: ClassVar[HTTPStatus] = HTTPStatus.INTERNAL_SERVER_ERROR
    title: ClassVar[str] = "Internal error"
    code: ClassVar[str] = "internal-error"

    def __init__(
        self, detail: str | None = None, extensions: Mapping[str, Any] | None = None
    ) -> None:
        super().__init__(detail or self.title)
        self.detail = detail
        # RFC 9457 extension members, added at the top level of the problem document.
        self.extensions = dict(extensions or {})


def _request_id(request: Request) -> str | None:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) else None


def problem_response(
    request: Request,
    problem: ProblemDetail,
    headers: Mapping[str, str] | None = None,
    extensions: Mapping[str, Any] | None = None,
) -> JSONResponse:
    problem.instance = request.url.path
    problem.request_id = _request_id(request)
    response_headers = dict(headers or {})
    if problem.request_id:
        # RequestContextMiddleware also sets this header, but responses for unhandled
        # exceptions are sent from outside that middleware, so it is set here as well.
        response_headers[REQUEST_ID_HEADER] = problem.request_id
    body = problem.model_dump(exclude_none=True)
    for name, value in (extensions or {}).items():
        body.setdefault(name, value)  # never overrides a standard member
    return JSONResponse(
        body,
        status_code=problem.status,
        headers=response_headers,
        media_type=PROBLEM_JSON,
    )


def pulse_error_response(request: Request, exc: PulseError) -> JSONResponse:
    """The problem response for a domain error; also used by middleware."""
    return problem_response(
        request,
        ProblemDetail(
            type=f"{PROBLEM_TYPE_PREFIX}{exc.code}",
            title=exc.title,
            status=exc.status,
            detail=exc.detail,
        ),
        extensions=exc.extensions,
    )


async def _handle_pulse_error(request: Request, exc: PulseError) -> JSONResponse:
    return pulse_error_response(request, exc)


async def _handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    title = status_title(exc.status_code)
    detail = exc.detail if isinstance(exc.detail, str) and exc.detail != title else None
    return problem_response(
        request,
        ProblemDetail(title=title, status=exc.status_code, detail=detail),
        headers=exc.headers,
    )


async def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    violations = [
        FieldViolation(
            location=".".join(str(part) for part in error["loc"]),
            message=error["msg"],
            code=error["type"],
        )
        for error in exc.errors()
    ]
    status = HTTPStatus.UNPROCESSABLE_ENTITY
    return problem_response(
        request,
        ProblemDetail(
            title=status_title(status),
            status=status,
            detail="The request contains invalid input.",
            errors=violations,
        ),
    )


async def _handle_unexpected_error(request: Request, _exc: Exception) -> JSONResponse:
    # The traceback is not logged here: Starlette re-raises after sending this response
    # and the server logs it, with the request ID still bound to the logging context.
    status = HTTPStatus.INTERNAL_SERVER_ERROR
    return problem_response(
        request,
        ProblemDetail(
            title=status.phrase,
            status=status,
            detail="An unexpected error occurred. Quote the request ID when reporting it.",
        ),
    )


# Documented on every operation, so generated clients know the error shape.
PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {"model": ProblemDetail, "description": description}
    for code, description in (
        ("4XX", "Client error, as RFC 9457 problem details"),
        ("5XX", "Server error, as RFC 9457 problem details"),
    )
}


def _problem_schema_names() -> set[str]:
    """ProblemDetail and every subclass of it: the bodies sent as problem+json."""
    names, pending = {ProblemDetail.__name__}, [ProblemDetail]
    while pending:
        for subclass in pending.pop().__subclasses__():
            names.add(subclass.__name__)
            pending.append(subclass)
    return names


def _is_problem(response: dict[str, Any], problem_schemas: set[str]) -> bool:
    """True when the JSON body refers only to problem schemas (directly or in a union)."""
    body = response.get("content", {}).get("application/json", {}).get("schema", {})
    options = body.get("anyOf") or body.get("oneOf") or [body]
    refs = [option.get("$ref", "") for option in options]
    return bool(refs) and all(ref.rsplit("/", 1)[-1] in problem_schemas for ref in refs)


def document_problem_responses(app: FastAPI) -> None:
    """Make the OpenAPI document describe errors as they are actually sent.

    FastAPI files response models under ``application/json``; this moves the ``4XX`` and
    ``5XX`` entries to ``application/problem+json``. Declaring ``4XX`` also stops FastAPI
    from documenting 422 with its own ``HTTPValidationError`` shape, which Pulse never
    returns.
    """
    build_schema: Callable[[], dict[str, Any]] = app.openapi

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = build_schema()
        problem = {PROBLEM_JSON: {"schema": {"$ref": "#/components/schemas/ProblemDetail"}}}
        problem_schemas = _problem_schema_names()
        for path_item in schema.get("paths", {}).values():
            for operation in path_item.values():
                for code, response in operation.get("responses", {}).items():
                    if code in {"4XX", "5XX"}:
                        response["content"] = problem
                    elif code[0] in "45" and _is_problem(response, problem_schemas):
                        # A specific problem shape declared by the operation (with extension
                        # members): same schema, sent as problem+json. Other error bodies,
                        # such as the readiness report of a 503, stay as they are sent.
                        response["content"] = {
                            PROBLEM_JSON: response["content"].pop("application/json")
                        }
        app.openapi_schema = schema
        return schema

    app.openapi = openapi  # type: ignore[method-assign]


def install_error_handlers(app: FastAPI) -> None:
    # The decorator form keeps each handler's exception type visible to the type checker.
    app.exception_handler(PulseError)(_handle_pulse_error)
    app.exception_handler(StarletteHTTPException)(_handle_http_exception)
    app.exception_handler(RequestValidationError)(_handle_validation_error)
    app.exception_handler(Exception)(_handle_unexpected_error)
