"""Signup and login."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token, hash_password, verify_password
from app.users.models import User


class UsernameTaken(Exception):
    pass


async def signup(session: AsyncSession, username: str, name: str, password: str) -> User:
    user = User(username=username, name=name, password_hash=hash_password(password))
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise UsernameTaken from None
    return user


async def login(session: AsyncSession, username: str, password: str) -> str | None:
    user = await session.scalar(select(User).where(User.username == username))
    if user is None or not verify_password(password, user.password_hash):
        return None
    return create_access_token(user.id)
