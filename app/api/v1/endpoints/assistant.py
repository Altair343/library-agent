import logging
from typing import Annotated

from agents.exceptions import MaxTurnsExceeded, ModelBehaviorError
from fastapi import APIRouter, Depends, HTTPException, Request
from openai import APIError, APITimeoutError, RateLimitError

from app.assistant.schemas import (
    AssistantMessageRequest,
    AssistantMessageResponse,
)
from app.assistant.service import (
    AssistantService,
)
from app.auth.security import CurrentUserDep, get_current_user
from app.conversations.chat_service import (
    ConversationChatService,
)
from app.core.exceptions import (
    CatalogInputError,
    CatalogToolError,
    ConversationConflictError,
    ConversationNotFoundError,
    IdempotencyConflictError,
    InvalidAssistantOutputError,
)
from app.db.session import get_database

logger = logging.getLogger(__name__)

router = APIRouter(
    dependencies=[Depends(get_current_user)],
)


def get_assistant_service(request: Request) -> AssistantService:
    """Retrieves the assistant service registered in the application.

    Args:
        request: FastAPI request that provides access to `app.state`.

    Returns:
        AssistantService: Instance stored in
            `request.app.state.assistant_service`.

    Raises:
        HTTPException: HTTP 503 with the detail `Assistant is disabled`
            if the `assistant_service` attribute is missing or its value
            is not an instance of `AssistantService`.
    """
    service = getattr(
        request.app.state,
        "assistant_service",
        None,
    )

    if not isinstance(service, AssistantService):
        raise HTTPException(
            status_code=503,
            detail="Assistant is disabled",
        )

    return service


# Injects the assistant service registered in the application state.
AssistantServiceDep = Annotated[
    AssistantService,
    Depends(get_assistant_service),
]


@router.post(
    "/messages",
    response_model=AssistantMessageResponse,
)
async def send_message(
    payload: AssistantMessageRequest,
    request: Request,
    user: CurrentUserDep,
    service: AssistantServiceDep,
) -> AssistantMessageResponse:
    try:
        if payload.conversation_id is None:
            answer = await service.reply(payload.message)
        else:
            if payload.request_id is None:
                raise HTTPException(
                    status_code=422,
                    detail="request_id is required for conversations",
                )

            chat_service = ConversationChatService(
                database=get_database(request),
                assistant=service,
            )

            answer = await chat_service.reply(
                conversation_id=payload.conversation_id,
                owner_id=user.id,
                request_id=payload.request_id,
                message=payload.message,
            )
    except IdempotencyConflictError:
        raise HTTPException(
            status_code=409,
            detail="request_id was already used with a different message",
        ) from None

    except ConversationNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Conversation not found",
        ) from None

    except ConversationConflictError:
        raise HTTPException(
            status_code=409,
            detail="Conversation changed; submit the message again",
        ) from None
    except (TimeoutError, APITimeoutError):
        logger.warning("Assistant request timed out")

        raise HTTPException(
            status_code=504,
            detail="Assistant response timed out",
        ) from None

    except RateLimitError:
        logger.warning("Assistant provider quota or rate limit reached")

        raise HTTPException(
            status_code=503,
            detail="Assistant temporarily unavailable",
        ) from None

    except APIError as exc:
        logger.exception(
            "Assistant provider failure: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=502,
            detail="Assistant provider request failed",
        ) from None
    except CatalogToolError:
        logger.warning("Catalog tool execution failed")

        raise HTTPException(
            status_code=503,
            detail="Catalog lookup temporarily unavailable",
        ) from None
    except CatalogInputError:
        raise HTTPException(
            status_code=502,
            detail="Assistant generated invalid catalog arguments",
        ) from None
    except (
        MaxTurnsExceeded,
        ModelBehaviorError,
        InvalidAssistantOutputError,
    ) as exc:
        logger.exception(
            "Assistant execution failure: %s",
            type(exc).__name__,
        )

        raise HTTPException(
            status_code=502,
            detail="Assistant could not produce a valid response",
        ) from None

    return answer
