from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
)

from app.genre.tools import validate_unique_genre_ids

GenreId = Annotated[int, Field(gt=0, strict=True)]
GenreIds = Annotated[list[GenreId], AfterValidator(validate_unique_genre_ids)]


class GenreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class GenrePage(BaseModel):
    items: list[GenreRead]
    limit: int
    offset: int
    has_more: bool


class GenreCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]


class GenreUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    ]
