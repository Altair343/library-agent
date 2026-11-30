from sqlalchemy import (
    CheckConstraint,
    Column,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Genre(Base):
    __tablename__ = "genre"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)

    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) > 0",
            name="genre_name_not_blank",
        ),
        Index(
            "uq_genre_name_normalized",
            func.lower(func.trim(name)),
            unique=True,
        ),
    )


book_genre = Table(
    "book_genre",
    Base.metadata,
    Column(
        "book_id",
        ForeignKey("book.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "genre_id",
        ForeignKey("genre.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
)
