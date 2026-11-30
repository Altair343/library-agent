from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import GenreServiceDep, SessionDep
from app.auth.security import get_current_user, require_admin
from app.core.exceptions import BookError
from app.genre.repository import GenreRepository
from app.genre.schemas import GenreCreate, GenrePage, GenreRead, GenreUpdate

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get(
    "",
    response_model=GenrePage,
    dependencies=[Depends(require_admin)],
    status_code=status.HTTP_200_OK,
)
async def list_genre(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
) -> GenrePage:
    repository = GenreRepository(session)

    genres, has_more = await repository.get_all(
        limit=limit,
        offset=offset,
    )

    return GenrePage(
        items=[GenreRead.model_validate(genere) for genere in genres],
        limit=limit,
        offset=offset,
        has_more=has_more,
    )


@router.post(
    "",
    response_model=GenreRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_genre(
    payload: GenreCreate,
    service: GenreServiceDep,
) -> GenreRead | JSONResponse:
    try:
        return await service.create_genre(payload)
    except BookError as exc:
        return JSONResponse(
            status_code=exc.status_code, content={"detail": str(exc.detail)}
        )
    except IntegrityError as exc:
        original = exc.orig
        if (
            isinstance(original, UniqueViolation)
            and original.diag.constraint_name == "uq_genre_name_normalized"
        ):
            return JSONResponse(
                status_code=status.HTTP_409_CONFLICT,
                content={"detail": "The genre already exists"},
            )
        else:
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={"detail": "The genre could not be created B"},
            )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "The genre could not be created A"},
        )


@router.patch(
    "/{id}",
    response_model=GenreRead,
    dependencies=[Depends(require_admin)],
)
async def update_genre(
    id_genre: int,
    payload: GenreUpdate,
    service: GenreServiceDep,
) -> JSONResponse:
    try:
        await service.update_genre(id_genre, payload)
        return JSONResponse(
            status_code=status.HTTP_200_OK, content={"detail": "Updated genre"}
        )
    except BookError as exc:
        return JSONResponse(
            status_code=exc.status_code, content={"detail": str(exc.detail)}
        )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An error occurred while updating genre"},
        )


@router.delete(
    "/{id}",
    dependencies=[Depends(require_admin)],
)
async def delete_genre(
    id_genre: int,
    service: GenreServiceDep,
) -> JSONResponse:
    try:
        await service.delete(id_genre)
        return JSONResponse(
            status_code=status.HTTP_200_OK, content={"detail": "Delete genre"}
        )
    except BookError as exc:
        return JSONResponse(
            status_code=exc.status_code, content={"detail": str(exc.detail)}
        )
    except Exception:
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An error occurred while deleting the genre A"},
        )
