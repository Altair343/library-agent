from datetime import UTC, datetime

from sqlalchemy import Select, or_, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app.book.models import Book
from app.book.tool_schemas import CatalogProduct, CatalogSearchResult
from app.core.exceptions import CatalogInputError, CatalogToolError
from app.db.session import Database

MAX_CATALOG_RESULTS = 5


async def _read_products(
    database: Database,
    statement: Select[tuple[Book]],
) -> tuple[datetime, list[CatalogProduct], bool]:
    """Execute a catalog query and convert its results into catalog products.

    Executes the provided query within a database transaction, applies a
    statement timeout, and retrieves up to one additional record to determine
    whether more results are available.

    Args:
        database: Database instance providing the asynchronous session factory.
        statement: SQLAlchemy SELECT statement used to retrieve books.

    Returns:
        tuple[datetime, list[CatalogProduct], bool]: A tuple containing:
            - The UTC timestamp when the catalog query was checked.
            - The retrieved catalog products, limited to MAX_CATALOG_RESULTS.
            - Whether additional matching records exist beyond the result limit.

    Raises:
        CatalogToolError: If the database query fails due to a SQLAlchemy
            error.
    """
    try:
        async with database.session_factory() as session:
            async with session.begin():
                await session.execute(text("SET LOCAL statement_timeout = '3000ms'"))

                checked_at = datetime.now(UTC)

                result = await session.scalars(
                    statement.order_by(Book.id).limit(MAX_CATALOG_RESULTS + 1)
                )
                rows = list(result.all())

                products = [
                    CatalogProduct.model_validate(product)
                    for product in rows[:MAX_CATALOG_RESULTS]
                ]

                return (
                    checked_at,
                    products,
                    len(rows) > MAX_CATALOG_RESULTS,
                )

    except SQLAlchemyError as exc:
        raise CatalogToolError("Catalog query failed") from exc


async def search_catalog(
    database: Database,
    query: str,
) -> CatalogSearchResult:
    """Search the active book catalog by title or ISBN.

    Normalizes the search query by removing leading and trailing whitespace,
    validates its length, and retrieves active books whose titles or ISBNs
    contain the provided search term.

    The search is case-insensitive and escapes SQL LIKE wildcard characters
    automatically.

    Args:
        database: Database instance used to access the book catalog.
        query: Search term used to match book titles or ISBNs. Must contain
            between 1 and 80 characters after normalization.

    Returns:
        CatalogSearchResult: Search operation details, including the
            normalized query, timestamp, matching products, and an indicator
            of whether additional results are available.

    Raises:
        CatalogInputError: If the normalized query is empty or exceeds
            80 characters.
        CatalogToolError: If the database query fails.
    """
    normalized_query = query.strip()

    if not 1 <= len(normalized_query) <= 80:
        raise CatalogInputError(
            "Catalog query must contain between 1 and 80 characters"
        )

    statement = (
        select(Book)
        .options(selectinload(Book.genres))
        .where(
            Book.is_active.is_(True),
            or_(
                Book.title.icontains(
                    normalized_query,
                    autoescape=True,
                ),
                Book.isbn.icontains(
                    normalized_query,
                    autoescape=True,
                ),
            ),
        )
    )

    checked_at, products, has_more = await _read_products(
        database,
        statement,
    )

    return CatalogSearchResult(
        operation="search",
        query=normalized_query,
        checked_at=checked_at,
        products=products,
        has_more=has_more,
    )


async def lookup_catalog_product(
    database: Database,
    product_id: int,
) -> CatalogSearchResult:
    """Retrieve an active catalog product by its book ID.

    Validates that the provided identifier falls within the range of a
    positive PostgreSQL INTEGER, then retrieves the corresponding active
    book from the catalog.

    Args:
        database: Database instance used to access the book catalog.
        product_id: Unique identifier of the book to retrieve. Must be
            between 1 and 2,147,483,647.

    Returns:
        CatalogSearchResult: Lookup operation details, including the product
            ID, timestamp, matching product, and an indicator of whether
            additional results are available.

    Raises:
        CatalogInputError: If the product ID is outside the valid range.
        CatalogToolError: If the database query fails.
    """
    # A positive PostgreSQL INTEGER, such as our Book.id column.
    if not 1 <= product_id <= 2_147_483_647:
        raise CatalogInputError("Book ID is out of range")

    statement = (
        select(Book)
        .options(selectinload(Book.genres))
        .where(
            Book.id == product_id,
            Book.is_active.is_(True),
        )
    )

    checked_at, products, has_more = await _read_products(
        database,
        statement,
    )

    return CatalogSearchResult(
        operation="lookup",
        product_id=product_id,
        checked_at=checked_at,
        products=products,
        has_more=has_more,
    )
