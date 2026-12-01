from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from app.auth.tools import create_access_token
from app.core.config import Settings
from app.users.credentials import hash_password
from app.users.models import User, UserRole

TEST_PASSWORD = "BpViz#868BI600000000"


@pytest.fixture
def auth_user_id(clean_database: Engine) -> UUID:
    """Create an active customer in the test database and return its UUID.

    Registers `customer@example.com` with the `UserRole.CUSTOMER` role and
    the hash of `TEST_PASSWORD`. The transaction is committed before
    returning the UUID, allowing API requests to query the account.

    Args:
        clean_database: Test database engine where the user is inserted.

    Returns:
        UUID: Identifier of the created account.
    """
    user_id = uuid4()
    password_hash = hash_password(TEST_PASSWORD)

    with Session(clean_database) as session:
        with session.begin():
            session.add(
                User(
                    id=user_id,
                    email="customer@example.com",
                    password_hash=password_hash,
                    role=UserRole.CUSTOMER.value,
                    is_active=True,
                )
            )

    return user_id


def test_login_and_current_user(
    client: TestClient,
    auth_user_id: UUID,
) -> None:
    """Verify that a customer can log in and retrieve their identity.

    Sends `CUSTOMER@example.com` even though the account is registered
    in lowercase. Checks that the login responds with HTTP 200, the
    `Cache-Control: no-store` header, a `token_type` equal to `bearer`,
    and a positive `expires_in` value.

    Uses the received token to request `GET /api/v1/auth/me` and verifies
    that the response has HTTP 200 and a body containing exactly the
    account UUID and the `customer` role.

    Args:
        client: FastAPI test client.
        auth_user_id: UUID of the active customer expected to be identified.
    """
    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "CUSTOMER@example.com",
            "password": TEST_PASSWORD,
        },
    )

    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-store"

    payload = login.json()
    assert payload["token_type"] == "bearer"
    assert payload["expires_in"] > 0

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {payload['access_token']}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(auth_user_id),
        "role": "customer",
    }


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("customer@example.com", "Incorrect password"),
        ("missing@example.com", TEST_PASSWORD),
    ],
)
def test_login_rejects_invalid_credentials(
    client: TestClient,
    auth_user_id: UUID,
    email: str,
    password: str,
) -> None:
    """Verify that both invalid credential scenarios receive the same error.

    Separately tests an incorrect password for the registered account and
    a non-existent email with the test password. In both cases, the login
    must respond with HTTP 401 and the exact response body
    `{"detail": "Invalid email or password"}`.

    Args:
        client: FastAPI test client.
        auth_user_id: Fixture that creates the reference account before
            each case. The test only requires the account to exist.
        email: Email address submitted in the parameterized test case.
        password: Password submitted in the parameterized test case.
    """
    response = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid email or password"}


def test_signed_token_for_missing_user_is_rejected(
    client: TestClient,
    test_settings: Settings,
    clean_database: Engine,
) -> None:
    """Verify that `/api/v1/auth/me` rejects a token belonging to a non-existent user.

    Signs an access token using the test configuration and a UUID
    with no associated account. Checks that sending it as a Bearer token
    to the protected endpoint results in HTTP 401.

    Args:
        client: FastAPI test client.
        test_settings: Configuration used to sign the token.
        clean_database: Fixture that prepares the database for the test case.
    """
    token = create_access_token(uuid4(), test_settings)

    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401


def test_disabling_user_rejects_existing_token_and_login(
    client: TestClient,
    test_settings: Settings,
    clean_database: Engine,
    auth_user_id: UUID,
) -> None:
    """Verify that deactivating an account prevents its token from being
    used and blocks login.

    Issues an access token while the account is active, then commits the
    change to `is_active=False` in the database. Checks that both the
    request to `/api/v1/auth/me` using the previously issued token and
    a new login attempt with valid credentials receive HTTP 401.

    Args:
        client: FastAPI test client.
        test_settings: Configuration used to sign the token.
        clean_database: Database engine used to deactivate the account.
        auth_user_id: UUID of the account that receives the token and is
            subsequently deactivated.
    """
    token = create_access_token(auth_user_id, test_settings)

    with Session(clean_database) as session:
        with session.begin():
            session.execute(
                update(User).where(User.id == auth_user_id).values(is_active=False)
            )

    protected_response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert protected_response.status_code == 401

    login_response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer@example.com",
            "password": TEST_PASSWORD,
        },
    )
    assert login_response.status_code == 401


def test_login_validation_does_not_echo_password(
    client: TestClient,
) -> None:
    """Verify that login validation errors omit the submitted password.

    Sends a 129-character password, one character longer than the
    maximum allowed length. Checks that the API responds with HTTP 422
    and the exact response body
    `{"detail": "Invalid authentication request"}`. Also verifies that
    the complete password is absent from the response text.

    Args:
        client: FastAPI test client.
    """
    password = "x" * 129

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer@example.com",
            "password": password,
        },
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid authentication request"}
    assert password not in response.text
