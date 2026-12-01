from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.engine import Engine

from app.book.models import Book
from app.loan.models import BookLoan
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
import pytest
from collections.abc import Sequence
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


def test_customer_can_create_loan(
    reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Verify that an authenticated customer can create a book loan.

    Check that the endpoint returns HTTP 201, the loan contains the expected
    book ID, and its due date is fourteen days after the borrowing date.
    Also verify that the book's available loan decreases by one.

    Args:
        reader_client: Authenticated customer test client.
        clean_database: Synchronous engine connected to the integration database.
        seeded_books: Mapping of test ISBNs to their database IDs.
    """
    book_id = seeded_books["9788491058366"]

    response = reader_client.post(
        "/api/v1/loan",
        json={"book_id": book_id},
    )

    assert response.status_code == 201

    body = response.json()

    assert body["book_id"] == book_id
    assert body["returned_at"] is None

    borrowed_at = datetime.fromisoformat(body["borrowed_at"].replace("Z", "+00:00"))
    due_at = datetime.fromisoformat(body["due_at"].replace("Z", "+00:00"))

    assert due_at - borrowed_at == timedelta(days=14)

    with clean_database.connect() as connection:
        stock = connection.execute(
            select(Book.loan).where(Book.id == book_id)
        ).scalar_one()

        loan = connection.execute(
            select(BookLoan.user_id, BookLoan.book_id).where(BookLoan.id == body["id"])
        ).one()

    assert stock == 1
    assert loan.user_id is not None
    assert loan.book_id == book_id


def test_create_loan_returns_409_when_book_is_out_of_stock(
    reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Verify that a customer cannot borrow a book without available loan.

    Set the selected book's loan to zero and verify that the endpoint
    returns HTTP 409 without creating a loan.

    Args:
        reader_client: Authenticated customer test client.
        clean_database: Synchronous engine connected to the integration database.
        seeded_books: Mapping of test ISBNs to their database IDs.
    """
    book_id = seeded_books["9788491058366"]

    with clean_database.begin() as connection:
        connection.execute(
            update(Book).where(Book.id == book_id).values(stock=0).values(loan=0)
        )

    response = reader_client.post(
        "/api/v1/loan",
        json={"book_id": book_id},
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Book is out of loan."}

    with clean_database.connect() as connection:
        loan_count = connection.execute(
            select(BookLoan.id).where(BookLoan.book_id == book_id)
        ).all()

        stock = connection.execute(
            select(Book.loan).where(Book.id == book_id)
        ).scalar_one()

    assert loan_count == []
    assert stock == 0


def test_create_loan_returns_404_for_inactive_book(
    reader_client: TestClient,
    seeded_books: dict[str, int],
) -> None:
    """Verify that an inactive book cannot be borrowed.

    Args:
        reader_client: Authenticated customer test client.
        seeded_books: Mapping of test ISBNs to their database IDs.
    """
    book_id = seeded_books["9788410109681"]

    response = reader_client.post(
        "/api/v1/loan",
        json={"book_id": book_id},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found."}


def test_create_loan_returns_404_for_missing_book(
    reader_client: TestClient,
) -> None:
    """Verify that a nonexistent book cannot be borrowed.

    Args:
        reader_client: Authenticated customer test client.
    """
    response = reader_client.post(
        "/api/v1/loan",
        json={"book_id": 90},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found."}


def test_admin_cannot_create_loan(
    admin_client: TestClient,
    seeded_books: dict[str, int],
) -> None:
    """Verify that administrators cannot access customer loan operations.

    Args:
        admin_client: Authenticated administrator test client.
        seeded_books: Mapping of test ISBNs to their database IDs.
    """
    book_id = seeded_books["9788491058366"]

    response = admin_client.post(
        "/api/v1/loan",
        json={"book_id": book_id},
    )

    assert response.status_code == 403
    assert response.json() == {"detail": "Customer permissions required"}


def test_concurrent_customers_cannot_borrow_the_last_book(
    reader_client: TestClient,
    another_reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Verify that concurrent customers cannot borrow the same last copy.

    Set the book inventory to one available copy and submit two loan
    requests concurrently using different customers.

    Verify that exactly one request succeeds, the other receives HTTP 409,
    and only one active loan is created.

    Args:
        reader_client: Authenticated client belonging to the first customer.
        another_reader_client: Authenticated client belonging to another customer.
        clean_database: Synchronous engine connected to the integration database.
        seeded_books: Mapping of test ISBNs to their database IDs.
    """
    book_id = seeded_books["9788491058366"]

    with clean_database.begin() as connection:
        connection.execute(
            update(Book)
            .where(Book.id == book_id)
            .values(stock=1, loan=0)
        )

    barrier = Barrier(2)

    def create_loan(client: TestClient) -> int:
        barrier.wait()

        response = client.post(
            "/api/v1/loan",
            json={"book_id": book_id},
        )

        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        first_request = executor.submit(create_loan, reader_client)
        second_request = executor.submit(create_loan, another_reader_client)

        status_codes = [
            first_request.result(),
            second_request.result(),
        ]

    assert sorted(status_codes) == [201, 409]

    with clean_database.connect() as connection:
        book = connection.execute(
            select(Book.stock, Book.loan).where(Book.id == book_id)
        ).one()

        loans = connection.execute(
            select(BookLoan.id).where(
                BookLoan.book_id == book_id,
                BookLoan.returned_at.is_(None),
            )
        ).all()

    assert book.stock == 1
    assert book.loan == 1
    assert len(loans) == 1

def test_concurrent_requests_cannot_exceed_active_loan_limit(
    reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Ensure concurrent requests cannot exceed the active loan limit."""

    book_id = seeded_books["9788491058366"]

    # Increase the physical stock to allow all five loans.
    with clean_database.begin() as connection:
        connection.execute(
            update(Book)
            .where(Book.id == book_id)
            .values(stock=10, loan=0)
        )

    # Create four active loans for the authenticated customer.
    user_id = None
    for _ in range(4):
        response = reader_client.post(
            "/api/v1/loan",
            json={"book_id": book_id},
        )
        assert response.status_code == 201

        if user_id is None:
            user_id = response.json()["user_id"]

    assert user_id is not None

    barrier = Barrier(2)

    def create_loan() -> int:
        barrier.wait()

        response = reader_client.post(
            "/api/v1/loan",
            json={"book_id": book_id},
        )
        return response.status_code

    # Submit two requests concurrently for the same customer.
    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(create_loan)
        second = executor.submit(create_loan)

        status_codes = [first.result(), second.result()]

    assert sorted(status_codes) == [201, 409]

    # Verify that the customer has exactly five active loans.
    with clean_database.connect() as connection:
        active_loans = connection.execute(
            select(BookLoan.id).where(
                BookLoan.user_id == user_id,
                BookLoan.returned_at.is_(None),
            )
        ).all()

        book = connection.execute(
            select(Book.stock, Book.loan).where(Book.id == book_id)
        ).one()

    assert len(active_loans) == 5
    assert book.stock == 10
    assert book.loan == 5

def test_concurrent_returns_only_decrement_book_loan_once(
    reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Ensure concurrent requests cannot return the same loan twice."""

    book_id = seeded_books["9788491058366"]

    create_response = reader_client.post(
        "/api/v1/loan",
        json={"book_id": book_id},
    )

    assert create_response.status_code == 201

    loan_id = create_response.json()["id"]

    barrier = Barrier(2)

    def return_loan() -> int:
        barrier.wait()

        response = reader_client.patch(
            f"/api/v1/loan/{loan_id}/return"
        )
        return response.status_code

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(return_loan)
        second = executor.submit(return_loan)

        status_codes = [first.result(), second.result()]

    assert sorted(status_codes) == [200, 409]

    with clean_database.connect() as connection:
        loan = connection.execute(
            select(BookLoan.returned_at).where(
                BookLoan.id == loan_id
            )
        ).scalar_one()

        book_loan_count = connection.execute(
            select(Book.loan).where(Book.id == book_id)
        ).scalar_one()

    assert loan is not None
    assert book_loan_count == 0

def test_create_loan_rolls_back_inventory_when_loan_creation_fails(
    reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Ensure inventory changes are rolled back when loan creation fails."""

    book_id = seeded_books["9788491058366"]

    with patch(
        "app.loan.repository.LoanRepository.create",
        side_effect=RuntimeError("Simulated database failure."),
    ):
        with pytest.raises(
            RuntimeError,
            match="Simulated database failure.",
        ):
            reader_client.post(
                "/api/v1/loan",
                json={"book_id": book_id},
            )

    with clean_database.connect() as connection:
        book = connection.execute(
            select(Book.stock, Book.loan).where(Book.id == book_id)
        ).one()

        loans = connection.execute(
            select(BookLoan.id).where(BookLoan.book_id == book_id)
        ).all()

    assert book.stock == 2
    assert book.loan == 0
    assert loans == []

def test_create_loan_rolls_back_loan_and_inventory_when_final_flush_fails(
    reader_client: TestClient,
    clean_database: Engine,
    seeded_books: dict[str, int],
) -> None:
    """Verify that a failed final flush rolls back the loan and inventory."""

    book_id = seeded_books["9788491058366"]

    original_flush = AsyncSession.flush
    flush_calls: dict[int, int] = {}

    async def flush_then_fail_on_second_call(
        session: AsyncSession,
        objects: Sequence[object] | None = None,
    ) -> None:
        await original_flush(session, objects)

        session_id = id(session)
        flush_calls[session_id] = flush_calls.get(session_id, 0) + 1

        if flush_calls[session_id] == 2:
            raise RuntimeError("Simulated database failure.")

    with patch(
        "sqlalchemy.ext.asyncio.AsyncSession.flush",
        new=flush_then_fail_on_second_call,
    ):
        with pytest.raises(RuntimeError, match="Simulated database failure."):
            reader_client.post(
                "/api/v1/loan",
                json={"book_id": book_id},
            )

    with clean_database.connect() as connection:
        book = connection.execute(
            text(
                """
                SELECT stock, loan
                FROM book
                WHERE id = :book_id
                """
            ),
            {"book_id": book_id},
        ).one()

        loan_count = connection.scalar(
            text(
                """
                SELECT COUNT(*)
                FROM book_loan
                WHERE book_id = :book_id
                """
            ),
            {"book_id": book_id},
        )

    assert book.stock == 2
    assert book.loan == 0
    assert loan_count == 0

@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"book_id": 0},
        {"book_id": -1},
        {"book_id": "invalid"},
        {"book_id": None},
        {"book_id": 1, "user_id": "00000000-0000-0000-0000-000000000001"},
    ],
)
def test_create_loan_rejects_invalid_payload(
    reader_client: TestClient,
    payload: dict[str, object],
) -> None:
    """Verify that invalid loan creation payloads return HTTP 422."""

    response = reader_client.post("/api/v1/loan", json=payload)

    assert response.status_code == 422

def test_customer_cannot_return_another_customers_loan(
    reader_client: TestClient,
    another_reader_client: TestClient,
    seeded_books: dict[str, int],
    clean_database: Engine,
) -> None:
    """Verify that a customer cannot return another customer's loan."""

    book_id = seeded_books["9788491058366"]

    create_response = another_reader_client.post(
        "/api/v1/loan",
        json={"book_id": book_id},
    )

    assert create_response.status_code == 201

    loan_id = create_response.json()["id"]

    response = reader_client.patch(
        f"/api/v1/loan/{loan_id}/return"
    )

    assert response.status_code == 404

    with clean_database.connect() as connection:
        loan = connection.execute(
            text(
                """
                SELECT returned_at
                FROM book_loan
                WHERE id = :loan_id
                """
            ),
            {"loan_id": loan_id},
        ).one()

        book = connection.execute(
            text(
                """
                SELECT loan
                FROM book
                WHERE id = :book_id
                """
            ),
            {"book_id": book_id},
        ).one()

    assert loan.returned_at is None
    assert book.loan == 1
