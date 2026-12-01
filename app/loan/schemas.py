from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BookLoanCreate(BaseModel):
    """Schema for creating a book loan."""

    model_config = ConfigDict(extra="forbid")

    book_id: int = Field(
        gt=0,
        description="Identifier of the book to borrow.",
    )


class BookLoanRead(BaseModel):
    """Schema representing a book loan."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    book_id: int
    user_id: UUID
    borrowed_at: datetime
    due_at: datetime
    returned_at: datetime | None


class BookLoanPage(BaseModel):
    """Schema representing a paginated collection of book loans."""

    items: list[BookLoanRead]
    limit: int
    offset: int
    has_more: bool
