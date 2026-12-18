import pytest

from domain.exceptions import (
    AuthenticationError,
    NotFoundError,
    PermissionDeniedError,
    RuleViolationError,
    ValidationError,
)
from services.user_admin import UserAdminService


@pytest.fixture
def users_of(repo):
    def build(user_id: str = "u-admin") -> UserAdminService:
        return UserAdminService(repo, repo.get_user(user_id))

    return build


def roles(admin_tools) -> dict:
    return {user.id: user.role for user in admin_tools.list_users()}


def test_an_admin_lists_and_reads_users(users_of):
    admin_tools = users_of()

    assert {user.id for user in admin_tools.list_users()} >= {"u-admin", "u-alice", "u-bob"}
    assert admin_tools.get_user("u-alice").login == "alice"
    with pytest.raises(NotFoundError):
        admin_tools.get_user("u-nobody")


@pytest.mark.parametrize(
    "operation",
    [
        lambda tools: tools.list_users(),
        lambda tools: tools.get_user("u-bob"),
        lambda tools: tools.change_role("u-alice", "ADMIN"),
        lambda tools: tools.delete_user("u-bob"),
        lambda tools: tools.reassign_members("u-bob", "u-alice"),
    ],
    ids=["list", "get", "change_role", "delete", "reassign"],
)
def test_users_cannot_administer_users_and_nothing_changes(users_of, as_bob, operation):
    before = roles(users_of())
    as_bob.create_member("Sam", "BASIC")

    with pytest.raises(PermissionDeniedError):
        operation(users_of("u-alice"))

    assert roles(users_of()) == before
    assert len(as_bob.list_members()) == 1


def test_an_admin_promotes_and_demotes_users(users_of):
    admin_tools = users_of()

    assert admin_tools.change_role("u-alice", "admin").role == "ADMIN"
    assert roles(admin_tools)["u-alice"] == "ADMIN"
    assert users_of("u-alice").change_role("u-admin", "USER").role == "USER"


def test_an_unknown_role_is_rejected(users_of):
    with pytest.raises(ValidationError):
        users_of().change_role("u-alice", "SUPERUSER")

    assert roles(users_of())["u-alice"] == "USER"


def test_the_last_administrator_cannot_be_demoted_or_deleted(users_of):
    admin_tools = users_of()

    with pytest.raises(RuleViolationError, match="last administrator"):
        admin_tools.change_role("u-admin", "USER")
    with pytest.raises(RuleViolationError, match="last administrator"):
        admin_tools.delete_user("u-admin")

    assert roles(admin_tools)["u-admin"] == "ADMIN"


def test_a_user_with_members_cannot_be_deleted(users_of, as_alice):
    as_alice.create_member("Vera", "BASIC")

    with pytest.raises(RuleViolationError, match="owns 1 member"):
        users_of().delete_user("u-alice")

    assert "u-alice" in roles(users_of())


def test_members_can_be_reassigned_and_the_old_owner_deleted(users_of, as_alice, as_bob):
    as_alice.create_member("Vera", "BASIC")
    as_alice.create_member("Sam", "PREMIUM")

    assert users_of().reassign_members("u-alice", "u-bob") == 2

    assert {m.name for m in as_bob.list_members()} == {"Vera", "Sam"}
    users_of().delete_user("u-alice")
    assert "u-alice" not in roles(users_of())


def test_reassigning_to_an_unknown_user_moves_nothing(users_of, as_alice):
    as_alice.create_member("Vera", "BASIC")

    with pytest.raises(NotFoundError):
        users_of().reassign_members("u-alice", "u-nobody")

    assert len(as_alice.list_members()) == 1


def test_reassigning_to_the_same_user_is_rejected(users_of):
    with pytest.raises(ValidationError):
        users_of().reassign_members("u-alice", "u-alice")


def test_a_demoted_administrator_loses_access_immediately(users_of):
    users_of().change_role("u-alice", "ADMIN")
    alice_tools = users_of("u-alice")

    users_of().change_role("u-alice", "USER")

    with pytest.raises(PermissionDeniedError):
        alice_tools.list_users()


def test_a_deleted_account_can_no_longer_act(users_of, as_bob):
    users_of().delete_user("u-bob")

    with pytest.raises(AuthenticationError):
        as_bob.list_classes()
