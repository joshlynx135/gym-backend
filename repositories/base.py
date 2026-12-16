from typing import Optional, Protocol
from contextlib import AbstractContextManager

from domain.models import ClassDetails, Member, Trainer, WorkoutClass


class GymRepository(Protocol):
    """Storage contract that GymService depends on.

    Rules every implementation follows:
      * get_* and list_* return NEW objects that nobody else holds. Changing them has
        no effect until save_* is called.
      * save_* inserts the object, or replaces the stored one with the same id.
      * for_update=True asks for exclusive access to that record until the current
        transaction ends (a row lock in PostgreSQL; ignored by the in-memory version).
      * Deleting a member or a class also removes the bookings that reference it.
      * transaction() returns a context manager: everything saved inside it is committed
        together when the block ends normally, and discarded when the block raises. Every
        implementation follows this rule.
      * The database refuses to delete a trainer that classes still reference (RESTRICT);
        the service checks first, so the user gets a clear error message.
    """

    def next_member_id(self) -> str: ...

    def next_class_id(self) -> str: ...

    def save_member(self, member: Member) -> None: ...

    def get_member(self, member_id: str, *, for_update: bool = False) -> Optional[Member]: ...


    def delete_member(self, member_id: str) -> None: ...

    def save_class(self, workout_class: WorkoutClass) -> None: ...

    def get_class(self, class_id: str, *, for_update: bool = False) -> Optional[WorkoutClass]: ...

    def list_members(self, member_type: Optional[str] = None) -> list[Member]: ...

    def list_classes(
        self, min_capacity: Optional[int] = None, trainer_id: Optional[str] = None
    ) -> list[WorkoutClass]: ...

    def list_class_details(
        self, min_capacity: Optional[int] = None, trainer_id: Optional[str] = None
    ) -> list[ClassDetails]: ...
    
    def delete_class(self, class_id: str) -> None: ...

    def count_bookings_of_member(self, member_id: str) -> int: ...

    def next_trainer_id(self) -> str: ...

    def save_trainer(self, trainer: Trainer) -> None: ...

    def get_trainer(self, trainer_id: str, *, for_update: bool = False) -> Optional[Trainer]: ...

    def list_trainers(self) -> list[Trainer]: ...

    def delete_trainer(self, trainer_id: str) -> None: ...

    def count_classes_of_trainer(self, trainer_id: str) -> int: ...
    
    def transaction(self) -> AbstractContextManager[None]: ...