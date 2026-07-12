import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.auth.service import AuthService
from app.core.db.session import get_session
from app.domains.businesses.schema import (
    AddUserIn,
    BusinessCreate,
    BusinessOut,
    BusinessUpdate,
)
from app.domains.businesses.service import BusinessService
from app.domains.users.schema import UserOut

business_router = APIRouter(prefix="/businesses", tags=["businesses"])


def get_service(session: AsyncSession = Depends(get_session)) -> BusinessService:
    return BusinessService(session)


@business_router.post("", status_code=201)
async def create_business(
    payload: BusinessCreate,
    service: BusinessService = Depends(get_service),
    caller_id: uuid.UUID = Depends(AuthService.get_user_id_from_jwt),
) -> BusinessOut:
    return await service.create(payload.name, caller_id)


@business_router.get("/{business_id}")
async def get_business(
    business_id: uuid.UUID,
    service: BusinessService = Depends(get_service),
    caller_id: uuid.UUID = Depends(AuthService.get_user_id_from_jwt),
) -> BusinessOut:
    return await service.get(business_id, caller_id)


@business_router.patch("/{business_id}")
async def update_business(
    business_id: uuid.UUID,
    payload: BusinessUpdate,
    service: BusinessService = Depends(get_service),
    caller_id: uuid.UUID = Depends(AuthService.get_user_id_from_jwt),
) -> BusinessOut:
    return await service.update(business_id, payload.name, caller_id)


@business_router.delete("/{business_id}", status_code=204)
async def delete_business(
    business_id: uuid.UUID,
    delete_users: bool = False,  # False: members are detached. True: members are deleted too.
    service: BusinessService = Depends(get_service),
    caller_id: uuid.UUID = Depends(AuthService.get_user_id_from_jwt),
) -> None:
    await service.delete(business_id, caller_id, delete_users)


@business_router.post("/{business_id}/users", status_code=201)
async def add_user(
    business_id: uuid.UUID,
    payload: AddUserIn,
    service: BusinessService = Depends(get_service),
    caller_id: uuid.UUID = Depends(AuthService.get_user_id_from_jwt),
) -> UserOut:
    return await service.add_user(business_id, payload.user_id, caller_id)
