import asyncio
import os
import subprocess
import sys
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, insert, text

from app.book.models import Book
from app.core.config import Settings
from app.genre.models import Genre, book_genre
from app.main import create_app
from app.users.credentials import hash_password
from app.users.models import User, UserRole

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_LOGIN_PASSWORD = "BpViz#868BI600000000"


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Build the integration test settings for the pytest session.

    Use the `library_agent_test` PostgreSQL database at `127.0.0.1:5434`
    with debug mode disabled.

    Args:
        None.

    Returns:
        Settings: Settings shared by the migrations and the application
            instances created during testing.

    Raises:
        pydantic.ValidationError: If a configuration value violates a
            constraint defined in `Settings`.
    """
    return Settings(
        environment="test",
        debug=False,
        db_host="127.0.0.1",
        db_port=5434,
        db_name="library_agent_test",
        db_user="library_test",
        db_password=SecretStr("local_test_only"),
        db_pool_size=2,
        db_max_overflow=0,
        db_pool_timeout=5,
        db_connect_timeout=5,
        ai_enabled=False,
        openai_api_key=None,
        jwt_secret=SecretStr("integration-test-secret-" * 4),
        jwt_issuer="library-agent",
        jwt_audience="library-agent-api",
    )


@pytest.fixture(scope="session")
def migrated_database(test_settings: Settings) -> Iterator[Engine]:
    """Apply the migrations and yield a synchronous SQLAlchemy engine.

    Verify the environment, host, port, database name, and username before
    running `alembic upgrade head`. The Alembic subprocess receives the test
    database connection settings through environment variables.

    Args:
        test_settings: Database settings for the integration tests.

    Yields:
        Engine: A synchronous engine configured to use the migrated database.
            At the end of the pytest session, the fixture calls `engine.dispose()`
            to release connection pool resources.

    Raises:
        RuntimeError: If the settings do not match the expected test database
            configuration.
        subprocess.CalledProcessError: If Alembic exits with a nonzero status code.
        subprocess.TimeoutExpired: If Alembic takes longer than 60 seconds.
    """
    if (
        test_settings.environment != "test"
        or test_settings.db_host != "127.0.0.1"
        or test_settings.db_port != 5434
        or test_settings.db_name != "library_agent_test"
        or test_settings.db_user != "library_test"
    ):
        raise RuntimeError("Unexpected integration test database")

    migration_env = os.environ.copy()
    migration_env.update(
        {
            "LIBRARY_ENVIRONMENT": "test",
            "LIBRARY_DEBUG": "false",
            "LIBRARY_DB_HOST": test_settings.db_host,
            "LIBRARY_DB_PORT": str(test_settings.db_port),
            "LIBRARY_DB_NAME": test_settings.db_name,
            "LIBRARY_DB_USER": test_settings.db_user,
            "LIBRARY_DB_PASSWORD": (test_settings.db_password.get_secret_value()),
        }
    )

    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=migration_env,
        check=True,
        timeout=60,
    )

    engine = create_engine(
        test_settings.database_url,
        connect_args={"connect_timeout": 5},
    )

    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def clean_database(migrated_database: Engine) -> Iterator[Engine]:
    """Clear books, genres, book-genre links, and users
    before and after each test.

    Run `TRUNCATE TABLE nameTable RESTART IDENTITY` in two separate transactions.
    Each cleanup removes all rows and restarts the sequences owned by the
    table's columns. The fixture attempts the final cleanup even if the test
    fails.

    Args:
        migrated_database: Engine for the test database with migrations applied.

    Yields:
        Engine: The same engine after the initial cleanup transaction commits.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: If either cleanup transaction fails.
    """
    statement = text(
        """
        TRUNCATE TABLE
            book_loan,
            book_genre,
            book,
            conversations,
            conversation_turns,
            genre,
            users
        RESTART IDENTITY
        """
    )
    with migrated_database.begin() as connection:
        connection.execute(statement)

    try:
        yield migrated_database
    finally:
        with migrated_database.begin() as connection:
            connection.execute(statement)


@pytest.fixture
def seeded_genres(clean_database: Engine) -> dict[str, int]:
    """Insert catalog genres and return their database IDs keyed by name."""
    rows = [
        {"name": "Clásicos"},
        {"name": "Fantasía"},
        {"name": "Poesía"},
        {"name": "Terror"},
    ]

    statement = insert(Genre).returning(Genre.name, Genre.id)

    with clean_database.begin() as connection:
        result = connection.execute(statement, rows)
        genre_ids = {name: genre_id for name, genre_id in result}

    return genre_ids


@pytest.fixture
def seeded_books(
    clean_database: Engine,
    seeded_genres: dict[str, int],
) -> dict[str, int]:
    """Insert two active books and one inactive book with authors and
        genres for catalog tests.

    Insert all three books in a single transaction and use `RETURNING` to
    retrieve each book's assigned ID. Commit the transaction before returning
    the IDs so the application can query the books from its own session.

    Args:
        clean_database: Engine for the test database with an empty `book` table.
        seeded_genres:
    Returns:
        dict[str, int]: A mapping from each book's ISBN to its database ID.

    Raises:
        sqlalchemy.exc.SQLAlchemyError: If an insert fails, an ID cannot be
            retrieved, or the transaction cannot be committed.
    """
    rows = [
        {
            "title": "La muerte de Ivan Ilich",
            "isbn": "9788491058366",
            "author": "Lev Tólstoi",
            "description": (
                "A los cuarenta y un años de edad, Lev Tólstoi sufrió una"
                " profunda crisis existencial"
            ),
            "stock": 2,
            "loan": 0,
            "date_publication": "28 de mayo de 2026",
            "is_active": True,
        },
        {
            "title": "La Metamorfosis",
            "isbn": "9788446054733",
            "author": "Franz Kafka",
            "description": (
                "En la que su protagonista, el viajante Gregor Samsa, "
                "convertido en un bicho enorme y sumido en la más absoluta "
                "incomunicación,"
            ),
            "stock": 3,
            "loan": 0,
            "date_publication": "6 de junio de 2024",
            "is_active": True,
        },
        {
            "title": "Las Flores Del Mal",
            "isbn": "9788410109681",
            "author": "Charles Baudelaire",
            "description": "Las Flores Del Mal",
            "stock": 4,
            "loan": 1,
            "date_publication": "",
            "is_active": False,
        },
    ]

    genres_by_isbn = {
        "9788491058366": ["Clásicos"],
        "9788446054733": ["Clásicos", "Fantasía"],
        "9788410109681": ["Poesía"],
    }

    book_ids: dict[str, int] = {}

    with clean_database.begin() as connection:
        for row in rows:
            statement = insert(Book).values(**row).returning(Book.id)
            book_id = connection.execute(statement).scalar_one()
            book_ids[str(row["isbn"])] = book_id

        links = [
            {"book_id": book_ids[isbn], "genre_id": seeded_genres[genre_name]}
            for isbn, genre_names in genres_by_isbn.items()
            for genre_name in genre_names
        ]
        connection.execute(insert(book_genre), links)

    return book_ids


def _build_client(application: FastAPI) -> TestClient:
    """Build a test client using the project's Windows event-loop settings."""
    return TestClient(
        application,
        backend="asyncio",
        backend_options={"loop_factory": asyncio.SelectorEventLoop},
    )


