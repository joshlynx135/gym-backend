import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from domain.exceptions import (
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    RuleViolationError,
    ValidationError,
)

logger = logging.getLogger("gym_api")

BASIC_CHALLENGE = {"WWW-Authenticate": 'Basic realm="Gym API", charset="UTF-8"'}


def _error(status_code: int, message: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"error": message}, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AuthenticationError)
    async def handle_authentication(request: Request, exc: AuthenticationError):
        return _error(401, str(exc), BASIC_CHALLENGE)

    @app.exception_handler(PermissionDeniedError)
    async def handle_permission_denied(request: Request, exc: PermissionDeniedError):
        return _error(403, str(exc))

    @app.exception_handler(NotFoundError)
    async def handle_not_found(request: Request, exc: NotFoundError):
        return _error(404, str(exc))

    @app.exception_handler(RuleViolationError)
    async def handle_rule_violation(request: Request, exc: RuleViolationError):
        return _error(409, str(exc))

    @app.exception_handler(ValidationError)
    async def handle_domain_validation(request: Request, exc: ValidationError):
        return _error(400, str(exc))

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(request: Request, exc: RequestValidationError):
        problems = [f"{'.'.join(str(part) for part in err['loc'])}: {err['msg']}" for err in exc.errors()]
        return _error(400, "; ".join(problems))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException):
        return _error(exc.status_code, str(exc.detail), exc.headers)

    @app.exception_handler(OperationalError)
    async def handle_database_unavailable(request: Request, exc: OperationalError):
        logger.error("Database unavailable on %s %s: %s", request.method, request.url.path, exc)
        return _error(503, "Database is temporarily unavailable. Try again later.")

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(request: Request, exc: IntegrityError):
        logger.warning("Integrity violation on %s %s: %s", request.method, request.url.path, exc)
        return _error(409, "The operation conflicts with existing data.")

    @app.exception_handler(DataError)
    async def handle_data_error(request: Request, exc: DataError):
        logger.warning("Database refused a value on %s %s: %s", request.method, request.url.path, exc)
        return _error(400, "A value is not acceptable for storage.")

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception):
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return _error(500, "Internal server error.")
