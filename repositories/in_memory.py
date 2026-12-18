import copy
import uuid
from typing import Optional
from collections.abc import Iterator
from contextlib import contextmanager
from domain.exceptions import RuleViolationError
from domain.models import ClassDetails, Member, Trainer, User, WorkoutClass

class InMemoryGymRepository:
    """Dictionary-based repository used by the unit tests.

    It follows the same contract as the PostgreSQL repository: callers always receive
    copies, and a change becomes stored only when save_* is called.
    """

    def __init__(self) -> None:
        self._members: dict[str, Member] = {}
        self._classes: dict[str, WorkoutClass] = {}
        self._trainers: dict[str, Trainer] = {}
        self._users: dict[str, User] = {} 
        self._depth = 0
        
    #ID generation 
    @staticmethod
    def _new_id(prefix: str, existing: dict) -> str:
        while True:
            candidate = f"{prefix}-{uuid.uuid4().hex[:8]}"
            if candidate not in existing:
                return candidate

    def next_member_id(self) -> str:
        return self._new_id("m", self._members)

    def next_class_id(self) -> str:
        return self._new_id("c", self._classes)

    #Members 
    def save_member(self, member: Member) -> None:
        self._members[member.id] = copy.deepcopy(member)

    def get_member(self, member_id: str, *, for_update: bool = False) -> Optional[Member]:
        member = self._members.get(member_id)
        return copy.deepcopy(member) if member is not None else None

    @staticmethod
    def _matches(workout_class: WorkoutClass, min_capacity, trainer_id) -> bool:
        return (min_capacity is None or workout_class.max_capacity >= min_capacity) and (
            trainer_id is None or workout_class.trainer_id == trainer_id
        )

    def list_members(
        self, member_type: Optional[str] = None, owner_id: Optional[str] = None
    ) -> list[Member]:
        return [
            copy.deepcopy(member)
            for member in self._members.values()
            if (member_type is None or member.type_name == member_type)
            and (owner_id is None or member.owner_id == owner_id)
        ]

    def list_classes(
        self, min_capacity: Optional[int] = None, trainer_id: Optional[str] = None
    ) -> list[WorkoutClass]:
        return [
            copy.deepcopy(workout_class)
            for workout_class in self._classes.values()
            if self._matches(workout_class, min_capacity, trainer_id)
        ]
    def delete_member(self, member_id: str) -> None:
        self._members.pop(member_id, None)
        # Imitates ON DELETE CASCADE of the SQL schema: remove the member's bookings
        for workout_class in self._classes.values():
            if workout_class.is_enrolled(member_id):
                workout_class.unenroll(member_id)

    #Classes 
    def save_class(self, workout_class: WorkoutClass) -> None:
        self._classes[workout_class.id] = copy.deepcopy(workout_class)

    def get_class(self, class_id: str, *, for_update: bool = False) -> Optional[WorkoutClass]:
        workout_class = self._classes.get(class_id)
        return copy.deepcopy(workout_class) if workout_class is not None else None

    def delete_class(self, class_id: str) -> None:
        # The roster lives inside the class object, so its bookings disappear with it
        self._classes.pop(class_id, None)

    # Bookings
    def count_bookings_of_member(self, member_id: str) -> int:
        return sum(1 for workout_class in self._classes.values() if workout_class.is_enrolled(member_id))

    # Trainers 
    def next_trainer_id(self) -> str:
        return self._new_id("t", self._trainers)

    def save_trainer(self, trainer: Trainer) -> None:
        self._trainers[trainer.id] = copy.deepcopy(trainer)

    def get_trainer(self, trainer_id: str, *, for_update: bool = False) -> Optional[Trainer]:
        trainer = self._trainers.get(trainer_id)
        return copy.deepcopy(trainer) if trainer is not None else None

    def list_trainers(self) -> list[Trainer]:
        return [copy.deepcopy(trainer) for trainer in self._trainers.values()]

    def delete_trainer(self, trainer_id: str) -> None:
        self._trainers.pop(trainer_id, None)

    def count_classes_of_trainer(self, trainer_id: str) -> int:
        return sum(1 for workout_class in self._classes.values() if workout_class.trainer_id == trainer_id)

    # Read models 
    def list_class_details(
        self,
        min_capacity: Optional[int] = None,
        trainer_id: Optional[str] = None,
        member_owner_id: Optional[str] = None,
    ) -> list[ClassDetails]:
        details = []
        for workout_class in sorted(self._classes.values(), key=lambda c: c.id):
            if not self._matches(workout_class, min_capacity, trainer_id):
                continue
            trainer = self._trainers.get(workout_class.trainer_id)
            members = tuple(
                copy.deepcopy(self._members[member_id])
                for member_id in workout_class.enrolled_members_ids
                if member_id in self._members
                and (member_owner_id is None or self._members[member_id].owner_id == member_owner_id)
            )
            visible = WorkoutClass(
                workout_class.id,
                workout_class.name,
                workout_class.max_capacity,
                enrolled_member_ids=[member.id for member in members],
                trainer_id=workout_class.trainer_id,
            )
            details.append(
                ClassDetails(
                    workout_class=visible,
                    trainer=copy.deepcopy(trainer) if trainer is not None else None,
                    members=members,
                    enrolled=workout_class.enrolled_count,
                )
            )
        return details

    def next_user_id(self) -> str:
        return self._new_id("u", self._users)

    def save_user(self, user: User) -> None:
        for other in self._users.values():
            if other.login == user.login and other.id != user.id:
                raise RuleViolationError("Login is already taken.")
        self._users[user.id] = copy.deepcopy(user)

    def get_user(self, user_id: str, *, for_update: bool = False) -> Optional[User]:
        user = self._users.get(user_id)
        return copy.deepcopy(user) if user is not None else None

    def get_user_by_login(self, login: str, *, for_update: bool = False) -> Optional[User]:
        for user in self._users.values():
            if user.login == login:
                return copy.deepcopy(user)
        return None

    def list_users(self) -> list[User]:
        return [copy.deepcopy(user) for user in sorted(self._users.values(), key=lambda u: u.id)]

    def list_admins(self, *, for_update: bool = False) -> list[User]:
        return [user for user in self.list_users() if user.is_admin]

    def delete_user(self, user_id: str) -> None:
        self._users.pop(user_id, None)

    def count_members_of_user(self, user_id: str) -> int:
        return sum(1 for member in self._members.values() if member.owner_id == user_id)

    def reassign_members(self, from_user_id: str, to_user_id: str) -> int:
        moved = 0
        for member in self._members.values():
            if member.owner_id == from_user_id:
                member.owner_id = to_user_id
                moved += 1
        return moved
    
    @contextmanager
    def transaction(self) -> Iterator[None]:
        self._depth += 1
        saved = None
        if self._depth == 1:
            saved = (
                copy.deepcopy(self._members),
                copy.deepcopy(self._classes),
                copy.deepcopy(self._trainers),
                copy.deepcopy(self._users),
            )
        try:
            yield
        except BaseException:
            if saved is not None:
                self._members, self._classes, self._trainers, self._users = saved
            raise
        finally:
            self._depth -= 1