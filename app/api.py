from fastapi import APIRouter

from app.core.auth.router import auth_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(auth_router)
