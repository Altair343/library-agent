from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy import update as sql_update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import ScalarResult
from sqlalchemy.ext.asyncio import AsyncSession

from app.genre.models import Genre
from app.genre.schemas import GenreCreate, GenreUpdate


class GenreRepository:
    """Query and modify genres using an asynchronous SQLAlchemy session.

    Write methods use the provided session's transaction. The caller is
    responsible for committing or rolling back the changes.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_all(
        self,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[Genre], bool]:
        """Retrieve a page of genres ordered by ID in ascending order.

        The query includes all genres and fetches one extra row to determine
        whether another page exists.

        Args:
            limit: Maximum number of genres to return in the page.
            offset: Number of genres to skip at the start of the result set.

        Returns:
            tuple[list[Genre], bool]: The genres on the page and a flag that is
                `True` if more rows remain.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: If the query fails.
        """

        statement = (
            select(Genre).where().order_by(Genre.id).offset(offset).limit(limit + 1)
        )

        result = await self.session.scalars(statement)
        products = list(result.all())
        has_more = len(products) > limit

        return products[:limit], has_more

    async def get_by_id(self, id_genre: int) -> Genre | None:
        """Retrieve a genre by its primary key.

        Args:
            id_genre: ID of the genre to retrieve.

        Returns:
            Genre | None: The genre with the given ID, or `None` if it does not exist.

        Raises:
            sqlalchemy.exc.SQLAlchemyError: If the query fails.
        """
        return await self.session.get(Genre, id_genre)

    async def create(self, payload: GenreCreate) -> Genre | None:
        """Insert a genre and retrieve the entity using `RETURNING`.

        Args:
            payload: Data for the new genre.

        Returns:
            Genre | None: The inserted genre, or `None` if `RETURNING` yields no rows.

        Raises:
            sqlalchemy.exc.IntegrityError: If the insert violates a constraint,
                such as the unique constraint on the genre name.
            sqlalchemy.exc.SQLAlchemyError: If the insert fails due to another
                database error.
        """
        statement = insert(Genre).values(**payload.model_dump()).returning(Genre)

        result: ScalarResult[Genre] = await self.session.scalars(statement)
        return result.one_or_none()

    async def update(self, id_genre: int, payload: GenreUpdate) -> Genre | None:
        """Update only the genre fields explicitly provided in the payload.

        If the payload is empty, retrieve the genre by ID without issuing an
        `UPDATE`. Include any field explicitly set to `None` in the update.

        Args:
            id_genre: ID of the genre to update.
            payload: Genre fields to modify.

        Returns:
            Genre | None: The updated genre, or the current genre if no fields
                were provided. Return `None` if no genre exists with the given ID.

        Raises:
            sqlalchemy.exc.IntegrityError: If a change violates a database constraint.
            sqlalchemy.exc.SQLAlchemyError: If the lookup or update fails due to
                another database error.
        """
        changes = payload.model_dump(exclude_unset=True)

        if not changes:
            return await self.get_by_id(id_genre)

        statement = (
            sql_update(Genre)
            .where(Genre.id == id_genre)
            .values(changes)
            .returning(Genre)
        )

        result: ScalarResult[Genre] = await self.session.scalars(statement)
        return result.one_or_none()

    async def delete(self, id_genre: int) -> bool:
        """Delete a genre record by ID.

        Args:
            id_genre: ID of the genre to delete.

        Returns:
            bool: `True` if the statement deleted the record in the current
                transaction, or `False` if no genre exists with the given ID.

        Raises:
            sqlalchemy.exc.IntegrityError: If an integrity constraint prevents
                deletion of the genre.
            sqlalchemy.exc.SQLAlchemyError: If the deletion fails due to another
                database error.
        """
        statement = sql_delete(Genre).where(Genre.id == id_genre).returning(Genre.id)

        result: ScalarResult[int] = await self.session.scalars(statement)
        return result.one_or_none() is not None
