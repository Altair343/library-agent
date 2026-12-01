from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import LoanError
from app.loan.repository import LoanRepository
from app.loan.schemas import BookLoanCreate, BookLoanPage, BookLoanRead


class LoanService:
    """Service responsible for book loan business operations.

    Orchestrates the business rules for loans (validations, limit control,
    due dates, and inventory adjustments), relying on `LoanRepository` for
    data access and managing transactions.

    Attributes:
        LOAN_DURATION_DAYS: Loan duration in days, used to calculate the
            return deadline.
        MAX_ACTIVE_LOANS: Maximum number of active loans allowed per
            user.
    """

    LOAN_DURATION_DAYS = 14
    MAX_ACTIVE_LOANS = 5

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repository = LoanRepository(session)

    async def create_loan(
        self,
        payload: BookLoanCreate,
        user_id: UUID,
    ) -> BookLoanRead:
        """Creates a book loan for an authenticated customer.

        Runs the entire process within a single transaction: locks the user
        and the book, validates that both are available, verifies that stock
        exists and that the user does not exceed the limit of active loans.
        It then records the loan with its due date and deducts one unit from
        the book's inventory.

        Args:
            payload: Loan input data, including the identifier of the book
                to be loaned.
            user_id: Unique identifier (UUID) of the authenticated user
                requesting the loan.

        Returns:
            The created loan, serialized as `BookLoanRead`.

        Raises:
            LoanError: With code 403 if the user does not exist or is inactive.
            LoanError: With code 404 if the book does not exist or is inactive.
            LoanError: With code 409 if the book has no units available
                for loan.
            LoanError: With code 409 if the user has reached the maximum
                number of active loans allowed.
            SQLAlchemyError: If a database error occurs during the
                transaction.
        """
        async with self.session.begin():
            user = await self.repository.get_user_for_update(user_id)

            if user is None or not user.is_active:
                raise LoanError(
                    detail="User is unavailable.",
                    status_code=status.HTTP_403_FORBIDDEN,
                )

            book = await self.repository.get_book_for_update(payload.book_id)

            if book is None or not book.is_active:
                raise LoanError(
                    detail="Book not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

            if book.loan >= book.stock:
                raise LoanError(
                    detail="Book is out of loan.",
                    status_code=status.HTTP_409_CONFLICT,
                )

            active_loans = await self.repository.count_active_by_user(user_id)

            if active_loans >= self.MAX_ACTIVE_LOANS:
                raise LoanError(
                    detail="Maximum number of active loans reached.",
                    status_code=status.HTTP_409_CONFLICT,
                )

            borrowed_at = datetime.now(UTC)
            due_at = borrowed_at + timedelta(days=self.LOAN_DURATION_DAYS)

            loan = await self.repository.create(
                book_id=book.id,
                user_id=user.id,
                borrowed_at=borrowed_at,
                due_at=due_at,
            )

            book.loan += 1

            await self.session.flush()

            response = BookLoanRead.model_validate(loan)

        return response

    async def return_loan(
        self,
        loan_id: int,
        user_id: UUID,
    ) -> BookLoanRead:
        """Records the return of an active loan for the authenticated user.

        Runs the process within a single transaction: locks the loan and the
        associated book, validates that the loan exists and has not already
        been returned, records the return date, and restocks one unit in the
        book's inventory.

        Args:
            loan_id: Identifier of the loan to be returned.
            user_id: Unique identifier (UUID) of the authenticated user who
                owns the loan.

        Returns:
            The updated loan with its return date, serialized as
            `BookLoanRead`.

        Raises:
            LoanError: With code 404 if the loan does not exist or does not
                belong to the user.
            LoanError: With code 409 if the loan has already been returned.
            LoanError: With code 404 if the book associated with the loan
                does not exist.
            SQLAlchemyError: If a database error occurs during the
                transaction.
        """
        async with self.session.begin():
            loan = await self.repository.get_by_id_for_user_for_update(
                loan_id,
                user_id,
            )

            if loan is None:
                raise LoanError(
                    detail="Loan not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

            if loan.returned_at is not None:
                raise LoanError(
                    detail="Loan has already been returned.",
                    status_code=status.HTTP_409_CONFLICT,
                )

            book = await self.repository.get_book_for_update(loan.book_id)

            if book is None:
                raise LoanError(
                    detail="The book associated with this loan was not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )

            loan.returned_at = datetime.now(UTC)
            book.loan -= 1

            await self.session.flush()

            response = BookLoanRead.model_validate(loan)

        return response

    async def get_my_loans(
        self,
        user_id: UUID,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> BookLoanPage:
        """Retrieves the paginated loan history of the authenticated user.

        Delegates the query to the repository and transforms the results into
        a page schema that includes the information needed to continue
        pagination.

        Args:
            user_id: Unique identifier (UUID) of the authenticated user whose
                loans are to be retrieved.
            limit: Maximum number of loans to return in the page. Defaults
                to 20.
            offset: Number of loans to skip before starting to return
                results. Defaults to 0.

        Returns:
            A page of loans (`BookLoanPage`) with the items, the applied
            `limit` and `offset`, and a `has_more` flag indicating whether
            more results exist.

        Raises:
            SQLAlchemyError: If an error occurs while querying the database.
        """
        loans, has_more = await self.repository.list_by_user(
            user_id,
            limit=limit,
            offset=offset,
        )

        return BookLoanPage(
            items=[BookLoanRead.model_validate(loan) for loan in loans],
            limit=limit,
            offset=offset,
            has_more=has_more,
        )
