import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text

from domain.exceptions import NotFoundError, PermissionDeniedError, RuleViolationError
from domain.models import Member, User, WorkoutClass
from repositories.database import create_session_factory
from repositories.sql_repository import SqlGymRepository
from services.accounts import AccountService
from services.gym_service import GymService
from services.passwords import PasswordHasher
from services.user_admin import UserAdminService

ADMIN = User("u-admin", "admin", "ADMIN")


@pytest.fixture
def sessions(engine, clean_tables):
    factory = create_session_factory(engine)
    opened = []

    def open_session():
        session = factory()
        opened.append(session)
        return session

    yield open_session
    for session in opened:
        session.close()


def add_users(engine, *rows):
    with engine.begin() as connection:
        for user_id, login, role in rows:
            connection.execute(
                text("INSERT INTO users (id, login, password_hash, role) VALUES (:id, :login, NULL, :role)"),
                {"id": user_id, "login": login, "role": role},
            )


def run_in_parallel(tasks, workers=12):
    def attempt(task):
        try:
            return task()
        except Exception as error:
            return error

    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(attempt, tasks))


def test_parallel_registrations_of_one_login_create_one_account(engine, sessions):
    hasher = PasswordHasher(n=16, r=1, p=1)

    def register():
        return AccountService(SqlGymRepository(sessions()), hasher).register("Newcomer", "newcomer-password")

    results = run_in_parallel([register] * 12)

    assert sum(isinstance(result, User) for result in results) == 1
    assert sum(isinstance(result, RuleViolationError) for result in results) == 11
    with engine.connect() as connection:
        count = connection.execute(text("SELECT count(*) FROM users WHERE login = 'newcomer'")).scalar_one()
    assert count == 1


def test_users_booking_the_last_seats_at_the_same_time(engine, sessions):
    add_users(engine, *[(f"u-{n:02d}", f"user{n:02d}", "USER") for n in range(12)])
    admin = GymService(SqlGymRepository(sessions()), ADMIN)
    workout = admin.create_class("Yoga", 5)
    members = [admin.create_member(f"Member {n}", "BASIC", f"u-{n:02d}") for n in range(12)]

    def book(n):
        def task():
            user = User(f"u-{n:02d}", f"user{n:02d}")
            return GymService(SqlGymRepository(sessions()), user).book_class(members[n].id, workout.id)

        return task

    results = run_in_parallel([book(n) for n in range(12)])

    assert sum(isinstance(result, WorkoutClass) for result in results) == 5
    assert sum(isinstance(result, RuleViolationError) for result in results) == 7
    assert admin.get_class(workout.id).enrolled_count == 5


def test_other_users_cannot_change_a_member_even_under_load(engine, sessions):
    add_users(engine, ("u-alice", "alice", "USER"), ("u-bob", "bob", "USER"))
    alice = GymService(SqlGymRepository(sessions()), User("u-alice", "alice"))
    member = alice.create_member("Vera", "BASIC")

    def attack(kind):
        def task():
            bob = GymService(SqlGymRepository(sessions()), User("u-bob", "bob"))
            if kind == "rename":
                return bob.update_member(member.id, new_name="Hacked")
            if kind == "give":
                return bob.update_member(member.id, new_owner_id="u-bob")
            return bob.delete_member(member.id)

        return task

    results = run_in_parallel([attack(kind) for kind in ("rename", "give", "delete")] * 6)

    assert all(isinstance(result, PermissionDeniedError) for result in results)
    stored = alice.get_member(member.id)
    assert (stored.name, stored.owner_id) == ("Vera", "u-alice")


def test_two_administrators_cannot_demote_each_other(engine, sessions):
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM users WHERE id = 'u-admin'"))
    add_users(engine, ("u-a1", "adminone", "ADMIN"), ("u-a2", "admintwo", "ADMIN"))
    barrier = threading.Barrier(2)

    def demote(actor_id, login, target_id):
        def task():
            tools = UserAdminService(SqlGymRepository(sessions()), User(actor_id, login, "ADMIN"))
            barrier.wait()
            return tools.change_role(target_id, "USER")

        return task

    results = run_in_parallel([demote("u-a1", "adminone", "u-a2"), demote("u-a2", "admintwo", "u-a1")], workers=2)

    assert sum(isinstance(result, User) for result in results) == 1
    assert sum(isinstance(result, PermissionDeniedError) for result in results) == 1
    with engine.connect() as connection:
        admins = connection.execute(text("SELECT count(*) FROM users WHERE role = 'ADMIN'")).scalar_one()
    assert admins == 1


def test_deleting_a_user_and_creating_their_member_never_leave_an_ownerless_member(engine, sessions):
    for number in range(15):
        owner_id = f"u-v{number:02d}"
        add_users(engine, (owner_id, f"victim{number:02d}", "USER"))
        barrier = threading.Barrier(2)

        def delete_user():
            tools = UserAdminService(SqlGymRepository(sessions()), ADMIN)
            barrier.wait()
            return tools.delete_user(owner_id)

        def create_member():
            service = GymService(SqlGymRepository(sessions()), ADMIN)
            barrier.wait()
            return service.create_member("Vera", "BASIC", owner_id)

        deleted, created = run_in_parallel([delete_user, create_member], workers=2)

        user_deleted = deleted is None
        member_created = isinstance(created, Member)
        assert user_deleted != member_created
        if user_deleted:
            assert isinstance(created, NotFoundError)
        else:
            assert isinstance(deleted, RuleViolationError)
