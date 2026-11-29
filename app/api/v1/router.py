from fastapi import APIRouter

from app.api.v1.endpoints import assistant, auth, book

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(book.router, prefix="/book", tags=["Books"])
api_router.include_router(assistant.router, prefix="/assistant", tags=["Assistant"])
