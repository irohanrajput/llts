from fastapi import APIRouter, Depends

from app.core.auth.service import current_user
from app.domains.users.models import User
from app.domains.users.schema import UserOut

user_router = APIRouter(prefix="/users", tags=["users"])


@user_router.get("/me")
async def me(user: User = Depends(current_user)) -> UserOut:
    """Who am I, and which business am I in. business_id is null until you join one."""
    return user
