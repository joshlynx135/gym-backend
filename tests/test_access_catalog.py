import pytest

from domain.exceptions import PermissionDeniedError

OPERATIONS = [
    ("create_class", lambda s, w, t: s.create_class("New", 5)),
    ("update_class", lambda s, w, t: s.update_class(w.id, new_name="Hacked")),
    ("delete_class", lambda s, w, t: s.delete_class(w.id)),
    ("create_trainer", lambda s, w, t: s.create_trainer("New trainer")),
    ("update_trainer", lambda s, w, t: s.update_trainer(t.id, new_name="Hacked")),
    ("delete_trainer", lambda s, w, t: s.delete_trainer(t.id)),
    ("assign_trainer", lambda s, w, t: s.assign_trainer(w.id, t.id)),
    ("remove_trainer", lambda s, w, t: s.remove_trainer(w.id)),
]


def catalog_state(service):
    classes = sorted(
        ((c.to_dict(), c.enrolled_members_ids) for c in service.list_classes()),
        key=lambda pair: pair[0]["id"],
    )
    trainers = sorted((t.to_dict() for t in service.list_trainers()), key=lambda data: data["id"])
    return classes, trainers


@pytest.mark.parametrize(
    "operation", [operation for _, operation in OPERATIONS], ids=[name for name, _ in OPERATIONS]
)
def test_users_cannot_manage_the_catalog_and_nothing_changes(as_alice, service, operation):
    trainer = service.create_trainer("Anna")
    workout = service.create_class("Yoga", 5, trainer_id=trainer.id)
    before = catalog_state(service)

    with pytest.raises(PermissionDeniedError):
        operation(as_alice, workout, trainer)

    assert catalog_state(service) == before


def test_the_role_is_checked_before_the_resource_is_looked_up(as_alice):
    with pytest.raises(PermissionDeniedError):
        as_alice.delete_class("c-doesnotexist")
    with pytest.raises(PermissionDeniedError):
        as_alice.delete_trainer("t-doesnotexist")


def test_users_can_read_the_catalog(as_alice, service):
    trainer = service.create_trainer("Anna")
    workout = service.create_class("Yoga", 5, trainer_id=trainer.id)

    assert as_alice.get_class(workout.id).trainer_id == trainer.id
    assert [c.id for c in as_alice.list_classes(trainer_id=trainer.id)] == [workout.id]
    assert as_alice.get_trainer(trainer.id).name == "Anna"
    assert [t.id for t in as_alice.list_trainers()] == [trainer.id]


def test_admins_manage_the_catalog(service):
    trainer = service.create_trainer("Anna")
    workout = service.create_class("Yoga", 5)

    service.assign_trainer(workout.id, trainer.id)
    service.update_class(workout.id, new_capacity=8)
    service.remove_trainer(workout.id)
    service.delete_trainer(trainer.id)
    service.delete_class(workout.id)

    assert service.list_classes() == []
    assert service.list_trainers() == []
