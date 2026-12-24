from fastapi import APIRouter

from api.dependencies import UserAdminDep
from api.schemas import ReassignRequest, RoleChange

router = APIRouter(prefix="/api/users", tags=["Users (administrators)"])


@router.get("")
def list_users(admin_tools: UserAdminDep):
    return [user.to_dict() for user in admin_tools.list_users()]


@router.get("/{user_id}")
def get_user(user_id: str, admin_tools: UserAdminDep):
    return admin_tools.get_user(user_id).to_dict()


@router.put("/{user_id}/role")
def change_role(user_id: str, data: RoleChange, admin_tools: UserAdminDep):
    return admin_tools.change_role(user_id, data.role).to_dict()


@router.delete("/{user_id}")
def delete_user(user_id: str, admin_tools: UserAdminDep):
    admin_tools.delete_user(user_id)
    return {"message": "User deleted."}


@router.post("/{user_id}/reassign-members")
def reassign_members(user_id: str, data: ReassignRequest, admin_tools: UserAdminDep):
    return {"moved": admin_tools.reassign_members(user_id, data.to_user_id)}
