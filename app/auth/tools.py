from collections.abc import Callable, Coroutine
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import jwt
from fastapi import HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute

from app.core.config import Settings


class AuthRoute(APIRoute):
    """FastAPI route that uses a common error message for invalid requests.

    If request validation fails, the client receives an HTTP 422 response
    with the message `Invalid authentication request`.
    """

    def get_route_handler(
        self,
    ) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """Build the request handler that applies the authentication error format.

        Returns:
            Callable[[Request], Coroutine[Any, Any, Response]]: An asynchronous
                function that accepts a request and delegates its processing to
                FastAPI's original handler.
        """
        original_handler = super().get_route_handler()

        async def handler(request: Request) -> Response:
            """Process the request and convert validation errors
                into HTTP 422 responses.

            Args:
                request: Request received by the authentication route.

            Returns:
                Response: The response returned by the original handler.

            Raises:
                HTTPException: If the original handler raises `RequestValidationError`.
                    The status code is 422 and the detail is
                    `Invalid authentication request`.
            """
            try:
                return await original_handler(request)
            except RequestValidationError:
                raise HTTPException(
                    status_code=422,
                    detail="Invalid authentication request",
                ) from None

        return handler


def create_access_token(
    user_id: UUID,
    settings: Settings,
) -> str:
    """Generate a JWT access token for a user and sign it with HS256.

    Use the current UTC time for both the issued-at (`iat`) and not-before
    (`nbf`) claims. Set the expiration time (`exp`) by adding
    `jwt_access_token_minutes` minutes to the issue time. Assign each token
    a new UUID as its identifier (`jti`) and set `token_use` to `"access"`.

    Args:
        user_id: User identifier stored as a string in the subject claim (`sub`).
        settings: Settings that provide the signing key, issuer (`iss`),
            audience (`aud`), and token lifetime.

    Returns:
        str: The encoded and signed JWT access token.

    Raises:
        RuntimeError: If `settings.jwt_secret` is `None`.
    """
    if settings.jwt_secret is None:
        raise RuntimeError("JWT signing is not configured")

    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.jwt_access_token_minutes)

    payload = {
        "sub": str(user_id),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "jti": str(uuid4()),
        "token_use": "access",
    }

    return jwt.encode(
        payload,
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
