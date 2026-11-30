from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BookError
from app.genre.repository import GenreRepository
from app.genre.schemas import GenreCreate, GenreRead, GenreUpdate

GENRE_NOT_FOUND = "Genre not found"


class GenreService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = GenreRepository(session)

    async def create_genre(self, payload: GenreCreate) -> GenreRead:
        async with self.session.begin():
            genre = await self.repository.create(payload)

            if genre is None:
                raise BookError(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="The genre already exists.",
                )

            response = GenreRead.model_validate(genre)

        return response

    async def update_genre(self, id_genre: int, payload: GenreUpdate) -> GenreRead:
        async with self.session.begin():
            book = await self.repository.update(id_genre, payload)

            if book is None:
                raise BookError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=GENRE_NOT_FOUND,
                )

            response = GenreRead.model_validate(book)
        return response

    async def delete(self, id_genre: int) -> None:
        async with self.session.begin():
            deleted = await self.repository.delete(id_genre)

            if not deleted:
                raise BookError(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=GENRE_NOT_FOUND,
                )
