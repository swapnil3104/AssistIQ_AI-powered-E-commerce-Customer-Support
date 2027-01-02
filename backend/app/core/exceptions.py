from fastapi import HTTPException
from fastapi.status import HTTP_400_BAD_REQUEST, HTTP_401_UNAUTHORIZED, HTTP_403_FORBIDDEN, HTTP_404_NOT_FOUND, HTTP_422_UNPROCESSABLE_ENTITY, HTTP_500_INTERNAL_SERVER_ERROR


class SupportRAGError(HTTPException):
    """Base exception for SupportRAG AI."""
    def __init__(self, detail: str, status_code: int = HTTP_500_INTERNAL_SERVER_ERROR):
        super().__init__(status_code=status_code, detail=detail)


class BadRequestError(SupportRAGError):
    def __init__(self, detail: str = "Bad request"):
        super().__init__(detail=detail, status_code=HTTP_400_BAD_REQUEST)


class UnauthorizedError(SupportRAGError):
    def __init__(self, detail: str = "Unauthorized"):
        super().__init__(detail=detail, status_code=HTTP_401_UNAUTHORIZED)


class ForbiddenError(SupportRAGError):
    def __init__(self, detail: str = "Forbidden"):
        super().__init__(detail=detail, status_code=HTTP_403_FORBIDDEN)


class NotFoundError(SupportRAGError):
    def __init__(self, detail: str = "Not found"):
        super().__init__(detail=detail, status_code=HTTP_404_NOT_FOUND)


class ValidationError(SupportRAGError):
    def __init__(self, detail: str = "Validation error"):
        super().__init__(detail=detail, status_code=HTTP_422_UNPROCESSABLE_ENTITY)


class InternalError(SupportRAGError):
    def __init__(self, detail: str = "Internal server error"):
        super().__init__(detail=detail, status_code=HTTP_500_INTERNAL_SERVER_ERROR)