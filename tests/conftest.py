import pytest

from domain.models import ROLE_ADMIN, User
from repositories.in_memory import InMemoryGymRepository
from services.gym_service import GymService


@pytest.fixture
def repo() -> InMemoryGymRepository:
    repository = InMemoryGymRepository()
    repository.save_user(User("u-admin", "admin", ROLE_ADMIN))
    repository.save_user(User("u-owner", "owner"))
    repository.save_user(User("u-alice", "alice"))
    repository.save_user(User("u-bob", "bob"))
    return repository


@pytest.fixture
def make_service(repo):
    def build(user_id: str = "u-admin") -> GymService:
        return GymService(repo, repo.get_user(user_id))

    return build


@pytest.fixture
def service(make_service) -> GymService:
    return make_service("u-admin")


@pytest.fixture
def as_alice(make_service) -> GymService:
    return make_service("u-alice")


@pytest.fixture
def as_bob(make_service) -> GymService:
    return make_service("u-bob")
