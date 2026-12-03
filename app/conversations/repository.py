from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.conversations.models import Conversation


class ConversationRepository:
    """Repository for conversation persistence operations.

    Encapsulates database access for creating and retrieving conversations
    while ensuring that retrieval operations are restricted to their owners.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Initializes the repository with an asynchronous database session.

        Args:
            session: SQLAlchemy asynchronous session used to execute
                database queries and persistence operations.
        """
        self.session = session

    async def create(
        self,
        *,
        owner_id: UUID,
        title: str,
    ) -> Conversation:
        """Creates a new conversation and persists it within the current transaction.

        Adds the conversation to the session, flushes pending changes to
        the database, and refreshes the instance to retrieve database-generated
        values.

        This method does not commit the transaction. Transaction ownership
        remains with the service or caller managing the session.

        Args:
            owner_id: Unique identifier of the user who owns the conversation.
            title: Initial title assigned to the conversation.

        Returns:
            The newly created conversation with its database-generated
            values loaded.

        Raises:
            IntegrityError: If a database constraint is violated.
            SQLAlchemyError: If a database operation fails.
        """
        conversation = Conversation(
            owner_id=owner_id,
            title=title,
        )

        self.session.add(conversation)

        await self.session.flush()
        await self.session.refresh(conversation)

        return conversation

    async def get_owned(
        self,
        *,
        conversation_id: UUID,
        owner_id: UUID,
    ) -> Conversation | None:
        """Retrieves a conversation belonging to a specific owner.

        Filters the query by both the conversation identifier and the
        owner's identifier to prevent retrieving conversations belonging
        to other users.

        Args:
            conversation_id: Unique identifier of the conversation to
                retrieve.
            owner_id: Unique identifier of the user who owns the conversation.

        Returns:
            The matching conversation if it exists and belongs to the
            specified owner; otherwise, `None`.

        Raises:
            MultipleResultsFound: If the query unexpectedly returns more
                than one conversation.
            SQLAlchemyError: If the database query fails.
        """
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == owner_id,
        )

        result = await self.session.scalars(statement)

        return result.one_or_none()
