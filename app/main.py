from collections.abc import AsyncGenerator
from contextlib import AsyncExitStack, asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.v1.router import api_router
from app.auth.service import AuthService
from app.core.config import Settings, get_settings
from app.db.session import Database


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings if settings is not None else get_settings()

    if config.jwt_secret is None:
        raise ValueError("SHOP_JWT_SECRET is required when AI is enabled")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
        application.state.database = None
        application.state.auth_service = None

        try:
            async with AsyncExitStack() as stack:
                database = Database(config)
                stack.push_async_callback(database.close)
                application.state.database = database
                application.state.auth_service = await AuthService.create(database)
            yield
        finally:
            await database.close()
            application.state.database = None
            application.state.auth_service = None

    app = FastAPI(
        title=config.app_name,
        debug=config.debug and config.environment == "local",
        lifespan=lifespan,
    )
    app.state.settings = config

    app.include_router(health_router)
    app.include_router(api_router, prefix="/api/v1")

    return app
