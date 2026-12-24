from fastapi import APIRouter, status

from api.dependencies import AccountsDep, CurrentUserDep
from api.schemas import RegisterRequest

router = APIRouter(prefix="/api/auth", tags=["Accounts"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, accounts: AccountsDep):
    return accounts.register(data.login, data.password).to_dict()


@router.get("/me")
def current_account(user: CurrentUserDep):
    return user.to_dict()
