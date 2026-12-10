class DbError(Exception):
    def __init__(self, detail: int):
        self.detail = detail
        super().__init__("Error DB")


class BookError(Exception):
    def __init__(self, detail: str, status_code: int):
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class LoanError(Exception):
    def __init__(self, detail: str, status_code: int) -> None:
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


class InvalidCredentialsError(Exception):
    pass


class InvalidAccessTokenError(Exception):
    pass


class InvalidAssistantOutputError(Exception):
    pass


class ConversationNotFoundError(Exception):
    pass


class ConversationConflictError(Exception):
    pass


class IdempotencyConflictError(Exception):
    pass


class CatalogToolError(Exception):
    pass


class CatalogInputError(CatalogToolError):
    pass
