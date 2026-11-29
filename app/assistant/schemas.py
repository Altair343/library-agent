from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AssistantMessageRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    message: str = Field(
        min_length=1,
        max_length=4000,
    )

    conversation_id: UUID | None = None
    request_id: UUID | None = None

    @model_validator(mode="after")
    def validate_conversation_request(self) -> Self:
        if (self.conversation_id is None) != (self.request_id is None):
            raise ValueError("conversation_id and request_id must be provided together")

        return self


class AssistantMessageResponse(BaseModel):
    answer: str
