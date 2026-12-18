from domain.exceptions import NotFoundError, PermissionDeniedError, RuleViolationError, ValidationError
from domain.models import ROLE_ADMIN, User
from services import validation
from services.common import ActingService, transactional


class UserAdminService(ActingService):
    def _find_user(self, user_id: str, *, for_update: bool = False) -> User:
        user = self.repo.get_user(validation.identifier(user_id, "User id"), for_update=for_update)
        if user is None:
            raise NotFoundError(f"User with ID {user_id} not found.")
        return user

    def _lock_administrators(self) -> list[User]:
        actor = self._current_actor()
        admins = self.repo.list_admins(for_update=True)
        if actor.id not in {admin.id for admin in admins}:
            raise PermissionDeniedError("This operation requires the ADMIN role.")
        return admins

    @transactional
    def list_users(self) -> list[User]:
        self._require_admin()
        return self.repo.list_users()

    @transactional
    def get_user(self, user_id: str) -> User:
        self._require_admin()
        return self._find_user(user_id)

    @transactional
    def change_role(self, user_id: str, new_role: str) -> User:
        admins = self._lock_administrators()
        role = validation.role(new_role)
        target = self._find_user(user_id, for_update=True)
        if target.role == role:
            return target
        if target.is_admin and len(admins) == 1:
            raise RuleViolationError("The last administrator cannot lose the ADMIN role.")
        target.role = role
        self.repo.save_user(target)
        return target

    @transactional
    def delete_user(self, user_id: str) -> None:
        admins = self._lock_administrators()
        target = self._find_user(user_id, for_update=True)
        if target.is_admin and len(admins) == 1:
            raise RuleViolationError("The last administrator cannot be deleted.")
        owned = self.repo.count_members_of_user(target.id)
        if owned > 0:
            raise RuleViolationError(f"The user owns {owned} member(s). Reassign them first.")
        self.repo.delete_user(target.id)

    @transactional
    def reassign_members(self, from_user_id: str, to_user_id: str) -> int:
        self._lock_administrators()
        source_id = validation.identifier(from_user_id, "User id")
        target_id = validation.identifier(to_user_id, "User id")
        if source_id == target_id:
            raise ValidationError("The two users must be different.")
        for user_id in sorted((source_id, target_id)):
            self._find_user(user_id, for_update=True)
        return self.repo.reassign_members(source_id, target_id)
