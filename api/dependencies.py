import base64
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from domain.exceptions import AuthenticationError
from domain.models import User
from repositories.sql_repository import SqlGymRepository
from services.accounts import AccountService
from services.gym_service import GymService
from services.user_admin import UserAdminService


def get_session(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
    finally:
        session.close()


SessionDep = Annotated[Session, Depends(get_session)]


def get_accounts(request: Request, session: SessionDep) -> AccountService:
    return AccountService(SqlGymRepository(session), request.app.state.hasher)


AccountsDep = Annotated[AccountService, Depends(get_accounts)]


def read_basic_credentials(request: Request) -> tuple[str, str]:
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "basic" or not value.strip():
        raise AuthenticationError("Authentication is required.")
    try:
        decoded = base64.b64decode(value.strip(), validate=True).decode("utf-8")
    except ValueError:
        raise AuthenticationError("Invalid authentication header.") from None
    login, separator, password = decoded.partition(":")
    if not separator:
        raise AuthenticationError("Invalid authentication header.")
    return login, password


def get_current_user(request: Request, accounts: AccountsDep) -> User:
    login, password = read_basic_credentials(request)
    return accounts.authenticate(login, password)


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_service(session: SessionDep, user: CurrentUserDep) -> GymService:
    return GymService(SqlGymRepository(session), user)


def get_user_admin(session: SessionDep, user: CurrentUserDep) -> UserAdminService:
    return UserAdminService(SqlGymRepository(session), user)


ServiceDep = Annotated[GymService, Depends(get_service)]
UserAdminDep = Annotated[UserAdminService, Depends(get_user_admin)]
