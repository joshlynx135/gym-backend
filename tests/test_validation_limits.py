import pytest

from domain.exceptions import ValidationError
from domain.limits import CAPACITY_MAX, ID_MAX_LENGTH, NAME_MAX_LENGTH


def test_names_as_long_as_the_database_allows_are_accepted(service):
    name = "a" * NAME_MAX_LENGTH
    assert service.create_member(name + "   ", "BASIC", "u-owner").name == name
    assert service.create_class(name, 5).name == name
    assert service.create_trainer(name).name == name


@pytest.mark.parametrize("bad_name", ["a" * (NAME_MAX_LENGTH + 1), "bad\x00name", "lone\ud800surrogate"])
def test_names_the_database_cannot_store_are_rejected(service, bad_name):
    with pytest.raises(ValidationError):
        service.create_member(bad_name, "BASIC", "u-owner")
    with pytest.raises(ValidationError):
        service.create_class(bad_name, 5)
    with pytest.raises(ValidationError):
        service.create_trainer(bad_name)
    assert service.list_members() == []
    assert service.list_classes() == []
    assert service.list_trainers() == []


def test_the_largest_capacity_is_accepted(service):
    assert service.create_class("Yoga", CAPACITY_MAX).max_capacity == CAPACITY_MAX


def test_capacity_above_the_database_maximum_is_rejected(service):
    with pytest.raises(ValidationError):
        service.create_class("Yoga", CAPACITY_MAX + 1)
    assert service.list_classes() == []


def test_a_trainer_id_longer_than_the_column_is_rejected(service):
    with pytest.raises(ValidationError):
        service.create_class("Yoga", 5, trainer_id="t" * (ID_MAX_LENGTH + 1))

@pytest.mark.parametrize("bad_filter", [-1, CAPACITY_MAX + 1])
def test_min_capacity_outside_the_integer_range_is_rejected(service, bad_filter):
    with pytest.raises(ValidationError):
        service.list_classes(min_capacity=bad_filter)
    with pytest.raises(ValidationError):
        service.list_class_details(min_capacity=bad_filter)

        