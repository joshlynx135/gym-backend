from typing import Optional

from domain.exceptions import NotFoundError, PermissionDeniedError, RuleViolationError, ValidationError
from domain.models import ClassDetails, Member, Trainer, User, WorkoutClass, build_member
from services import validation
from services.common import ActingService, transactional


class GymService(ActingService):
    def _find_member(self, member_id: str, *, for_update: bool = False) -> Member:
        member = self.repo.get_member(validation.identifier(member_id, "Member id"), for_update=for_update)
        if member is None:
            raise NotFoundError(f"Member with ID {member_id} not found.")
        return member

    def _find_class(self, class_id: str, *, for_update: bool = False) -> WorkoutClass:
        workout_class = self.repo.get_class(validation.identifier(class_id, "Class id"), for_update=for_update)
        if workout_class is None:
            raise NotFoundError(f"Class with ID {class_id} not found.")
        return workout_class

    def _find_trainer(self, trainer_id: str, *, for_update: bool = False) -> Trainer:
        trainer = self.repo.get_trainer(validation.identifier(trainer_id, "Trainer id"), for_update=for_update)
        if trainer is None:
            raise NotFoundError(f"Trainer with ID {trainer_id} not found.")
        return trainer

    def _owned_member(self, actor: User, member_id: str, *, for_update: bool = False) -> Member:
        member = self._find_member(member_id, for_update=for_update)
        if member.owner_id != actor.id and not actor.is_admin:
            raise PermissionDeniedError("This member belongs to another user.")
        return member

    @transactional
    def create_member(self, name: str, member_type: str, owner_id: Optional[str] = None) -> Member:
        actor = self._current_actor()
        clean_name = validation.text(name, "Member name")
        target_type = validation.member_type(member_type)
        owner = actor.id if owner_id is None else validation.identifier(owner_id, "Owner id")
        if owner != actor.id and not actor.is_admin:
            raise PermissionDeniedError("Only an administrator can create members for other users.")
        if self.repo.get_user(owner, for_update=True) is None:
            raise NotFoundError(f"User with ID {owner} not found.")

        member = build_member(self.repo.next_member_id(), clean_name, target_type, owner)
        self.repo.save_member(member)
        return member

    @transactional
    def get_member(self, member_id: str) -> Member:
        return self._owned_member(self._current_actor(), member_id)

    @transactional
    def list_members(self, member_type: Optional[str] = None, owner_id: Optional[str] = None) -> list[Member]:
        actor = self._current_actor()
        if member_type is not None:
            member_type = validation.member_type(member_type, "Filter type")
        if owner_id is not None:
            owner_id = validation.identifier(owner_id, "Owner id")
        if not actor.is_admin:
            if owner_id not in (None, actor.id):
                raise PermissionDeniedError("Members of other users are not available.")
            owner_id = actor.id
        return self.repo.list_members(member_type, owner_id)

    @transactional
    def update_member(
        self,
        member_id: str,
        new_name: Optional[str] = None,
        new_type: Optional[str] = None,
        new_owner_id: Optional[str] = None,
    ) -> Member:
        actor = self._current_actor()
        new_owner = None
        if new_owner_id is not None:
            new_owner = validation.identifier(new_owner_id, "Owner id")
            if new_owner != actor.id and not actor.is_admin:
                raise PermissionDeniedError("Only an administrator can give a member to another user.")
            if self.repo.get_user(new_owner, for_update=True) is None:
                raise NotFoundError(f"User with ID {new_owner} not found.")

        member = self._owned_member(actor, member_id, for_update=True)
        if new_name is None and new_type is None and new_owner_id is None:
            raise ValidationError("At least one field ('name', 'type' or 'owner_id') must be provided for update.")

        clean_name = validation.text(new_name, "Member name") if new_name is not None else member.name
        target_type = validation.member_type(new_type) if new_type is not None else member.type_name
        owner = new_owner if new_owner is not None else member.owner_id

        updated = member
        if target_type != member.type_name:
            updated = build_member(member.id, clean_name, target_type, owner)
            current_bookings = self.repo.count_bookings_of_member(member.id)
            if current_bookings > updated.get_max_bookings():
                raise RuleViolationError(
                    f"Cannot change type to {target_type}: member has {current_bookings} active bookings, "
                    f"which exceeds the new limit of {updated.get_max_bookings()}."
                )
        updated.name = clean_name
        updated.owner_id = owner
        self.repo.save_member(updated)
        return updated

    @transactional
    def delete_member(self, member_id: str) -> None:
        member = self._owned_member(self._current_actor(), member_id, for_update=True)
        self.repo.delete_member(member.id)

    @transactional
    def create_trainer(self, name: str) -> Trainer:
        self._require_admin()
        trainer = Trainer(self.repo.next_trainer_id(), validation.text(name, "Trainer name"))
        self.repo.save_trainer(trainer)
        return trainer

    @transactional
    def get_trainer(self, trainer_id: str) -> Trainer:
        self._current_actor()
        return self._find_trainer(trainer_id)

    @transactional
    def list_trainers(self) -> list[Trainer]:
        self._current_actor()
        return self.repo.list_trainers()

    @transactional
    def update_trainer(self, trainer_id: str, new_name: Optional[str] = None) -> Trainer:
        self._require_admin()
        trainer = self._find_trainer(trainer_id, for_update=True)
        if new_name is None:
            raise ValidationError("At least one field ('name') must be provided for update.")
        trainer.name = validation.text(new_name, "Trainer name")
        self.repo.save_trainer(trainer)
        return trainer

    @transactional
    def delete_trainer(self, trainer_id: str) -> None:
        self._require_admin()
        trainer = self._find_trainer(trainer_id, for_update=True)
        class_count = self.repo.count_classes_of_trainer(trainer.id)
        if class_count > 0:
            raise RuleViolationError(
                f"Cannot delete trainer: {class_count} class(es) still use this trainer. "
                "Assign another trainer or remove the trainer from those classes first."
            )
        self.repo.delete_trainer(trainer.id)

    @transactional
    def create_class(self, name: str, max_capacity: int, trainer_id: Optional[str] = None) -> WorkoutClass:
        self._require_admin()
        clean_name = validation.text(name, "Class name")
        clean_capacity = validation.capacity(max_capacity)
        if trainer_id is not None:
            self._find_trainer(trainer_id, for_update=True)

        workout_class = WorkoutClass(self.repo.next_class_id(), clean_name, clean_capacity, trainer_id=trainer_id)
        self.repo.save_class(workout_class)
        return workout_class

    @transactional
    def get_class(self, class_id: str) -> WorkoutClass:
        self._current_actor()
        return self._find_class(class_id)

    @transactional
    def list_classes(
        self, min_capacity: Optional[int] = None, trainer_id: Optional[str] = None
    ) -> list[WorkoutClass]:
        self._current_actor()
        validation.class_filters(min_capacity, trainer_id)
        return self.repo.list_classes(min_capacity, trainer_id)

    @transactional
    def list_class_details(
        self, min_capacity: Optional[int] = None, trainer_id: Optional[str] = None
    ) -> list[ClassDetails]:
        actor = self._current_actor()
        validation.class_filters(min_capacity, trainer_id)
        visible_owner = None if actor.is_admin else actor.id
        return self.repo.list_class_details(min_capacity, trainer_id, visible_owner)

    @transactional
    def update_class(
        self, class_id: str, new_name: Optional[str] = None, new_capacity: Optional[int] = None
    ) -> WorkoutClass:
        self._require_admin()
        workout_class = self._find_class(class_id, for_update=True)
        if new_name is None and new_capacity is None:
            raise ValidationError("At least one field ('name' or 'max_capacity') must be provided for update.")

        clean_name = validation.text(new_name, "Class name") if new_name is not None else workout_class.name
        if new_capacity is not None:
            workout_class.resize(validation.capacity(new_capacity))
        workout_class.name = clean_name
        self.repo.save_class(workout_class)
        return workout_class

    @transactional
    def delete_class(self, class_id: str) -> None:
        self._require_admin()
        workout_class = self._find_class(class_id)
        self.repo.delete_class(workout_class.id)

    @transactional
    def assign_trainer(self, class_id: str, trainer_id: str) -> WorkoutClass:
        self._require_admin()
        trainer = self._find_trainer(trainer_id, for_update=True)
        workout_class = self._find_class(class_id, for_update=True)
        workout_class.assign_trainer(trainer.id)
        self.repo.save_class(workout_class)
        return workout_class

    @transactional
    def remove_trainer(self, class_id: str) -> WorkoutClass:
        self._require_admin()
        workout_class = self._find_class(class_id, for_update=True)
        workout_class.remove_trainer()
        self.repo.save_class(workout_class)
        return workout_class

    @transactional
    def book_class(self, member_id: str, class_id: str) -> WorkoutClass:
        actor = self._current_actor()
        validation.identifier(member_id, "Member id")
        validation.identifier(class_id, "Class id")
        member = self._owned_member(actor, member_id, for_update=True)
        workout_class = self._find_class(class_id, for_update=True)

        workout_class.ensure_can_enroll(member.id)
        if self.repo.count_bookings_of_member(member.id) >= member.get_max_bookings():
            raise RuleViolationError(f"Member {member.name} has reached their booking limit.")

        workout_class.enroll(member.id)
        self.repo.save_class(workout_class)
        return workout_class

    @transactional
    def cancel_booking(self, member_id: str, class_id: str) -> WorkoutClass:
        actor = self._current_actor()
        validation.identifier(member_id, "Member id")
        validation.identifier(class_id, "Class id")
        member = self._owned_member(actor, member_id, for_update=True)
        workout_class = self._find_class(class_id, for_update=True)

        workout_class.unenroll(member.id)
        self.repo.save_class(workout_class)
        return workout_class

    @transactional
    def transfer_booking(
        self, member_id: str, from_class_id: str, to_class_id: str
    ) -> tuple[WorkoutClass, WorkoutClass]:
        actor = self._current_actor()
        validation.identifier(member_id, "Member id")
        source_id = validation.identifier(from_class_id, "Class id")
        target_id = validation.identifier(to_class_id, "Class id")
        if source_id == target_id:
            raise ValidationError("'from_class_id' and 'to_class_id' must be different classes.")

        member = self._owned_member(actor, member_id, for_update=True)
        classes = {class_id: self._find_class(class_id, for_update=True) for class_id in sorted((source_id, target_id))}
        source, target = classes[source_id], classes[target_id]

        source.unenroll(member.id)
        target.enroll(member.id)

        self.repo.save_class(source)
        self.repo.save_class(target)
        return source, target
