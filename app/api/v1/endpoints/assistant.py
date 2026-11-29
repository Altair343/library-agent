import logging

from agents.exceptions import MaxTurnsExceeded, ModelBehaviorError
from fastapi import APIRouter, HTTPException
from openai import APIError, APITimeoutError, RateLimitError

from app.api.dependencies import AssistantServiceDep
from app.assistant.schemas import (
    AssistantMessageRequest,
    AssistantMessageResponse,
)
from app.core.exceptions import InvalidAssistantOutputError

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post(
    "/messages",
    response_model=AssistantMessageResponse,
)
async def send_message(
    payload: AssistantMessageRequest,
    service: AssistantServiceDep,
) -> AssistantMessageResponse:
    try:
        answer = await service.reply(payload.message)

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
        logger.exception("Assistant provider failure: %s", exc)

        raise HTTPException(
            status_code=502,
            detail="Assistant provider request failed",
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

    return AssistantMessageResponse(answer=answer)
