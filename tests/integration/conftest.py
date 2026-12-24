import os
import re
import time

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError
from testcontainers.postgres import PostgresContainer

from domain.models import User
from repositories.database import create_db_engine, create_session_factory
from repositories.schema import upgrade_schema
from repositories.sql_repository import SqlGymRepository
from services.gym_service import GymService

POSTGRES_IMAGE = "postgres:18"
CONTAINER_USER = "gym"
CONTAINER_PASSWORD = "gym"
CONTAINER_DATABASE = "gym_test"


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


def _wait_until_ready(url: str, timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while True:
        admin = _admin_engine(url)
        try:
            with admin.connect() as connection:
                connection.execute(text("SELECT 1"))
            return
        except OperationalError:
            if time.monotonic() > deadline:
                pytest.exit("PostgreSQL did not become ready in time.", returncode=2)
            time.sleep(0.5)
        finally:
            admin.dispose()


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
def database_url():
    external = os.environ.get("TEST_DATABASE_URL")
    if external:
        _database_name(external)
        yield external
        return

    container = PostgresContainer(
        POSTGRES_IMAGE,
        username=CONTAINER_USER,
        password=CONTAINER_PASSWORD,
        dbname=CONTAINER_DATABASE,
    )
    try:
        container.start()
    except Exception as error:
        pytest.exit(f"Cannot start PostgreSQL with Testcontainers. Is Docker running? {error}", returncode=2)
    try:
        host = container.get_container_host_ip()
        port = container.get_exposed_port(5432)
        yield f"postgresql+psycopg://{CONTAINER_USER}:{CONTAINER_PASSWORD}@{host}:{port}/{CONTAINER_DATABASE}"
    finally:
        container.stop()


@pytest.fixture(scope="session")
def engine(database_url):
    _wait_until_ready(database_url)
    _create_database_if_missing(database_url)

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
