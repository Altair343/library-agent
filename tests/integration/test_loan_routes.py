from datetime import datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.engine import Engine

from app.book.models import Book
from app.loan.models import BookLoan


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
