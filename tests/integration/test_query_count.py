import re
from contextlib import contextmanager

import pytest
from sqlalchemy import event

QUERIES = 3


@contextmanager
def count_selects(engine):
    selects = []

    def record(connection, cursor, statement, parameters, context, executemany):
        if re.search(r"\bFROM\b", statement, re.IGNORECASE):
            selects.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield selects
    finally:
        event.remove(engine, "before_cursor_execute", record)


def seed_classes(make_service, class_count: int) -> None:
    service = make_service()
    trainers = [service.create_trainer(f"Trainer {i}") for i in range(5)]
    members = [service.create_member(f"Member {i}", "PREMIUM", "u-owner") for i in range(40)]
    for number in range(class_count):
        workout = service.create_class(f"Class {number}", 10, trainer_id=trainers[number % 5].id)
        for offset in (0, 1):
            service.book_class(members[(2 * number + offset) % 40].id, workout.id)


@pytest.mark.parametrize("class_count", [10, 50])
def test_class_details_need_a_constant_number_of_queries(make_service, engine, class_count):
    seed_classes(make_service, class_count)
    service = make_service()

    with count_selects(engine) as selects:
        details = service.list_class_details()

    assert len(details) == class_count
    assert all(item.trainer is not None and len(item.members) == 2 and item.enrolled == 2 for item in details)
    assert len(selects) == QUERIES


@pytest.mark.parametrize("class_count", [10, 50])
def test_the_plain_class_list_needs_a_constant_number_of_queries(make_service, engine, class_count):
    seed_classes(make_service, class_count)
    service = make_service()

    with count_selects(engine) as selects:
        classes = service.list_classes()

    assert len(classes) == class_count
    assert all(workout.enrolled_count == 2 for workout in classes)
    assert len(selects) == QUERIES


def test_class_filters_are_executed_by_the_database(make_service, engine):
    seed_classes(make_service, 50)
    service = make_service()
    trainer_id = service.list_class_details()[0].trainer.id

    with count_selects(engine) as selects:
        classes = service.list_classes(trainer_id=trainer_id)

    assert len(classes) == 10
    assert len(selects) == QUERIES
    assert sum("classes.trainer_id = " in statement for statement in selects) == 2