@contextmanager
def _authenticated_client(
    settings: Settings,
    database: Engine,
    role: UserRole,
    email: str | None = None,
) -> Generator[TestClient, None, None]:
    """Create an active test user, log in, and yield a Bearer-authenticated client."""
    email = email or f"{role.value}@example.com"
    password_hash = hash_password(TEST_LOGIN_PASSWORD)

    # Commit before login so the API can read the user from its own session.
    with database.begin() as connection:
        connection.execute(
            insert(User).values(
                id=uuid4(),
                email=email,
                password_hash=password_hash,
                role=role.value,
                is_active=True,
            )
        )

    with _build_client(create_app(settings)) as test_client:
        response = test_client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": TEST_LOGIN_PASSWORD},
        )

        assert response.status_code == 200, (
            f"Test login failed for role {role.value}: "
            f"HTTP {response.status_code} {response.text}"
        )

        access_token = response.json()["access_token"]
        assert isinstance(access_token, str) and access_token

        test_client.headers["Authorization"] = f"Bearer {access_token}"
        yield test_client


@pytest.fixture
def client(
    test_settings: Settings,
    clean_database: Engine,
) -> Iterator[TestClient]:
    """Provide an HTTP client for testing the FastAPI application.

    Create the application with the test settings and run its lifespan within
    the `TestClient` context. Use the asyncio backend with `SelectorEventLoop`.

    Args:
        test_settings: Settings passed to `create_app`.
        clean_database: Fixture that prepares the tables before the client
            opens and cleans them after it closes.

    Yields:
        TestClient: An HTTP client ready to use after application startup.
            Exiting the context triggers application shutdown.
    """
    """Provide an anonymous client with a clean integration database."""
    with _build_client(create_app(test_settings)) as test_client:
        yield test_client


@pytest.fixture
def reader_client(
    test_settings: Settings,
    clean_database: Engine,
) -> Iterator[TestClient]:
    """Provide an authenticated customer for integration tests."""
    with _authenticated_client(
        test_settings,
        clean_database,
        UserRole.CUSTOMER,
    ) as test_client:
        yield test_client


@pytest.fixture
def another_reader_client(
    test_settings: Settings,
    clean_database: Engine,
) -> Iterator[TestClient]:
    """Provide an authenticated customer for integration tests."""
    with _authenticated_client(
        test_settings,
        clean_database,
        UserRole.CUSTOMER,
        email="another-customer@example.com",
    ) as test_client:
        yield test_client


@pytest.fixture
def admin_client(
    test_settings: Settings,
    clean_database: Engine,
) -> Iterator[TestClient]:
    """Provide an authenticated administrator for integration tests."""
    with _authenticated_client(
        test_settings,
        clean_database,
        UserRole.ADMIN,
    ) as test_client:
        yield test_client
