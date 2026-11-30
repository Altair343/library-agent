from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BookError
from app.genre.models import Genre


def validate_unique_genre_ids(ids: list[int]) -> list[int]:
    """Check that each genre ID appears only once.

    Args:
        ids: List of genre IDs. May be empty.

    Returns:
        list[int]: The same list in its original order.

    Raises:
        ValueError: If any ID appears more than once.
    """
    if len(ids) != len(set(ids)):
        raise ValueError("genre_ids must not contain duplicates")
    return ids


async def get_genres_by_ids(session: AsyncSession, genre_ids: list[int]) -> list[Genre]:
    """Retrieve the requested genres and verify that every ID exists.

    If the list is empty, return `[]` without querying the database.
    In PostgreSQL, the query uses `FOR KEY SHARE` to prevent other transactions
    from deleting the matching genres or changing their keys while the current
    transaction uses them.

    Args:
        session: Asynchronous SQLAlchemy session that executes the query.
        genre_ids: IDs of the genres to retrieve.

    Returns:
        list[Genre]: Genres sorted by ID in ascending order. Each genre appears
            only once, even if its ID appears multiple times in the input.

    Raises:
        BookError: If any requested ID does not exist. The error has status
            code 422 and lists the missing IDs in sorted order without duplicates.
        sqlalchemy.exc.SQLAlchemyError: If the database query fails.
    """
    if not genre_ids:
        return []

    statement = (
        select(Genre)
        .where(Genre.id.in_(genre_ids))
        .order_by(Genre.id)
        .with_for_update(read=True, key_share=True)
    )

    result = await session.scalars(statement)
    genres = list(result.all())

    found_ids = {genre.id for genre in genres}
    missing_ids = sorted(set(genre_ids) - found_ids)

    if missing_ids:
        raise BookError(
            status_code=422,
            detail=f"Unknown genre IDs: {missing_ids}",
        )

    return genres
