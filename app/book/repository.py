from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import ScalarResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.book.models import Book
from app.book.schemas import BookCreate, BookUpdate
from app.genre.tools import get_genres_by_ids


class BookRepository:
    """Read and write books and manage their genre associations.

    ISBN lookups and list queries return active books with their genres loaded.
    Deletion uses the ISBN and can also delete an inactive book.

    Write operations use the provided session's transaction. The caller is
    responsible for committing or rolling back that transaction.
    """

    def __init__(
        self,
        session: AsyncSession,
    ) -> None:
        self.session = session

    async def list_active(
        self,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[Book], bool]:
        """Retrieve a page of active books with their genres loaded.

        Order the books by ID in ascending order and fetch one extra row to
        determine whether more results follow the page.

        Args:
            limit: Maximum number of books to return on the page.
            offset: Number of active books to skip from the start of the result set.

        Returns:
            tuple[list[Book], bool]: The books on the page and a flag that is
                `True` if at least one more active book follows the page.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: If the book query fails or the
                books' genres cannot be loaded.
        """
        statement = (
            select(Book)
            .options(selectinload(Book.genres))
            .where(Book.is_active.is_(True))
            .order_by(Book.id)
            .offset(offset)
            .limit(limit + 1)
        )

        result = await self.session.scalars(statement)
        books = list(result.all())

        return books[:limit], len(books) > limit

    async def get_active_by_isbn(
        self,
        isbn: str,
    ) -> Book | None:
        """Look up an active book by ISBN and load its genres.

        Args:
            isbn: ISBN of the book to look up.

        Returns:
            Book | None: The active book with its genres loaded, or `None` if no
                book has the given ISBN or the book is inactive.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: If the book lookup fails or its genres
                cannot be loaded.
        """
        statement = (
            select(Book)
            .options(selectinload(Book.genres))
            .where(
                Book.isbn == isbn,
                Book.is_active.is_(True),
            )
        )

        result = await self.session.scalars(statement)
        return result.one_or_none()

    async def create(self, payload: BookCreate) -> Book | None:
        """Insert a book and assign the specified genres to it.

        Insert the book's fields and use `genre_ids` to populate the `genres`
        relationship. If the ISBN conflicts with an existing record, skip the
        insert and return `None` before looking up the genres.

        Args:
            payload: Data for the new book and IDs of the genres to assign to it.

        Returns:
            Book | None: The new book with its `genres` relationship loaded, or
                `None` if the insert was skipped due to an ISBN conflict.

        Raises:
            BookError: If any requested genre ID does not exist.
            sqlalchemy.exc.SQLAlchemyError: If the book insert, genre lookup, or
                write to the book-genre association table fails.
        """
        book_values = payload.model_dump(exclude={"genre_ids"})

        statement = (
            insert(Book)
            .values(**book_values)
            .on_conflict_do_nothing(index_elements=[Book.isbn])
            .returning(Book)
        )

        result: ScalarResult[Book] = await self.session.scalars(statement)
        book = result.one_or_none()

        if book is None:
            return None

        await self.session.refresh(book, attribute_names=["genres"])

        if payload.genre_ids:
            book.genres = await get_genres_by_ids(self.session, payload.genre_ids)
            await self.session.flush()

        return book

    async def update(self, isbn: str, payload: BookUpdate) -> Book | None:
        """Partially update an active book by its current ISBN.

        If the payload is empty, return the result of the ISBN lookup. If it
        contains changes, lock the book's row with `FOR UPDATE` before applying them.

        If `genre_ids` is omitted, preserve the book's current genres. If a list
        is provided, replace the existing associations with the genres in that
        list. An empty list removes all genre associations for the book.

        Args:
            isbn: Current ISBN of the book to update.
            payload: Fields explicitly provided for the update.

        Returns:
            Book | None: The book with its genres loaded and any changes applied
                in the current transaction, or `None` if no book has the given
                ISBN or the book is inactive.

        Raises:
            BookError: If any requested genre ID does not exist.
            sqlalchemy.exc.SQLAlchemyError: If querying or updating the book or
                its genre associations fails.
        """
        if not payload.model_fields_set:
            return await self.get_active_by_isbn(isbn)

        statement = (
            select(Book)
            .options(selectinload(Book.genres))
            .where(
                Book.isbn == isbn,
                Book.is_active.is_(True),
            )
            .with_for_update()
        )

        result = await self.session.scalars(statement)
        book = result.one_or_none()

        if book is None:
            return None

        if "genre_ids" in payload.model_fields_set:
            book.genres = await get_genres_by_ids(self.session, payload.genre_ids)

        changes = payload.model_dump(
            exclude_unset=True,
            exclude={"genre_ids"},
        )

        for field_name, value in changes.items():
            setattr(book, field_name, value)

        await self.session.flush()
        return book

    async def delete(self, isbn: str) -> bool:
        """Permanently delete a book by ISBN.

        Args:
            isbn: ISBN of the book to delete.

        Returns:
            bool: True if a book was deleted, False otherwise.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: If the delete operation fails.
        """
        statement = sql_delete(Book).where(Book.isbn == isbn).returning(Book.id)

        result: ScalarResult[int] = await self.session.scalars(statement)
        return result.one_or_none() is not None
