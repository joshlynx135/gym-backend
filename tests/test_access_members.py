import pytest

from domain.exceptions import NotFoundError, PermissionDeniedError


def state_of(service):
    members = sorted((m.to_dict() for m in service.list_members()), key=lambda data: data["id"])
    classes = sorted(
        ((c.to_dict(), c.enrolled_members_ids) for c in service.list_classes()),
        key=lambda pair: pair[0]["id"],
    )
    return members, classes


def test_a_user_creates_members_for_themselves(as_alice):
    assert as_alice.create_member("Vera", "BASIC").owner_id == "u-alice"
    assert as_alice.create_member("Sam", "BASIC", "u-alice").owner_id == "u-alice"


def test_a_user_cannot_create_members_for_someone_else(as_alice, service):
    with pytest.raises(PermissionDeniedError):
        as_alice.create_member("Vera", "BASIC", "u-bob")

    assert service.list_members() == []


def test_an_admin_creates_members_for_any_user(service):
    assert service.create_member("Vera", "BASIC", "u-bob").owner_id == "u-bob"


def test_an_unknown_owner_is_rejected(service):
    with pytest.raises(NotFoundError):
        service.create_member("Vera", "BASIC", "u-nobody")

    assert service.list_members() == []


def test_a_user_manages_their_own_member(as_alice):
    member = as_alice.create_member("Vera", "BASIC")

    assert as_alice.get_member(member.id).name == "Vera"
    updated = as_alice.update_member(member.id, new_name="Vera S.", new_type="PREMIUM")
    assert (updated.name, updated.type_name, updated.owner_id) == ("Vera S.", "PREMIUM", "u-alice")
    as_alice.delete_member(member.id)
    with pytest.raises(NotFoundError):
        as_alice.get_member(member.id)


def test_an_admin_manages_the_member_of_any_user(service, as_alice):
    member = as_alice.create_member("Vera", "BASIC")

    assert service.get_member(member.id).owner_id == "u-alice"
    assert service.update_member(member.id, new_name="Renamed").owner_id == "u-alice"
    service.delete_member(member.id)
    assert service.list_members() == []


def test_users_list_only_their_own_members(as_alice, as_bob, service):
    as_alice.create_member("A1", "BASIC")
    as_alice.create_member("A2", "PREMIUM")
    as_bob.create_member("B1", "BASIC")

    assert {m.name for m in as_alice.list_members()} == {"A1", "A2"}
    assert {m.name for m in as_bob.list_members()} == {"B1"}
    assert len(service.list_members()) == 3


def test_the_type_filter_stays_inside_the_members_of_the_user(as_alice, as_bob):
    as_alice.create_member("A1", "BASIC")
    as_alice.create_member("A2", "PREMIUM")
    as_bob.create_member("B1", "PREMIUM")

    assert {m.name for m in as_alice.list_members("PREMIUM")} == {"A2"}


def test_an_admin_can_filter_members_by_owner(as_alice, as_bob, service):
    as_alice.create_member("A1", "BASIC")
    as_bob.create_member("B1", "BASIC")

    assert {m.name for m in service.list_members(owner_id="u-bob")} == {"B1"}


def test_a_user_cannot_list_the_members_of_another_user(as_alice):
    with pytest.raises(PermissionDeniedError):
        as_alice.list_members(owner_id="u-bob")

    assert as_alice.list_members(owner_id="u-alice") == []


def test_unknown_members_are_not_found(as_alice, service):
    with pytest.raises(NotFoundError):
        as_alice.get_member("m-doesnotexist")
    with pytest.raises(NotFoundError):
        service.get_member("m-doesnotexist")


def test_a_user_cannot_give_a_member_away(as_alice):
    member = as_alice.create_member("Vera", "BASIC")

    with pytest.raises(PermissionDeniedError):
        as_alice.update_member(member.id, new_owner_id="u-bob")

    assert as_alice.get_member(member.id).owner_id == "u-alice"


def test_naming_yourself_as_the_owner_is_allowed(as_alice):
    member = as_alice.create_member("Vera", "BASIC")

    assert as_alice.update_member(member.id, new_owner_id="u-alice").owner_id == "u-alice"


def test_an_admin_can_give_a_member_to_another_user(service, as_alice, as_bob):
    member = as_alice.create_member("Vera", "BASIC")

    assert service.update_member(member.id, new_owner_id="u-bob").owner_id == "u-bob"

    assert as_bob.get_member(member.id).name == "Vera"
    with pytest.raises(PermissionDeniedError):
        as_alice.get_member(member.id)


def test_giving_a_member_to_an_unknown_user_changes_nothing(service, as_alice):
    member = as_alice.create_member("Vera", "BASIC")

    with pytest.raises(NotFoundError):
        service.update_member(member.id, new_owner_id="u-nobody")

    assert service.get_member(member.id).owner_id == "u-alice"


@pytest.mark.parametrize(
    "operation",
    [
        lambda s, m, source, target: s.get_member(m.id),
        lambda s, m, source, target: s.update_member(m.id, new_name="Hacked"),
        lambda s, m, source, target: s.update_member(m.id, new_type="PREMIUM"),
        lambda s, m, source, target: s.update_member(m.id, new_owner_id="u-bob"),
        lambda s, m, source, target: s.delete_member(m.id),
        lambda s, m, source, target: s.book_class(m.id, target.id),
        lambda s, m, source, target: s.cancel_booking(m.id, source.id),
        lambda s, m, source, target: s.transfer_booking(m.id, source.id, target.id),
    ],
    ids=["get", "rename", "retype", "give_away", "delete", "book", "cancel", "transfer"],
)
def test_a_denied_operation_changes_nothing(as_alice, as_bob, service, operation):
    member = as_alice.create_member("Vera", "BASIC")
    source = service.create_class("Source", 5)
    target = service.create_class("Target", 5)
    as_alice.book_class(member.id, source.id)
    before = state_of(service)

    with pytest.raises(PermissionDeniedError):
        operation(as_bob, member, source, target)

    assert state_of(service) == before
