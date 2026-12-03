from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.schemas import AssistantMessageResponse
from app.assistant.service import (
    AssistantService,
)
from app.conversations.models import Conversation, ConversationTurn
from app.core.exceptions import (
    ConversationConflictError,
    ConversationNotFoundError,
    IdempotencyConflictError,
    InvalidAssistantOutputError,
)
from app.db.session import Database

MAX_HISTORY_TURNS = 10
MAX_HISTORY_CHARACTERS = 20_000


def replay_answer(
    turn: ConversationTurn,
    message: str,
) -> AssistantMessageResponse:
    """Reconstructs a previously generated assistant response.

    Validates that the incoming message matches the original user message
    associated with the stored turn. If a structured assistant payload is
    available, it is validated and reconstructed as an
    `AssistantMessageResponse`.

    This function supports idempotent request handling by returning the
    previously stored response instead of generating a new one.

    Args:
        turn: Previously persisted conversation turn associated with the
            request identifier.
        message: Current user message, which must match the original
            message stored in the turn.

    Returns:
        The previously stored assistant response.

    Raises:
        IdempotencyConflictError: If the incoming message differs from the
            original user message.
        InvalidAssistantOutputError: If the stored assistant payload is
            invalid, contains an empty answer, or is inconsistent with
            the stored assistant message.
    """
    if turn.user_message != message:
        raise IdempotencyConflictError

    if turn.assistant_payload is None:
        return AssistantMessageResponse(
            answer=turn.assistant_message,
            kind=None,
        )

    try:
        response = AssistantMessageResponse.model_validate(
            turn.assistant_payload,
        )
    except ValidationError as exc:
        raise InvalidAssistantOutputError(
            "Stored assistant response is invalid"
        ) from exc

    if not response.answer.strip() or response.answer != turn.assistant_message:
        raise InvalidAssistantOutputError("Stored assistant response is inconsistent")

    return response


class ConversationChatService:
    """Coordinates conversation requests and assistant response persistence.

    Manages conversation history retrieval, idempotent request processing,
    assistant execution, and transactional persistence of generated responses.

    Uses optimistic concurrency control through the conversation version
    to detect concurrent modifications. Database transactions are kept
    separate from assistant execution to avoid holding database connections
    and transactions while waiting for the external model response.
    """

    def __init__(
        self,
        database: Database,
        assistant: AssistantService,
    ) -> None:
        """Initializes the conversation chat service.

        Args:
            database: Database manager providing the asynchronous session
                factory used for conversation queries and persistence.
            assistant: Assistant service responsible for generating
                responses using the conversation history.
        """
        self.database = database
        self.assistant = assistant

    async def _get_existing_turn(
        self,
        session: AsyncSession,
        *,
        conversation_id: UUID,
        request_id: UUID,
    ) -> ConversationTurn | Any | None:
        """Retrieves a previously processed request within a conversation.

        Searches for a conversation turn matching both the conversation
        identifier and the request identifier. This lookup is used to
        determine whether a request has already been processed and can be
        replayed.

        Args:
            session: Active asynchronous database session.
            conversation_id: Identifier of the conversation containing
                the requested turn.
            request_id: Unique identifier used to identify the request
                across repeated submissions.

        Returns:
            The matching conversation turn if one exists; otherwise,
            `None`.

        Raises:
            SQLAlchemyError: If the database query fails.
        """
        return await session.scalar(
            select(ConversationTurn).where(
                ConversationTurn.conversation_id == conversation_id,
                ConversationTurn.request_id == request_id,
            )
        )

    async def reply(
        self,
        *,
        conversation_id: UUID,
        owner_id: UUID,
        request_id: UUID,
        message: str,
    ) -> AssistantMessageResponse:
        """Generates and persists an assistant response for a conversation.

        Retrieves the conversation history within a read transaction,
        ensuring that only turns up to the current conversation version
        are included. The history is limited by both the maximum number
        of turns and the maximum number of characters.

        Before generating a response, checks whether the request has
        already been processed. If so, the previously stored response is
        returned.

        The assistant is executed outside database transactions to avoid
        holding database connections or locks during model execution.

        After generating the response, the conversation is locked and
        checked again for an existing request. Its version is compared
        against the version read initially to detect concurrent
        modifications. If the version has changed, the operation is
        rejected instead of persisting a response based on stale history.

        Args:
            conversation_id: Unique identifier of the conversation to
                which the message belongs.
            owner_id: Unique identifier of the user who owns the
                conversation.
            request_id: Unique identifier used to guarantee idempotent
                processing of the request.
            message: Current user message to be processed by the assistant.

        Returns:
            The generated or previously persisted assistant response.

        Raises:
            ConversationNotFoundError: If the conversation does not exist
                or does not belong to the specified owner.
            IdempotencyConflictError: If the request identifier has
                already been used with a different user message.
            ConversationConflictError: If the conversation was modified
                while the assistant was generating its response.
            InvalidAssistantOutputError: If a previously stored assistant
                response cannot be reconstructed or validated.
            TimeoutError: If the assistant execution exceeds its
                configured timeout.
            SQLAlchemyError: If a database operation fails.
        """
        async with self.database.session_factory() as session:
            async with session.begin():
                version = await session.scalar(
                    select(Conversation.version).where(
                        Conversation.id == conversation_id,
                        Conversation.owner_id == owner_id,
                    )
                )

                if version is None:
                    raise ConversationNotFoundError

                existing = await self._get_existing_turn(
                    session,
                    conversation_id=conversation_id,
                    request_id=request_id,
                )

                if existing is not None:
                    return replay_answer(existing, message)

                result = await session.scalars(
                    select(ConversationTurn)
                    .where(
                        ConversationTurn.conversation_id == conversation_id,
                        ConversationTurn.sequence <= version,
                    )
                    .order_by(ConversationTurn.sequence.desc())
                    .limit(MAX_HISTORY_TURNS)
                )

                history: list[tuple[str, str]] = []
                characters = 0

                for turn in result:
                    turn_size = len(turn.user_message) + len(turn.assistant_message)

                    if characters + turn_size > MAX_HISTORY_CHARACTERS:
                        break

                    history.append(
                        (
                            turn.user_message,
                            turn.assistant_message,
                        )
                    )
                    characters += turn_size

                history.reverse()

        # No database connection or read transaction is held here.
        answer = await self.assistant.reply(
            message,
            history=history,
        )

        async with self.database.session_factory() as session:
            async with session.begin():
                conversation = await session.scalar(
                    select(Conversation)
                    .where(
                        Conversation.id == conversation_id,
                        Conversation.owner_id == owner_id,
                    )
                    .with_for_update()
                )

                if conversation is None:
                    raise ConversationNotFoundError

                existing = await self._get_existing_turn(
                    session,
                    conversation_id=conversation_id,
                    request_id=request_id,
                )

                if existing is not None:
                    return replay_answer(existing, message)

                if conversation.version != version:
                    raise ConversationConflictError

                conversation.version += 1

                session.add(
                    ConversationTurn(
                        conversation_id=conversation_id,
                        request_id=request_id,
                        sequence=conversation.version,
                        user_message=message,
                        assistant_message=answer.answer,
                        assistant_payload=answer.model_dump(mode="json"),
                    )
                )

        return answer
