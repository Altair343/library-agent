import asyncio

from agents import (
    Agent,
    ModelSettings,
    OpenAIResponsesModel,
    RunConfig,
    Runner,
)
from openai import AsyncOpenAI

from app.assistant.prompts import LIBRARY_ASSISTANT_INSTRUCTIONS
from app.core.config import Settings
from app.core.exceptions import InvalidAssistantOutputError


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
        """
        self.timeout_seconds = settings.ai_timeout_seconds

        self.agent: Agent[None] = Agent(
            name="LibraryAssistant",
            instructions=LIBRARY_ASSISTANT_INSTRUCTIONS,
            model=OpenAIResponsesModel(
                model=settings.ai_model,
                openai_client=client,
            ),
            model_settings=ModelSettings(
                max_tokens=settings.ai_max_output_tokens,
                store=False,
            ),
        )

    async def reply(self, message: str) -> str:
        """Send a message to the agent and return its text response.

        Run the agent for at most one turn with tracing disabled. Check that the
        final output is a string containing at least one non-whitespace character.

        Args:
            message: Message to pass to the agent as input.

        Returns:
            str: The agent's response with leading and trailing whitespace removed.

        Raises:
            TimeoutError: If the run exceeds the timeout set by `ai_timeout_seconds`.
            InvalidAssistantOutputError: If the final output is not a string, is
                empty, or contains only whitespace.
        """
        async with asyncio.timeout(self.timeout_seconds):
            result = await Runner.run(
                self.agent,
                input=message,
                max_turns=1,
                run_config=RunConfig(
                    tracing_disabled=True,
                ),
            )

        answer = result.final_output

        if not isinstance(answer, str) or not answer.strip():
            raise InvalidAssistantOutputError("Expected a non-empty text response")

        return answer.strip()
