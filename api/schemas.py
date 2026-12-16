from typing import Annotated, Literal, Optional

from pydantic import BaseModel, Field, StrictInt, field_validator

from domain.limits import CAPACITY_MAX, ID_MAX_LENGTH, NAME_MAX_LENGTH

MemberType = Literal["BASIC", "PREMIUM"]
Name = Annotated[str, Field(min_length=1, max_length=NAME_MAX_LENGTH)]
Identifier = Annotated[str, Field(min_length=1, max_length=ID_MAX_LENGTH)]
Capacity = Annotated[StrictInt, Field(gt=0, le=CAPACITY_MAX)]


def _normalize_member_type(value):
    return value.strip().upper() if isinstance(value, str) else value


class MemberCreate(BaseModel):
    name: Name
    type: MemberType

    @field_validator("type", mode="before")
    @classmethod
    def normalize_type(cls, value):
        return _normalize_member_type(value)


class MemberUpdate(BaseModel):
    name: Optional[Name] = None
    type: Optional[MemberType] = None

    @field_validator("type", mode="before")
    @classmethod
    def normalize_type(cls, value):
        return _normalize_member_type(value)


class ClassCreate(BaseModel):
    name: Name
    max_capacity: Capacity
    trainer_id: Optional[Identifier] = None


class ClassUpdate(BaseModel):
    name: Optional[Name] = None
    max_capacity: Optional[Capacity] = None


class TrainerCreate(BaseModel):
    name: Name


class TrainerUpdate(BaseModel):
    name: Optional[Name] = None


class TrainerAssign(BaseModel):
    trainer_id: Identifier


class BookingCreate(BaseModel):
    member_id: Identifier


class TransferRequest(BaseModel):
    member_id: Identifier
    from_class_id: Identifier
    to_class_id: Identifier