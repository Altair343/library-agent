from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import SessionDep
from app.auth.security import CurrentUserDep
from app.conversations.repository import ConversationRepository
from app.conversations.schemas import (
    ConversationCreate,
    ConversationRead,
)

router = APIRouter()


@router.post(
    "",
    response_model=ConversationRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    payload: ConversationCreate,
    user: CurrentUserDep,
    session: SessionDep,
) -> ConversationRead:
    repository = ConversationRepository(session)

    async with session.begin():
        conversation = await repository.create(
            owner_id=user.id,
            title=payload.title,
        )

        response = ConversationRead.model_validate(conversation)

    return response


@router.get(
    "/{conversation_id}",
    response_model=ConversationRead,
)
async def get_conversation(
    conversation_id: UUID,
    user: CurrentUserDep,
    session: SessionDep,
) -> ConversationRead:
    repository = ConversationRepository(session)

    conversation = await repository.get_owned(
        conversation_id=conversation_id,
        owner_id=user.id,
    )

    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )

    return ConversationRead.model_validate(conversation)
