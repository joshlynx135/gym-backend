import pytest
from sqlalchemy import text
from sqlalchemy.exc import DataError

from domain.limits import CAPACITY_MAX, ID_MAX_LENGTH, LOGIN_MAX_LENGTH, NAME_MAX_LENGTH


def test_validation_limits_match_the_database_columns(engine, clean_tables):
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT table_name, column_name, character_maximum_length FROM information_schema.columns "
                "WHERE table_schema = 'public' AND character_maximum_length IS NOT NULL"
            )
        ).all()
    lengths = {(row.table_name, row.column_name): row.character_maximum_length for row in rows}

    for table in ("members", "classes", "trainers"):
        assert lengths[(table, "name")] == NAME_MAX_LENGTH
    for table, column in [
        ("members", "id"),
        ("classes", "id"),
        ("trainers", "id"),
        ("users", "id"),
        ("classes", "trainer_id"),
        ("members", "owner_id"),
        ("bookings", "member_id"),
        ("bookings", "class_id"),
    ]:
        assert lengths[(table, column)] == ID_MAX_LENGTH
    assert lengths[("users", "login")] == LOGIN_MAX_LENGTH


def test_the_largest_accepted_values_are_really_stored(make_service):
    name = "я" * NAME_MAX_LENGTH
    workout = make_service().create_class(name, CAPACITY_MAX)

    stored = make_service().get_class(workout.id)

    assert stored.name == name
    assert stored.max_capacity == CAPACITY_MAX


def test_a_value_the_database_refuses_is_reported_as_data_error(make_service):
    repo = make_service().repo
    with pytest.raises(DataError):
        repo.get_member("m-\x00")
