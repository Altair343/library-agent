from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from fastapi.responses import JSONResponse

from app.api.dependencies import LoanServiceDep
from app.auth.security import CurrentUserDep, require_customer
from app.core.exceptions import LoanError
from app.loan.schemas import BookLoanCreate, BookLoanPage, BookLoanRead

router = APIRouter(dependencies=[Depends(require_customer)])


@router.post(
    "",
    response_model=BookLoanRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_loan(
    payload: BookLoanCreate,
    service: LoanServiceDep,
    current_user: CurrentUserDep,
) -> BookLoanRead | JSONResponse:
    """Create a loan for the authenticated customer."""
    try:
        return await service.create_loan(
            payload=payload,
            user_id=current_user.id,
        )
    except LoanError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )


@router.patch(
    "/{loan_id}/return",
    response_model=BookLoanRead,
    status_code=status.HTTP_200_OK,
)
async def return_loan(
    loan_id: Annotated[int, Path(gt=0)],
    service: LoanServiceDep,
    current_user: CurrentUserDep,
) -> BookLoanRead | JSONResponse:
    """Return a loan belonging to the authenticated customer."""
    try:
        return await service.return_loan(
            loan_id=loan_id,
            user_id=current_user.id,
        )
    except LoanError as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )


@router.get(
    "/me",
    response_model=BookLoanPage,
    status_code=status.HTTP_200_OK,
)
async def get_my_loans(
    service: LoanServiceDep,
    current_user: CurrentUserDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> BookLoanPage:
    """Retrieve the authenticated customer's loan history."""
    return await service.get_my_loans(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
