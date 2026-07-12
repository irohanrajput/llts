from fastapi import APIRouter

from app.core.auth.router import auth_router
from app.domains.businesses.router import business_router
from app.domains.entities.router import entity_router
from app.domains.entries.router import entry_router
from app.domains.lexicon.router import lexicon_router
from app.domains.users.router import user_router

api_router = APIRouter(prefix="/v1")
api_router.include_router(auth_router)
api_router.include_router(user_router)
api_router.include_router(business_router)
api_router.include_router(entry_router)
api_router.include_router(entity_router)
api_router.include_router(lexicon_router)
