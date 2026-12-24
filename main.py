import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.error_handlers import register_error_handlers
from api.routers import auth, bookings, classes, members, trainers, users
from repositories.database import create_db_engine, create_session_factory, get_database_url
from repositories.schema import upgrade_schema
from repositories.sql_repository import SqlGymRepository
from services.accounts import AccountService
from services.passwords import PasswordHasher

logger = logging.getLogger("gym_api")


def create_app(
    database_url: str | None = None,
    hasher: PasswordHasher | None = None,
    admin_login: str | None = None,
    admin_password: str | None = None,
) -> FastAPI:
    url = database_url or get_database_url()
    password_hasher = hasher or PasswordHasher()
    login = admin_login or os.environ.get("ADMIN_LOGIN")
    password = admin_password or os.environ.get("ADMIN_PASSWORD")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        upgrade_schema(url)
        engine = create_db_engine(url)
        app.state.session_factory = create_session_factory(engine)
        app.state.hasher = password_hasher
        with app.state.session_factory() as session:
            repo = SqlGymRepository(session)
            if login and password:
                AccountService(repo, password_hasher).ensure_admin(login, password)
            with repo.transaction():
                has_admin = bool(repo.list_admins())
        if not has_admin:
            logger.warning("No administrator exists. Start with ADMIN_LOGIN and ADMIN_PASSWORD to create one.")
        yield
        engine.dispose()

    app = FastAPI(title="Gym API", lifespan=lifespan)
    register_error_handlers(app)
    for router_module in (auth, members, classes, trainers, bookings, users):
        app.include_router(router_module.router)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    host = os.environ.get("HOST", "localhost")
    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run()
