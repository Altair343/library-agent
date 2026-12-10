import asyncio

from agents import (
    Agent,
    ModelSettings,
    OpenAIResponsesModel,
    RunConfig,
    Runner,
    TResponseInputItem,
)
from openai import AsyncOpenAI

from app.assistant.prompts import LIBRARY_ASSISTANT_INSTRUCTIONS
from app.assistant.schemas import (
    AssistantMessageResponse,
    AssistantModelOutput,
)
from app.assistant.tools import (
    AssistantContext,
    get_product_by_id,
    search_books,
)
from app.core.config import Settings
from app.core.exceptions import InvalidAssistantOutputError
from app.db.session import Database


class AssistantService:
    """Manage text responses for LibraryAssistant.

    Configure the agent once and reuse it for each message. Each call to
    `reply` starts a new run with the received message as its only input.
    History from previous calls is omitted.
    """

    def __init__(
        self,
        client: AsyncOpenAI,
        settings: Settings,
        database: Database,
    ) -> None:
        """Configure the agent with the application's instructions and limits.

        Use `LIBRARY_ASSISTANT_INSTRUCTIONS` as the agent's instructions and
        configure the model with `store=False`. Save the timeout that `reply`
        will enforce for each run.

        Args:
            client: Asynchronous OpenAI client that the model will use.
            settings: Application settings that specify the model (`ai_model`),
                the maximum number of output tokens (`ai_max_output_tokens`),
                and the timeout in seconds for each run (`ai_timeout_seconds`).
            database:
        """
        self.timeout_seconds = settings.ai_timeout_seconds
        self.database = database

        self.agent: Agent[AssistantContext] = Agent(
            name="LibraryAssistant",
            instructions=LIBRARY_ASSISTANT_INSTRUCTIONS,
            model=OpenAIResponsesModel(
                model=settings.ai_model,
                openai_client=client,
            ),
            model_settings=ModelSettings(
                max_tokens=settings.ai_max_output_tokens,
                store=False,
                parallel_tool_calls=False,
            ),
            output_type=AssistantModelOutput,
            tools=[
                search_books,
                get_product_by_id,
            ],
        )

    async def reply(
        self,
        message: str,
        *,
        history: list[tuple[str, str]] | None = None,
    ) -> AssistantMessageResponse:
        """Generates an assistant response using the provided conversation history.

        Converts the conversation history into the input format expected by the
        agent, appends the current user message, and executes the agent within the
        configured timeout.

        The agent is allowed a single execution turn, and tracing is disabled
        for this run. The final output is validated to ensure it has the expected
        type and contains a non-empty answer before being returned.

        Args:
            message: Current user message to be processed by the assistant.
            history: Optional conversation history represented as a list of
                `(user_message, assistant_message)` pairs, ordered from oldest
                to most recent. Defaults to `None`.

        Returns:
            An `AssistantMessageResponse` containing the generated answer and
            its classification.

        Raises:
            TimeoutError: If the agent execution exceeds the configured timeout.
            InvalidAssistantOutputError: If the agent returns an unexpected
                output type or an empty answer.
            AgentsException: If the agent execution fails.
        """
        items: list[TResponseInputItem] = []
        context = AssistantContext(
            database=self.database,
        )

        for user_message, assistant_message in history or []:
            items.append(
                {
                    "role": "user",
                    "content": user_message,
                }
            )
            items.append(
                {
                    "role": "assistant",
                    "content": assistant_message,
                }
            )

        items.append(
            {
                "role": "user",
                "content": message,
            }
        )

        async with asyncio.timeout(self.timeout_seconds):
            result = await Runner.run(
                self.agent,
                input=items,
                context=context,
                max_turns=8,
                run_config=RunConfig(
                    tracing_disabled=True,
                ),
            )

        output = result.final_output

        if not isinstance(output, AssistantModelOutput):
            raise InvalidAssistantOutputError(
                "Assistant returned an unexpected output type"
            )

        answer = output.answer.strip()

        if not answer:
            raise InvalidAssistantOutputError("Assistant returned an empty answer")

        if output.kind == "catalog_answer" and not context.catalog_results:
            raise InvalidAssistantOutputError(
                "Catalog answer requires a successful catalog lookup"
            )

        return AssistantMessageResponse(
            answer=answer,
            kind=output.kind,
            catalog_results=context.catalog_results,
        )
