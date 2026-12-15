# syntax=docker/dockerfile:1.7
# Image for the API, the Celery worker and the migration job (same code, different command).
# Build context: repository root.

FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# --- Build: resolve the locked dependency set into a self-contained virtualenv ----------
FROM base AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src

# Dependencies first, so that code changes do not invalidate this layer.
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

COPY apps/api/ ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable

# --- Runtime: no build tools, no source tree, unprivileged user -------------------------
FROM base AS runtime
RUN groupadd --system --gid 10001 pulse \
 && useradd --system --uid 10001 --gid pulse --no-create-home --shell /usr/sbin/nologin pulse \
 && install -d -o pulse -g pulse -m 0700 /var/lib/pulse/uploads
COPY --from=build /opt/venv /opt/venv
COPY apps/api/alembic.ini /app/alembic.ini
COPY LICENSE THIRD_PARTY_NOTICES.md /app/
WORKDIR /app
ENV PATH="/opt/venv/bin:${PATH}"
USER pulse
EXPOSE 8000
CMD ["uvicorn", "--factory", "pulse.main:create_app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
