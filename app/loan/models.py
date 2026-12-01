from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.book.models import Book
from app.db.base import Base
from app.users.models import User


class BookLoan(Base):
    __tablename__ = "book_loan"

    __table_args__ = (
        CheckConstraint(
            "due_at > borrowed_at",
            name="ck_book_loan_due_after_borrowed",
        ),
        CheckConstraint(
            "returned_at IS NULL OR returned_at >= borrowed_at",
            name="ck_book_loan_return_after_borrowed",
        ),
        Index(
            "ix_book_loan_book_id",
            "book_id",
        ),
        Index(
            "ix_book_loan_user_id",
            "user_id",
        ),
        Index(
            "ix_book_loan_user_active",
            "user_id",
            postgresql_where=text("returned_at IS NULL"),
        ),
        Index(
            "ix_book_loan_overdue",
            "due_at",
            postgresql_where=text("returned_at IS NULL"),
        ),
        Index(
            "ix_book_loan_user_history",
            "user_id",
            "borrowed_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )

    book_id: Mapped[int] = mapped_column(
        ForeignKey("book.id", ondelete="RESTRICT"),
        nullable=False,
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    borrowed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    due_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    returned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    book: Mapped[Book] = relationship()

    user: Mapped[User] = relationship()
