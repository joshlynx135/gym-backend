import functools

from domain.exceptions import AuthenticationError, PermissionDeniedError
from domain.models import User
from repositories.base import GymRepository


def transactional(method):
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.repo.transaction():
            return method(self, *args, **kwargs)

    return wrapper


class ActingService:
    def __init__(self, repo: GymRepository, actor: User) -> None:
        self.repo = repo
        self.actor_id = actor.id

    def _current_actor(self) -> User:
        actor = self.repo.get_user(self.actor_id)
        if actor is None:
            raise AuthenticationError("The account no longer exists.")
        return actor

    def _require_admin(self) -> User:
        actor = self._current_actor()
        if not actor.is_admin:
            raise PermissionDeniedError("This operation requires the ADMIN role.")
        return actor
