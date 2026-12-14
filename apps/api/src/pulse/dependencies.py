"""Request-scoped access to application state, for FastAPI dependencies."""

from fastapi import Request

from pulse.config import Settings


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings
