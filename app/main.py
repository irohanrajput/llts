from fastapi import FastAPI

from app.api import api_router
from app.core.config import settings
from app.health import health_router

app = FastAPI(title=settings.app_name)
app.include_router(health_router)
app.include_router(api_router)
