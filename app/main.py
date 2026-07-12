from fastapi import FastAPI

from app.api import api_router
from app.core.config import get_settings
from app.health import health_router


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(title=settings.app_name)
    app.include_router(health_router)
    app.include_router(api_router)

    return app


app = create_app()
