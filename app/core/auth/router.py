from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.schemas import LoginIn, SignupIn, TokenOut
from app.core.auth.service import AuthService
from app.core.db.session import get_session
from app.domains.users.schema import UserOut

auth_router = APIRouter(prefix="/auth", tags=["auth"])


def get_service(session: AsyncSession = Depends(get_session)) -> AuthService:
    return AuthService(session)


@auth_router.post("/signup", status_code=201)
async def signup(payload: SignupIn, service: AuthService = Depends(get_service)) -> UserOut:
    return await service.signup(payload.username, payload.name, payload.password)


@auth_router.post("/login")
async def login(payload: LoginIn, service: AuthService = Depends(get_service)) -> TokenOut:
    token = await service.login(payload.username, payload.password)
    return TokenOut(access_token=token)
