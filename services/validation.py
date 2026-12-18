import re

from domain.exceptions import ValidationError
from domain.limits import (
    CAPACITY_MAX,
    ID_MAX_LENGTH,
    LOGIN_MAX_LENGTH,
    LOGIN_MIN_LENGTH,
    NAME_MAX_LENGTH,
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)

LOGIN_PATTERN = re.compile("[a-z0-9][a-z0-9._-]{%d,%d}" % (LOGIN_MIN_LENGTH - 1, LOGIN_MAX_LENGTH - 1))
MEMBER_TYPES = ("BASIC", "PREMIUM")
ROLES = ("USER", "ADMIN")


def _check_storable(value: str, field_name: str) -> None:
    if "\x00" in value:
        raise ValidationError(f"{field_name} must not contain NUL characters.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValidationError(f"{field_name} contains characters that cannot be stored.") from None


def text(value, field_name: str, max_length: int = NAME_MAX_LENGTH) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string.")
    cleaned = value.strip()
    if len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters long.")
    _check_storable(cleaned, field_name)
    return cleaned


def identifier(value, field_name: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValidationError(f"{field_name} must be a non-empty string.")
    if len(value) > ID_MAX_LENGTH:
        raise ValidationError(f"{field_name} must be at most {ID_MAX_LENGTH} characters long.")
    _check_storable(value, field_name)
    return value


def capacity(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= CAPACITY_MAX:
        raise ValidationError(f"Capacity must be an integer between 1 and {CAPACITY_MAX}.")
    return value


def member_type(value, label: str = "Type") -> str:
    if not isinstance(value, str) or value.strip().upper() not in MEMBER_TYPES:
        raise ValidationError(f"{label} must be either 'BASIC' or 'PREMIUM'.")
    return value.strip().upper()


def role(value) -> str:
    if not isinstance(value, str) or value.strip().upper() not in ROLES:
        raise ValidationError("Role must be either 'USER' or 'ADMIN'.")
    return value.strip().upper()


def class_filters(min_capacity, trainer_id) -> None:
    if min_capacity is not None and (
        isinstance(min_capacity, bool)
        or not isinstance(min_capacity, int)
        or not 0 <= min_capacity <= CAPACITY_MAX
    ):
        raise ValidationError(f"min_capacity must be an integer between 0 and {CAPACITY_MAX}.")
    if trainer_id is not None:
        identifier(trainer_id, "trainer_id")


def login(value) -> str:
    if not isinstance(value, str):
        raise ValidationError("Login must be a string.")
    cleaned = value.lower()
    if not LOGIN_PATTERN.fullmatch(cleaned):
        raise ValidationError(
            f"Login must be {LOGIN_MIN_LENGTH}-{LOGIN_MAX_LENGTH} characters: latin letters, digits, "
            "'.', '_' or '-', starting with a letter or a digit."
        )
    return cleaned


def password(value) -> str:
    if not isinstance(value, str):
        raise ValidationError("Password must be a string.")
    if not PASSWORD_MIN_LENGTH <= len(value) <= PASSWORD_MAX_LENGTH:
        raise ValidationError(f"Password must be {PASSWORD_MIN_LENGTH}-{PASSWORD_MAX_LENGTH} characters long.")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise ValidationError("Password contains characters that cannot be used.") from None
    return value
