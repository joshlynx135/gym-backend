import pytest

from domain.exceptions import AuthenticationError, RuleViolationError, ValidationError
from services.accounts import AccountService
from services.passwords import PasswordHasher

PASSWORD = "long enough password"


@pytest.fixture
def accounts(repo):
    return AccountService(repo, PasswordHasher(n=16, r=1, p=1))


def test_registration_creates_a_regular_user_with_a_hashed_password(accounts, repo):
    user = accounts.register("Newcomer", PASSWORD)

    stored = repo.get_user(user.id)
    assert (stored.login, stored.role) == ("newcomer", "USER")
    assert stored.password_hash.startswith("scrypt$")
    assert PASSWORD not in stored.password_hash


def test_the_shortest_and_longest_valid_values_are_accepted(accounts):
    accounts.register("abc", "12345678")
    accounts.register("a" * 32, "x" * 128)


@pytest.mark.parametrize("login", ["ALICE", "alice"])
def test_logins_are_unique_regardless_of_case(accounts, login):
    with pytest.raises(RuleViolationError, match="already taken"):
        accounts.register(login, PASSWORD)


@pytest.mark.parametrize(
    "login", ["", "ab", "a" * 33, "has space", "ünï", "-start", ".dot", "new\x00user", None, 5]
)
def test_invalid_logins_are_rejected_and_nothing_is_stored(accounts, repo, login):
    before = len(repo.list_users())

    with pytest.raises(ValidationError):
        accounts.register(login, PASSWORD)

    assert len(repo.list_users()) == before


@pytest.mark.parametrize("password", ["short", "x" * 129, "bad\ud800password", None, 12345678])
def test_invalid_passwords_are_rejected_and_nothing_is_stored(accounts, repo, password):
    before = len(repo.list_users())

    with pytest.raises(ValidationError):
        accounts.register("newcomer", password)

    assert len(repo.list_users()) == before


def test_a_registered_user_can_authenticate(accounts):
    user = accounts.register("newcomer", PASSWORD)

    assert accounts.authenticate("NEWCOMER", PASSWORD).id == user.id


@pytest.mark.parametrize(
    "login, password",
    [
        ("newcomer", "wrong password here"),
        ("nobody", PASSWORD),
        ("alice", PASSWORD),
        (None, PASSWORD),
        ("newcomer", None),
        ("new\x00comer", PASSWORD),
        ("newcomer", "x" * 1000),
        ("", ""),
    ],
)
def test_every_failed_authentication_looks_the_same(accounts, login, password):
    accounts.register("newcomer", PASSWORD)

    with pytest.raises(AuthenticationError, match="Invalid login or password"):
        accounts.authenticate(login, password)


def test_ensure_admin_creates_the_account_once_and_keeps_its_password(accounts, repo):
    accounts.ensure_admin("boss", "boss-password")
    accounts.ensure_admin("boss", "another-password")

    boss = repo.get_user_by_login("boss")
    assert boss.is_admin
    assert accounts.authenticate("boss", "boss-password").id == boss.id
    with pytest.raises(AuthenticationError):
        accounts.authenticate("boss", "another-password")


def test_ensure_admin_never_promotes_a_regular_account(accounts, repo):
    accounts.register("newcomer", PASSWORD)

    with pytest.raises(RuleViolationError):
        accounts.ensure_admin("newcomer", "boss-password")

    assert not repo.get_user_by_login("newcomer").is_admin
