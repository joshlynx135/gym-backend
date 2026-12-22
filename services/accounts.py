from domain.exceptions import AuthenticationError, RuleViolationError, ValidationError
from domain.limits import PASSWORD_MAX_LENGTH
from domain.models import ROLE_ADMIN, ROLE_USER, User
from repositories.base import GymRepository
from services import validation
from services.passwords import PasswordHasher


class AccountService:
    def __init__(self, repo: GymRepository, hasher: PasswordHasher) -> None:
        self.repo = repo
        self.hasher = hasher

    def register(self, login: str, password: str) -> User:
        clean_login = validation.login(login)
        password_hash = self.hasher.hash(validation.password(password))
        with self.repo.transaction():
            user = User(self.repo.next_user_id(), clean_login, ROLE_USER, password_hash)
            self.repo.save_user(user)
        return user

    def authenticate(self, login, password) -> User:
        well_formed = isinstance(login, str) and isinstance(password, str) and len(password) <= PASSWORD_MAX_LENGTH
        user = None
        if well_formed:
            try:
                clean_login = validation.login(login)
            except ValidationError:
                clean_login = None
            if clean_login is not None:
                with self.repo.transaction():
                    user = self.repo.get_user_by_login(clean_login)

        stored_hash = user.password_hash if user is not None else None
        password_matches = self.hasher.verify(password if well_formed else "", stored_hash)
        if user is None or not password_matches:
            raise AuthenticationError("Invalid login or password.")
        return user

    def ensure_admin(self, login: str, password: str) -> None:
        clean_login = validation.login(login)
        password_hash = self.hasher.hash(validation.password(password))
        with self.repo.transaction():
            existing = self.repo.get_user_by_login(clean_login, for_update=True)
            if existing is None:
                self.repo.save_user(User(self.repo.next_user_id(), clean_login, ROLE_ADMIN, password_hash))
            elif not existing.is_admin:
                raise RuleViolationError(f"Login {clean_login} belongs to a regular account.")
