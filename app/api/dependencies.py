from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import CurrentUser
from app.auth.security import get_auth_settings, require_admin
from app.auth.service import AuthService
from app.book.service import BookService
from app.core.config import Settings
from app.db.session import get_session

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_product_service(session: SessionDep) -> BookService:
    return BookService(session)


def get_auth_service(request: Request) -> AuthService:
    service = getattr(request.app.state, "auth_service", None)

    if not isinstance(service, AuthService):
        raise HTTPException(
            status_code=503,
            detail="Authentication service is not initialized",
        )

    return service


BookServiceDep = Annotated[
    BookService,
    Depends(get_product_service),
]

AdminUserDep = Annotated[CurrentUser, Depends(require_admin)]

AuthSettingsDep = Annotated[Settings, Depends(get_auth_settings)]
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
