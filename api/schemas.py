from typing import Annotated, Literal

from pydantic import BaseModel, Field, StrictInt, field_validator

from domain.limits import CAPACITY_MAX, ID_MAX_LENGTH, LOGIN_MAX_LENGTH, NAME_MAX_LENGTH, PASSWORD_MAX_LENGTH

MemberType = Literal["BASIC", "PREMIUM"]
Role = Literal["USER", "ADMIN"]
Name = Annotated[str, Field(min_length=1, max_length=NAME_MAX_LENGTH)]
Identifier = Annotated[str, Field(min_length=1, max_length=ID_MAX_LENGTH)]
Capacity = Annotated[StrictInt, Field(gt=0, le=CAPACITY_MAX)]


def _upper(value):
    return value.strip().upper() if isinstance(value, str) else value


class MemberCreate(BaseModel):
    name: Name
    type: MemberType
    owner_id: Identifier | None = None

    @field_validator("type", mode="before")
    @classmethod
    def normalize_type(cls, value):
        return _upper(value)


class MemberUpdate(BaseModel):
    name: Name | None = None
    type: MemberType | None = None
    owner_id: Identifier | None = None

    @field_validator("type", mode="before")
    @classmethod
    def normalize_type(cls, value):
        return _upper(value)


class ClassCreate(BaseModel):
    name: Name
    max_capacity: Capacity
    trainer_id: Identifier | None = None


class ClassUpdate(BaseModel):
    name: Name | None = None
    max_capacity: Capacity | None = None


class TrainerCreate(BaseModel):
    name: Name


class TrainerUpdate(BaseModel):
    name: Name | None = None


class TrainerAssign(BaseModel):
    trainer_id: Identifier


class BookingCreate(BaseModel):
    member_id: Identifier


class TransferRequest(BaseModel):
    member_id: Identifier
    from_class_id: Identifier
    to_class_id: Identifier


class RegisterRequest(BaseModel):
    login: str = Field(max_length=LOGIN_MAX_LENGTH)
    password: str = Field(max_length=PASSWORD_MAX_LENGTH)


class RoleChange(BaseModel):
    role: Role

    @field_validator("role", mode="before")
    @classmethod
    def normalize_role(cls, value):
        return _upper(value)


class ReassignRequest(BaseModel):
    to_user_id: Identifier
