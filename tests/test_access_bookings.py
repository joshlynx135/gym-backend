def test_a_user_books_transfers_and_cancels_their_own_member(as_alice, service):
    member = as_alice.create_member("Vera", "BASIC")
    source = service.create_class("Source", 5)
    target = service.create_class("Target", 5)

    assert as_alice.book_class(member.id, source.id).is_enrolled(member.id)
    moved_from, moved_to = as_alice.transfer_booking(member.id, source.id, target.id)
    assert not moved_from.is_enrolled(member.id)
    assert moved_to.is_enrolled(member.id)
    assert not as_alice.cancel_booking(member.id, target.id).is_enrolled(member.id)


def test_an_admin_manages_the_bookings_of_any_member(as_alice, service):
    member = as_alice.create_member("Vera", "BASIC")
    workout = service.create_class("Yoga", 5)

    assert service.book_class(member.id, workout.id).is_enrolled(member.id)
    assert not service.cancel_booking(member.id, workout.id).is_enrolled(member.id)


def test_the_number_of_enrolled_people_is_visible_to_everyone(as_alice, as_bob, service):
    workout = service.create_class("Yoga", 5)
    first = as_alice.create_member("Vera", "BASIC")
    second = as_bob.create_member("Sam", "BASIC")
    as_alice.book_class(first.id, workout.id)
    as_bob.book_class(second.id, workout.id)

    assert as_alice.get_class(workout.id).enrolled_count == 2
    assert as_bob.list_classes()[0].enrolled_count == 2


def test_class_details_show_each_user_only_their_own_members(as_alice, as_bob, service):
    trainer = service.create_trainer("Anna")
    workout = service.create_class("Yoga", 5, trainer_id=trainer.id)
    mine = as_alice.create_member("Vera", "BASIC")
    theirs = as_bob.create_member("Sam", "BASIC")
    as_alice.book_class(mine.id, workout.id)
    as_bob.book_class(theirs.id, workout.id)

    for_alice = as_alice.list_class_details()[0]
    for_admin = service.list_class_details()[0]

    assert [m.id for m in for_alice.members] == [mine.id]
    assert for_alice.enrolled == 2
    assert for_alice.trainer.name == "Anna"
    assert {m.id for m in for_admin.members} == {mine.id, theirs.id}
    assert for_admin.enrolled == 2


def test_class_details_filters_work_for_users(as_alice, service):
    anna = service.create_trainer("Anna")
    boris = service.create_trainer("Boris")
    service.create_class("Yoga", 5, trainer_id=anna.id)
    service.create_class("Boxing", 20, trainer_id=boris.id)

    assert [d.workout_class.name for d in as_alice.list_class_details(trainer_id=boris.id)] == ["Boxing"]
    assert [d.workout_class.name for d in as_alice.list_class_details(min_capacity=10)] == ["Boxing"]
