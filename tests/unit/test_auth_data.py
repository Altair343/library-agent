from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.auth.security import CurrentUserDep, get_auth_database
from app.core.config import Settings

TEST_SECRET = "test-only-secret-" * 4
USER_ID = "11111111-1111-4111-8111-111111111111"


def make_token(
    *,
    secret: str = TEST_SECRET,
    expires_in: int = 300,
    audience: str = "library-agent-api",
    issuer: str = "library-agent",
    subject: str = USER_ID,
    token_use: str = "access",
    omit: str | None = None,
) -> str:
    """Generate an HS256-signed JWT for authentication tests.

    Set `iat` and `nbf` to ten seconds before the current UTC time. By default,
    the token identifies the test user and expires in five minutes. The arguments
    let each test case vary one condition at a time.

    Args:
        secret: Key used to sign the token.
        expires_in: Number of seconds from now until the token expires (`exp`).
            A negative value produces an already expired token.
        audience: Audience to include in `aud`.
        issuer: Issuer to include in `iss`.
        subject: Identifier to include as a string in `sub`.
        token_use: Declared use of the token. Defaults to `"access"`.
        omit: Name of the claim to remove before signing the token.
            If `None`, keep all claims.

    Returns:
        str: JWT signed with the specified key and containing the specified claims.

    Raises:
        KeyError: If `omit` names a claim that does not exist in the payload.
    """
    now = datetime.now(UTC)

    payload: dict[str, object] = {
        "sub": subject,
        "iss": issuer,
        "aud": audience,
        "iat": now - timedelta(seconds=10),
        "nbf": now - timedelta(seconds=10),
        "exp": now + timedelta(seconds=expires_in),
        "token_use": token_use,
    }

    if omit is not None:
        payload.pop(omit)

    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture
def auth_app() -> FastAPI:
    """Create a FastAPI test application with a protected route.

    Configure the JWT verification key, expected issuer, and expected audience.
    Override `get_auth_database` to provide a mock database with a single
    active user whose role is `customer` and whose ID is `USER_ID`.

    The `GET /private` route uses `CurrentUserDep`, so each request to that
    route goes through the application's authentication logic.

    Returns:
        FastAPI: Test application with the protected route and the database
            dependency override.
    """
    application = FastAPI()

    application.state.settings = Settings(
        environment="test",
        db_password=SecretStr("local_test_only"),
        jwt_secret=SecretStr(TEST_SECRET),
        jwt_issuer="library-agent",
        jwt_audience="library-agent-api",
    )

    stored_user = SimpleNamespace(
        id=UUID(USER_ID),
        is_active=True,
        role="customer",
    )

    async def find_user(model: object, user_id: UUID) -> SimpleNamespace | None:
        """Simulate a user lookup by ID using `session.get`.

        Args:
            model: Model argument accepted to match the `session.get` signature.
                The simulated lookup checks only the user ID.
            user_id: UUID to compare with the test user's ID.

        Returns:
            SimpleNamespace | None: The mock user if the UUID matches, or `None`
                if a different ID is requested.
        """
        return stored_user if user_id == stored_user.id else None

    session = MagicMock()
    session.get = AsyncMock(side_effect=find_user)

    database = MagicMock()
    database.session_factory.return_value.__aenter__.return_value = session

    application.dependency_overrides[get_auth_database] = lambda: database

    @application.get("/private")
    def private_endpoint(user: CurrentUserDep) -> dict[str, str]:
        """Return the authenticated user's ID so the test can verify their identity.

        Args:
            user: Authenticated user provided by FastAPI through `CurrentUserDep`.

        Returns:
            dict[str, str]: A dictionary mapping `user_id` to the string
                representation of the user's UUID.
        """
        return {"user_id": str(user.id)}

    return application


def test_valid_token_returns_verified_identity(
    auth_app: FastAPI,
) -> None:
    """Verify that a valid token grants access to the expected user's identity.

    Send the token in the `Authorization` header using the Bearer scheme.
    Check that `GET /private` returns HTTP 200 and that the JSON response body
    equals `{"user_id": USER_ID}`.

    Args:
        auth_app: Test application that recognizes the user identified by `USER_ID`.
    """
    with TestClient(auth_app) as client:
        response = client.get(
            "/private",
            headers={"Authorization": f"Bearer {make_token()}"},
        )

    assert response.status_code == 200
    assert response.json() == {"user_id": USER_ID}


@pytest.mark.parametrize(
    "token",
    [
        None,
        "not-a-jwt",
        make_token(secret="wrong-signing-secret-" * 4),
        make_token(expires_in=-60),
        make_token(audience="another-api"),
        make_token(issuer="another-issuer"),
        make_token(subject="not-a-uuid"),
        make_token(token_use="refresh"),
        make_token(omit="exp"),
    ],
    ids=[
        "missing",
        "malformed",
        "wrong-signature",
        "expired",
        "wrong-audience",
        "wrong-issuer",
        "invalid-subject",
        "wrong-token-use",
        "missing-expiration",
    ],
)
def test_invalid_token_returns_401(
    auth_app: FastAPI,
    token: str | None,
) -> None:
    """Verify that all nine authentication failure cases receive the same response.

    Cover a missing `Authorization` header, a malformed JWT, an invalid
    signature, an expired token, an incorrect audience, an incorrect issuer,
    a `sub` claim that is not a valid UUID, a `token_use` value of `"refresh"`,
    and a missing `exp` claim.

    In each case, `GET /private` must return HTTP 401 with the
    `WWW-Authenticate: Bearer` header and the exact JSON body
    `{"detail": "Invalid or missing access token"}`.

    Args:
        auth_app: Test application that exposes the protected route.
        token: Token for the parameterized test case. If `None`, send the
            request without the `Authorization` header.
    """
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}

    with TestClient(auth_app) as client:
        response = client.get("/private", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {
        "detail": "Invalid or missing access token",
    }
