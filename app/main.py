from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from openai import AsyncOpenAI

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.assistant.service import AssistantService
from app.auth.service import AuthService
from app.core.config import Settings, get_settings
from app.db.session import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else get_settings()
    docs_enabled = config.environment != "production"

    if config.ai_enabled and (
        config.openai_api_key is None
        or not config.openai_api_key.get_secret_value().strip()
    ):
        raise ValueError("LIBRARY_OPENAI_API_KEY is required when AI is enabled")

    if config.jwt_secret is None:
        raise ValueError("LIBRARY_JWT_SECRET is required")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        application.state.assistant_service = None
        application.state.database = None
        application.state.auth_service = None

        try:
            async with AsyncExitStack() as stack:
                database = Database(config)
                stack.push_async_callback(database.close)
                application.state.database = database
                application.state.auth_service = await AuthService.create(database)

                if config.ai_enabled:
                    if config.openai_api_key is None:
                        raise RuntimeError("Missing OpenAI API key")

                    openai_client = await stack.enter_async_context(
                        AsyncOpenAI(
                            api_key=(config.openai_api_key.get_secret_value()),
                            timeout=config.ai_timeout_seconds,
                            max_retries=0,
                        )
                    )

                    application.state.assistant_service = AssistantService(
                        client=openai_client,
                        settings=config,
                        database=database,
                    )

                yield
        finally:
            application.state.assistant_service = None
            application.state.database = None
            application.state.auth_service = None

    app = FastAPI(
        title=config.app_name,
        debug=config.debug and config.environment == "local",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )
    app.state.settings = config

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1")

    return app
