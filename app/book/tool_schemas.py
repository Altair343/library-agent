from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.genre.schemas import GenreRead


class CatalogProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    isbn: str | None
    author: str | None
    stock: int
    loan: int
    date_publication: str | None
    created_at: datetime
    genres: list[GenreRead]


class CatalogSearchResult(BaseModel):
    operation: Literal["search", "lookup"] = "search"
    query: str | None = None
    product_id: int | None = None

    checked_at: datetime
    currency: Literal["MXN"] = "MXN"
    products: list[CatalogProduct]
    has_more: bool
