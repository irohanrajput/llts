"""Everything auth: password hashing, JWT, signup and login."""

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db.session import get_session
from app.core.logging import get_logger
from app.domains.users.models import User

logger = get_logger(__name__)


class AuthService:
    def __init__(self, session: AsyncSession):
        self.session = session

    @staticmethod
    def hash_password(password: str) -> str:
        return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

    @staticmethod
    def verify_password(password: str, password_hash: str) -> bool:
        return bcrypt.checkpw(password.encode(), password_hash.encode())

    @staticmethod
    def create_access_token(user_id: uuid.UUID) -> str:
        payload = {
            "sub": str(user_id),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_ttl_min),
        }
        return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")

    @staticmethod
    def get_user_id_from_jwt(request: Request) -> uuid.UUID:
        """FastAPI dependency: the caller's user id, read from the Bearer token."""
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Not authenticated")

        try:
            payload = jwt.decode(
                auth.removeprefix("Bearer "), settings.jwt_secret, algorithms=["HS256"]
            )
            return uuid.UUID(payload["sub"])
        except (jwt.PyJWTError, KeyError, ValueError) as exc:
            logger.info("rejected a token: %s", exc)
            raise HTTPException(status_code=401, detail="Invalid or expired token") from exc

    async def signup(self, username: str, name: str, password: str) -> User:
        user = User(username=username, name=name, password_hash=self.hash_password(password))
        self.session.add(user)

        try:
            await self.session.commit()
        except IntegrityError as exc:
            # the UNIQUE index on username is the arbiter: two racing signups both pass
            # any pre-check we could write, and only the constraint stops the second one
            await self.session.rollback()
            logger.info("signup rejected, username taken: %s", username)
            raise HTTPException(status_code=409, detail="Username already taken") from exc

        logger.info("user signed up: %s (%s)", username, user.id)
        return user

    async def login(self, username: str, password: str) -> str:
        user = await self.session.scalar(select(User).where(User.username == username))

        # same error for both cases — never reveal which half failed
        if user is None or not self.verify_password(password, user.password_hash):
            logger.info("failed login for username: %s", username)
            raise HTTPException(status_code=401, detail="Invalid username or password")

        logger.info("user logged in: %s (%s)", username, user.id)
        return self.create_access_token(user.id)


async def current_user(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> User:
    """The caller, resolved once per request. The token carries identity; the business
    is read from the DB so that revoking membership takes effect immediately."""
    user = await session.get(User, AuthService.get_user_id_from_jwt(request))
    if user is None:
        raise HTTPException(status_code=401, detail="User no longer exists")
    return user


async def current_member(user: User = Depends(current_user)) -> User:
    """A caller who belongs to a business. Every tenant-scoped endpoint depends on
    this, so no service has to do auth."""
    if user.business_id is None:
        raise HTTPException(status_code=403, detail="You must belong to a business")
    return user
