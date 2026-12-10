from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.book.tool_schemas import CatalogSearchResult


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


AnswerKind = Literal[
    "general_guidance",
    "clarification",
    "requires_store_data",
    "catalog_answer",
    "action_proposal",
    "policy_answer",
    "knowledge_answer",
]


class AssistantModelOutput(BaseModel):
    """
    The model must always generate a category.
    """

    model_config = ConfigDict(extra="forbid")

    answer: str
    kind: AnswerKind

    knowledge_source_ids: list[str] = Field(
        default_factory=list,
        max_length=6,
    )


class AssistantMessageResponse(BaseModel):
    """
    Allows `kind=null` when retrieving older responses created before this change.
    """

    model_config = ConfigDict(extra="forbid")

    answer: str
    kind: AnswerKind | None = None
    catalog_results: list[CatalogSearchResult] = Field(
        default_factory=list,
    )
    knowledge_searches: int = Field(
        default=0,
        ge=0,
        le=2,
    )
