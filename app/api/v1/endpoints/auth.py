from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from app.api.dependencies import AuthServiceDep, AuthSettingsDep
from app.auth.schemas import (
    CurrentUserResponse,
    LoginRequest,
    TokenResponse,
)
from app.auth.security import CurrentUserDep
from app.auth.service import AuthService
from app.auth.tools import AuthRoute, create_access_token
from app.core.exceptions import InvalidCredentialsError

router = APIRouter(route_class=AuthRoute)


def get_auth_service(request: Request) -> AuthService:
    service = getattr(request.app.state, "auth_service", None)

    if not isinstance(service, AuthService):
        raise HTTPException(
            status_code=503,
            detail="Authentication service is not initialized",
        )

    return service


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    settings: AuthSettingsDep,
    service: AuthServiceDep,
) -> TokenResponse:
    if settings.jwt_secret is None:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured",
        )

    try:
        user_id = await service.authenticate(
            email=str(payload.email),
            password=payload.password.get_secret_value(),
        )
    except InvalidCredentialsError:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Authentication service temporarily unavailable",
        ) from None

    token = create_access_token(user_id, settings)

    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"

    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_access_token_minutes * 60,
    )


@router.get("/me", response_model=CurrentUserResponse)
async def get_me(
    user: CurrentUserDep,
    response: Response,
) -> CurrentUserResponse:
    response.headers["Cache-Control"] = "no-store"

    return CurrentUserResponse(
        id=user.id,
        role=user.role,
    )
