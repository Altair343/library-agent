from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import SQLAlchemyError

from app.auth.schemas import CurrentUser, DecodedAccessToken
from app.core.config import Settings
from app.core.exceptions import InvalidAccessTokenError
from app.db.session import Database
from app.users.models import User, UserRole

# Let get_current_user return HTTP 401 when
# Bearer credentials are missing.
bearer = HTTPBearer(auto_error=False)


def decode_access_token(
    token: str,
    settings: Settings,
) -> DecodedAccessToken:
    """Verify an access JWT and extract the user ID.

    Verify the signature using HS256 and the configured key. Validate the issuer
    (`iss`), audience (`aud`), and time-based claims (`iat`, `nbf`, and `exp`).
    Require `token_use` to equal `"access"` and `sub` to be a string that can
    be parsed as a UUID.

    Args:
        token: JWT received from the client without the `Bearer` prefix.
        settings: Configuration that provides the verification key, expected
            issuer, and expected audience.

    Returns:
        DecodedAccessToken: Identity extracted from the token, with the user's
            UUID in the `id` attribute.

    Raises:
        RuntimeError: If `settings.jwt_secret` is `None`.
        InvalidAccessTokenError: If JWT verification fails, a required claim
            is missing, `token_use` differs from `"access"`, or `sub` is not
            a string containing a valid UUID.
    """
    if settings.jwt_secret is None:
        raise RuntimeError("JWT verification is not configured")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": [
                    "sub",
                    "exp",
                    "iat",
                    "nbf",
                    "iss",
                    "aud",
                    "token_use",
                ],
            },
        )

        if payload["token_use"] != "access":
            raise InvalidAccessTokenError("Unexpected token use")

        subject = payload["sub"]

        if not isinstance(subject, str):
            raise InvalidAccessTokenError("Invalid subject")

        user_id = UUID(subject)

    except (jwt.InvalidTokenError, ValueError) as exc:
        raise InvalidAccessTokenError("Invalid access token") from exc

    return DecodedAccessToken(id=user_id)


def get_auth_settings(request: Request) -> Settings:
    """Retrieve the authentication settings from the application state.

    Args:
        request: FastAPI request that provides access to `app.state`.

    Returns:
        Settings: The instance stored in `request.app.state.settings`.

    Raises:
        RuntimeError: If the `settings` attribute is missing or its value
            is not an instance of `Settings`.
    """
    settings = getattr(request.app.state, "settings", None)

    if not isinstance(settings, Settings):
        raise RuntimeError("Application settings are not initialized")

    return settings


def get_auth_database(request: Request) -> Database:
    """Retrieve the database instance registered with the application.

    Args:
        request: FastAPI request that provides access to `app.state`.

    Returns:
        Database: The instance stored in `request.app.state.database`.

    Raises:
        RuntimeError: If the `database` attribute is missing or its value
            is not an instance of `Database`.
    """
    database = getattr(request.app.state, "database", None)

    if not isinstance(database, Database):
        raise RuntimeError("Database is not initialized")

    return database


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer),
    ],
    settings: Annotated[Settings, Depends(get_auth_settings)],
    database: Annotated[Database, Depends(get_auth_database)],
) -> CurrentUser:
    """Authenticate the request and retrieve the user's current role.

    Verify the access token and use the UUID in the `sub` claim to look up
    the account in the database. The account must exist and be active. Read
    the current role from the user's record at the time of the lookup.

    Args:
        credentials: Credentials extracted from the `Authorization` header.
            May be `None` if the request lacks Bearer credentials.
        settings: Configuration used to verify the JWT.
        database: Database instance that provides a session for the account lookup.

    Returns:
        CurrentUser: The authenticated user's ID and current role.

    Raises:
        HTTPException: HTTP 401 if credentials are missing, the token is
            invalid, or the account is missing or inactive. The response
            includes the `WWW-Authenticate: Bearer` header.
        HTTPException: HTTP 503 if the JWT key is missing or a SQLAlchemy
            error occurs while accessing the database.
        ValueError: If the stored role does not match a `UserRole` value.
    """
    unauthorized = HTTPException(
        status_code=401,
        detail="Invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    if settings.jwt_secret is None:
        raise HTTPException(
            status_code=503,
            detail="Authentication is not configured",
        )

    try:
        token_identity = decode_access_token(
            credentials.credentials,
            settings,
        )
    except InvalidAccessTokenError:
        raise unauthorized from None

    try:
        async with database.session_factory() as session:
            user = await session.get(User, token_identity.id)

            if user is None or not user.is_active:
                raise unauthorized

            current_user = CurrentUser(
                id=user.id,
                role=UserRole(user.role),
            )

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Authentication service temporarily unavailable",
        ) from None

    return current_user


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


async def require_admin(
    current_user: CurrentUserDep,
) -> CurrentUser:
    """Require the administrator role to access the route.

    Args:
        current_user: Authenticated user provided by `get_current_user`.

    Returns:
        CurrentUser: The same instance passed in if its role is `UserRole.ADMIN`.

    Raises:
        HTTPException: HTTP 403 if the authenticated user's role differs
            from `UserRole.ADMIN`.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Administrator permissions required",
        )

    return current_user


async def require_customer(
    current_user: CurrentUserDep,
) -> CurrentUser:
    """Require the customer role to access the route.

    Args:
        current_user: Authenticated user provided by `get_current_user`.

    Returns:
        CurrentUser: The authenticated customer.

    Raises:
        HTTPException: HTTP 403 if the authenticated user's role differs
            from `UserRole.CUSTOMER`.
    """
    if current_user.role != UserRole.CUSTOMER:
        raise HTTPException(
            status_code=403,
            detail="Customer permissions required",
        )

    return current_user
