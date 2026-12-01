from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.service import (
    AssistantService,
)
from app.auth.security import get_auth_settings
from app.auth.service import AuthService
from app.book.service import BookService
from app.core.config import Settings
from app.db.session import get_session
from app.genre.service import GenreService
from app.loan.service import LoanService

# Inject the async session that get_session opens and closes for the request.
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_product_service(session: SessionDep) -> BookService:
    """Create a book service using the request's database session.

    Args:
        session: Asynchronous SQLAlchemy session provided by `get_session`.

    Returns:
        BookService: A new book service instance that uses the provided session.
    """
    return BookService(session)


def get_genre_service(session: SessionDep) -> GenreService:
    """Create a genre service using the request's database session.

    Args:
        session: Asynchronous SQLAlchemy session provided by `get_session`.

    Returns:
        GenreService: A new genre service instance that uses the provided session.
    """
    return GenreService(session)


def get_auth_service(request: Request) -> AuthService:
    """Retrieve the authentication service registered with the application.

    Args:
        request: FastAPI request that provides access to `app.state`.

    Returns:
        AuthService: The instance stored in `request.app.state.auth_service`.

    Raises:
        HTTPException: HTTP 503 with the detail `Authentication service
            is not initialized`
            if the `auth_service` attribute is missing or its value is not an
            instance of `AuthService`.
    """
    service = getattr(request.app.state, "auth_service", None)

    if not isinstance(service, AuthService):
        raise HTTPException(
            status_code=503,
            detail="Authentication service is not initialized",
        )

    return service


def get_assistant_service(request: Request) -> AssistantService:
    """Retrieve the assistant service registered with the application.

    Args:
        request: FastAPI request that provides access to `app.state`.

    Returns:
        AssistantService: The instance stored in `request.app.state.assistant_service`.

    Raises:
        HTTPException: HTTP 503 with the detail `Assistant is disabled` if the
            `assistant_service` attribute is missing or its value is not an
            instance of `AssistantService`.
    """
    service = getattr(
        request.app.state,
        "assistant_service",
        None,
    )

    if not isinstance(service, AssistantService):
        raise HTTPException(
            status_code=503,
            detail="Assistant is disabled",
        )

    return service


def get_loan_service(session: SessionDep) -> LoanService:
    """Create a loan service using the request's database session.

    Args:
            session: Asynchronous SQLAlchemy session provided by `get_session`.

        Returns:
            LoanService: A new genre service instance that uses the provided session.
    """
    return LoanService(session)


# Inject the loan service registered in the application state.
LoanServiceDep = Annotated[
    LoanService,
    Depends(get_loan_service),
]

# Inject the assistant service registered in the application state.
AssistantServiceDep = Annotated[
    AssistantService,
    Depends(get_assistant_service),
]

# Inject a book service created with the request's database session.
BookServiceDep = Annotated[
    BookService,
    Depends(get_product_service),
]

# Inject a Genre service created with the request's database session.
GenreServiceDep = Annotated[
    GenreService,
    Depends(get_genre_service),
]

# Inject the settings used for authentication.
AuthSettingsDep = Annotated[Settings, Depends(get_auth_settings)]

# Inject the authentication service registered in the application state.
AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
