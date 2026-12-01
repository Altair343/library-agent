import pytest
from fastapi.testclient import TestClient


def test_list_books_returns_empty_page(
    admin_client: TestClient,
) -> None:
    """Verify the response from `GET /api/v1/book` when the catalog is empty.

    Check that a request without query parameters returns HTTP 200 and that
    the response body contains exactly four fields: `items` (an empty list),
    `limit` (20), `offset` (0), and `has_more` (False).

    Args:
        admin_client: FastAPI test client configured to use an empty book table.
    """
    response = admin_client.get("/api/v1/book")

    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "limit": 20,
        "offset": 0,
        "has_more": False,
    }


def test_list_books_excludes_inactive(
    admin_client: TestClient,
    seeded_books: dict[str, int],
) -> None:
    """Verify that the listing returns only the two active books.

    Check that the response has HTTP status 200 and that the IDs in `items`
    match the two active books' IDs in the expected order. The listing excludes
    the inactive book, and `has_more` is `False` because both active books fit
    on the first page.

    Args:
        admin_client: FastAPI test admin_client.
        seeded_books: Fixture that inserts two active books and one inactive
            book and returns a dictionary mapping each ISBN to its database ID.
    """
    response = admin_client.get("/api/v1/book")

    assert response.status_code == 200

    body = response.json()

    assert [item["id"] for item in body["items"]] == [
        seeded_books["9788491058366"],
        seeded_books["9788446054733"],
    ]
    assert body["has_more"] is False


def test_pagination_returns_distinct_active_products(
    admin_client: TestClient,
    seeded_books: dict[str, int],
) -> None:
    """Verify pagination of active books with a limit of one book per page.

    Check that all three requests return HTTP 200. With `offset=0`, the first
    page contains the first active book and `has_more` is `True`. With
    `offset=1`, the second page contains the other active book and `has_more`
    is `False`. With `offset=2`, the page is empty and `has_more` remains `False`.

    Args:
        admin_client: FastAPI test admin_client.
        seeded_books: Fixture that maps each test ISBN to the database ID used
            to verify which book appears on each page.
    """
    first = admin_client.get(
        "/api/v1/book",
        params={"limit": 1, "offset": 0},
    )
    second = admin_client.get(
        "/api/v1/book",
        params={"limit": 1, "offset": 1},
    )
    third = admin_client.get(
        "/api/v1/book",
        params={"limit": 1, "offset": 2},
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert third.status_code == 200

    first_page = first.json()
    second_page = second.json()
    third_page = third.json()

    assert [item["id"] for item in first_page["items"]] == [
        seeded_books["9788491058366"],
    ]
    assert first_page["has_more"] is True

    assert [item["id"] for item in second_page["items"]] == [
        seeded_books["9788446054733"],
    ]
    assert second_page["has_more"] is False

    assert third_page["items"] == []
    assert third_page["has_more"] is False


def test_get_inactive_product_returns_404(
    admin_client: TestClient,
    seeded_books: dict[str, int],
) -> None:
    """Verify that requesting an inactive book by ID returns HTTP 404.

    Look up the inactive book's ID by its ISBN and check that the response
    body is exactly `{"detail": "Book not found"}`.

    Args:
        admin_client: FastAPI test admin_client.
        seeded_books: Dictionary mapping each test book's ISBN to its database ID.
    """
    isbn = seeded_books["9788410109681"]

    response = admin_client.get(f"/api/v1/book/{isbn}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


def test_get_missing_product_returns_404(
    admin_client: TestClient,
) -> None:
    """Verify that looking up a nonexistent book by ID returns HTTP 404.

    Request the book with ID `9000000000000` and check that the response body
    is exactly `{"detail": "Book not found"}`, as it is for an inactive book.

    Args:
        admin_client: FastAPI test admin_client configured to use an empty book table.
    """
    response = admin_client.get("/api/v1/book/9000000000000")

    assert response.status_code == 404
    assert response.json() == {"detail": "Book not found"}


# TODO: Check it—it’s not going through.
@pytest.mark.parametrize(
    "url",
    [
        "/api/v1/book?limit=0",
        "/api/v1/book?limit=101",
        "/api/v1/book?offset=-1",
        "/api/v1/book?offset=10001",
        "/api/v1/book/0",
        "/api/v1/book/not-an-integer",
    ],
)
def test_invalid_parameters_return_422(
    admin_client: TestClient,
    url: str,
) -> None:
    """Verify that the API returns HTTP 422 for each invalid parameter.

    For the list endpoint, test `limit` values of 0 and 101 and `offset` values
    of -1 and 10001. For lookup by ID, test 0 and the string `not-an-integer`.
    Each URL is a separate test case.

    Args:
        admin_client: FastAPI test admin_client.
        url: URL containing the invalid query or path parameter for this test case.
    """
    response = admin_client.get(url)

    assert response.status_code == 422
