from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service
from app.auth.schemas import LoginIn, SignupIn, TokenOut, UserOut
from app.db.session import get_session

auth_router = APIRouter(prefix="/auth", tags=["auth"])


@auth_router.post("/signup", response_model=UserOut, status_code=201)
async def signup(
    payload: SignupIn,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> UserOut:
    try:
        user = await service.signup(session, payload.username, payload.name, payload.password)
    except service.UsernameTaken:
        raise HTTPException(status_code=409, detail="Username already taken")
    return user


@auth_router.post("/login", response_model=TokenOut)
async def login(
    payload: LoginIn,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenOut:
    token = await service.login(session, payload.username, payload.password)
    if token is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return TokenOut(access_token=token)
