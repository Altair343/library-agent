from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.book.models import Book
from app.loan.models import BookLoan
from app.users.models import User


class LoanRepository:
    """Repository for book loan persistence operations.

    Encapsulates database access for loans (`BookLoan`), as well as the
    row-locking queries on books and users required to carry out loans
    and returns safely under concurrent access.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initializes the repository with a database session.

        Args:
            session: SQLAlchemy async session used to execute all of the
                repository's queries and operations.

        Returns:
            None
        """
        self.session = session

    async def get_book_for_update(self, book_id: int) -> Book | None:
        """Retrieves a book and locks its row for the duration of the current
        transaction.

        Used to prevent other transactions from modifying the book (for
        example, its available stock) while a loan is being processed.
        Uses `SELECT ... FOR UPDATE`.

        Args:
            book_id: Identifier of the book to look up.

        Returns:
            The book found, or `None` if no book exists with that
            identifier.

        Raises:
            MultipleResultsFound: If the query returns more than one row.
            SQLAlchemyError: If an error occurs while executing the query.
        """
        statement = select(Book).where(Book.id == book_id).with_for_update()

        result = await self.session.scalars(statement)
        return result.one_or_none()

    async def get_user_for_update(self, user_id: UUID) -> User | None:
        """Retrieves a user and locks their row for the duration of the
        current transaction.

        Used to serialize concurrent operations for the same user, for
        example when validating the limit of active loans. Uses
        `SELECT ... FOR UPDATE`.

        Args:
            user_id: Unique identifier (UUID) of the user to look up.

        Returns:
            The user found, or `None` if no user exists with that
            identifier.

        Raises:
            MultipleResultsFound: If the query returns more than one row.
            SQLAlchemyError: If an error occurs while executing the query.
        """
        statement = select(User).where(User.id == user_id).with_for_update()

        result = await self.session.scalars(statement)
        return result.one_or_none()

    async def count_active_by_user(self, user_id: UUID) -> int:
        """Counts the active loans of a user.

        A loan is considered active when it has not yet been returned, that
        is, when its `returned_at` field is `NULL`.

        Args:
            user_id: Unique identifier (UUID) of the user whose active loans
                are to be counted.

        Returns:
            Number of active loans for the user. Returns `0` if the user has
            none.

        Raises:
            SQLAlchemyError: If an error occurs while executing the query.
        """
        statement = (
            select(func.count())
            .select_from(BookLoan)
            .where(
                BookLoan.user_id == user_id,
                BookLoan.returned_at.is_(None),
            )
        )

        result = await self.session.scalar(statement)
        return result or 0

    async def create(
        self,
        *,
        book_id: int,
        user_id: UUID,
        borrowed_at: datetime,
        due_at: datetime,
    ) -> BookLoan:
        """Creates a book loan and sends it to the database.

        Adds the loan to the session and runs `flush` so that generated values
        (such as the `id`) are assigned, without committing the transaction.
        The `commit` is left to whoever manages the transaction.

        Args:
            book_id: Identifier of the book being loaned.
            user_id: Unique identifier (UUID) of the user receiving the
                loan.
            borrowed_at: Date and time when the loan is made.
            due_at: Deadline date and time for returning the book.

        Returns:
            The created loan, with the database-generated values already
            available.

        Raises:
            IntegrityError: If a database constraint is violated (for
                example, a nonexistent foreign key).
            SQLAlchemyError: If an error occurs while executing the `flush`.
        """
        loan = BookLoan(
            book_id=book_id,
            user_id=user_id,
            borrowed_at=borrowed_at,
            due_at=due_at,
        )

        self.session.add(loan)
        await self.session.flush()

        return loan

    async def get_by_id_for_user(
        self,
        loan_id: int,
        user_id: UUID,
    ) -> BookLoan | None:
        """Retrieves a loan that belongs to a specific user.

        By also filtering by user, it ensures that a user can only access
        their own loans.

        Args:
            loan_id: Identifier of the loan to look up.
            user_id: Unique identifier (UUID) of the user who owns the
                loan.

        Returns:
            The loan found, or `None` if it does not exist or does not belong
            to the specified user.

        Raises:
            MultipleResultsFound: If the query returns more than one row.
            SQLAlchemyError: If an error occurs while executing the query.
        """
        statement = select(BookLoan).where(
            BookLoan.id == loan_id,
            BookLoan.user_id == user_id,
        )

        result = await self.session.scalars(statement)
        return result.one_or_none()

    async def get_by_id_for_user_for_update(
        self,
        loan_id: int,
        user_id: UUID,
    ) -> BookLoan | None:
        """Retrieves and locks a user's loan in order to record its return.

        Uses `SELECT ... FOR UPDATE` to prevent two concurrent returns of the
        same loan from being processed at the same time during the current
        transaction.

        Args:
            loan_id: Identifier of the loan to look up.
            user_id: Unique identifier (UUID) of the user who owns the
                loan.

        Returns:
            The loan found and locked, or `None` if it does not exist or does
            not belong to the specified user.

        Raises:
            MultipleResultsFound: If the query returns more than one row.
            SQLAlchemyError: If an error occurs while executing the query.
        """
        statement = (
            select(BookLoan)
            .where(
                BookLoan.id == loan_id,
                BookLoan.user_id == user_id,
            )
            .with_for_update()
        )

        result = await self.session.scalars(statement)
        return result.one_or_none()

    async def list_by_user(
        self,
        user_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[BookLoan], bool]:
        """Retrieves a paginated list of a user's loans.

        Results are ordered from most recent to oldest by loan date (and by
        descending `id` as a tiebreaker). To determine whether more pages
        exist without running an additional query, one extra record
        (`limit + 1`) is requested and then discarded.

        Args:
            user_id: Unique identifier (UUID) of the user whose loans are to
                be listed.
            limit: Maximum number of loans to return in the page.
            offset: Number of loans to skip before starting to return
                results.

        Returns:
            A tuple with:
                - The list of loans for the page (at most `limit`
                elements).
                - A boolean indicating whether there are more loans after
                this page.

        Raises:
            SQLAlchemyError: If an error occurs while executing the query.
        """
        statement = (
            select(BookLoan)
            .where(BookLoan.user_id == user_id)
            .order_by(
                BookLoan.borrowed_at.desc(),
                BookLoan.id.desc(),
            )
            .limit(limit + 1)
            .offset(offset)
        )

        result = await self.session.scalars(statement)
        loans = list(result.all())

        has_more = len(loans) > limit

        return loans[:limit], has_more
