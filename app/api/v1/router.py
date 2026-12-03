from fastapi import APIRouter

from app.api.v1.endpoints import (
    assistant,
    auth,
    book,
    conversations,
    genre,
    loan,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Auth"])
api_router.include_router(genre.router, prefix="/genre", tags=["Genre"])
api_router.include_router(book.router, prefix="/book", tags=["Books"])
api_router.include_router(loan.router, prefix="/loan", tags=["Loan"])
api_router.include_router(
    conversations.router, prefix="/conversations", tags=["Conversations"]
)
api_router.include_router(assistant.router, prefix="/assistant", tags=["Assistant"])
