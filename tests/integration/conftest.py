import os
import re

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

from domain.models import User
from repositories.database import create_db_engine, create_session_factory
from repositories.schema import upgrade_schema
from repositories.sql_repository import SqlGymRepository
from services.gym_service import GymService

DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://gym:gym@localhost:5432/gym_test"


def pytest_collection_modifyitems(items):
    for item in items:
        if "database_url" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.integration)


def _database_name(url: str) -> str:
    name = make_url(url).database or ""
    if not re.fullmatch(r"[a-z0-9_]+_test", name):
        raise RuntimeError(f"Refusing to run database tests against {name!r}: the name must end in '_test'.")
    return name


def _admin_engine(url: str):
    return create_engine(make_url(url).set(database="postgres"), isolation_level="AUTOCOMMIT")


def _create_database_if_missing(url: str) -> None:
    name = _database_name(url)
    admin = _admin_engine(url)
    try:
        with admin.connect() as connection:
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()


def _recreate_database(url: str) -> None:
    name = _database_name(url)
    admin = _admin_engine(url)
    try:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
            connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_DATABASE_URL)
    _database_name(url)
    return url


@pytest.fixture(scope="session")
def engine(database_url):
    try:
        _create_database_if_missing(database_url)
    except OperationalError:
        pytest.exit("PostgreSQL is not reachable. Start it with: docker compose up -d --wait", returncode=2)

    test_engine = create_db_engine(database_url)
    with test_engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))
    upgrade_schema(database_url)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def clean_tables(engine):
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE bookings, classes, members, trainers, users"))
        connection.execute(
            text(
                "INSERT INTO users (id, login, password_hash, role) VALUES "
                "('u-admin', 'admin', NULL, 'ADMIN'), ('u-owner', 'owner', NULL, 'USER')"
            )
        )


@pytest.fixture
def make_service(engine, clean_tables):
    session_factory = create_session_factory(engine)
    sessions = []

    def build(user_id: str = "u-admin") -> GymService:
        session = session_factory()
        sessions.append(session)
        return GymService(SqlGymRepository(session), User(user_id, user_id))

    yield build
    for session in sessions:
        session.close()


@pytest.fixture
def migration_database_url(database_url) -> str:
    url = make_url(database_url).set(database="gym_migrations_test").render_as_string(hide_password=False)
    _recreate_database(url)
    return url
