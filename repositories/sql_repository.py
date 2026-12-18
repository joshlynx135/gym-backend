import uuid
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Optional

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from domain.exceptions import RuleViolationError
from domain.models import ROLE_ADMIN, ClassDetails, Member, Trainer, User, WorkoutClass, build_member
from repositories.orm import BookingRow, ClassRow, MemberRow, TrainerRow, UserRow

class SqlGymRepository:
    """PostgreSQL repository, following the same contract as the in-memory one.

    One instance wraps one SQLAlchemy Session, and one Session serves one request.
    """

    def __init__(self, session: Session) -> None:
        self._session = session
        self._depth = 0

    # --- Transactions ------------------------------------------------------
    @contextmanager
    def transaction(self) -> Iterator[None]:
        self._depth += 1
        try:
            yield
            if self._depth == 1:
                self._session.commit()
        except BaseException:
            if self._depth == 1:
                self._session.rollback()
            raise
        finally:
            self._depth -= 1

    # --- Helpers -----------------------------------------------------------
    @staticmethod
    def _locked(statement: Select, for_update: bool) -> Select:
        if not for_update:
            return statement
        # FOR UPDATE locks the row; populate_existing refreshes any copy the session holds
        return statement.with_for_update().execution_options(populate_existing=True)

    @staticmethod
    def _to_member(row: MemberRow) -> Member:
        return build_member(row.id, row.name, row.type, row.owner_id)


    @staticmethod
    def _to_class(row: ClassRow, member_ids: list[str]) -> WorkoutClass:
        return WorkoutClass(
            row.id, row.name, row.max_capacity,
            enrolled_member_ids=member_ids, trainer_id=row.trainer_id,
        )

    def _new_id(self, prefix: str, row_type: type) -> str:
        # Loop until we find an id that no row uses
        while True:
            candidate = f"{prefix}-{uuid.uuid4().hex[:8]}"
            if self._session.get(row_type, candidate) is None:
                return candidate

    def next_member_id(self) -> str:
        return self._new_id("m", MemberRow)

    def next_class_id(self) -> str:
        return self._new_id("c", ClassRow)

    # --- Members -----------------------------------------------------------
    def save_member(self, member: Member) -> None:
        row = self._session.get(MemberRow, member.id)
        if row is None:
            self._session.add(
                MemberRow(id=member.id, name=member.name, type=member.type_name, owner_id=member.owner_id)
            )
        else:
            row.name = member.name
            row.type = member.type_name
            row.owner_id = member.owner_id
        self._session.flush()

    def get_member(self, member_id: str, *, for_update: bool = False) -> Optional[Member]:
        statement = self._locked(select(MemberRow).where(MemberRow.id == member_id), for_update)
        row = self._session.execute(statement).scalar_one_or_none()
        return self._to_member(row) if row is not None else None

    def delete_member(self, member_id: str) -> None:
        # The database removes this member's bookings itself (ON DELETE CASCADE)
        self._session.execute(delete(MemberRow).where(MemberRow.id == member_id))

    # --- Classes -----------------------------------------------------------
    def save_class(self, workout_class: WorkoutClass) -> None:
        row = self._session.get(ClassRow, workout_class.id)
        if row is None:
            self._session.add(
                ClassRow(
                    id=workout_class.id,
                    name=workout_class.name,
                    max_capacity=workout_class.max_capacity,
                    trainer_id=workout_class.trainer_id,
                )
            )
        else:
            row.name = workout_class.name
            row.max_capacity = workout_class.max_capacity
            row.trainer_id = workout_class.trainer_id 
        self._session.flush()  # the class row must exist before bookings can reference it
        self._sync_bookings(workout_class.id, set(workout_class.enrolled_members_ids))

    def get_class(self, class_id: str, *, for_update: bool = False) -> Optional[WorkoutClass]:
        statement = self._locked(select(ClassRow).where(ClassRow.id == class_id), for_update)
        row = self._session.execute(statement).scalar_one_or_none()
        if row is None:
            return None
        member_ids = (
            self._session.execute(
                select(BookingRow.member_id).where(BookingRow.class_id == class_id).order_by(BookingRow.member_id)
            )
            .scalars()
            .all()
        )
        return self._to_class(row, list(member_ids))

    @staticmethod
    def _class_conditions(min_capacity, trainer_id) -> list:
        conditions = []
        if min_capacity is not None:
            conditions.append(ClassRow.max_capacity >= min_capacity)
        if trainer_id is not None:
            conditions.append(ClassRow.trainer_id == trainer_id)
        return conditions

    def list_members(
        self, member_type: Optional[str] = None, owner_id: Optional[str] = None
    ) -> list[Member]:
        statement = select(MemberRow).order_by(MemberRow.id)
        if member_type is not None:
            statement = statement.where(MemberRow.type == member_type)
        if owner_id is not None:
            statement = statement.where(MemberRow.owner_id == owner_id)
        rows = self._session.execute(statement).scalars().all()
        return [self._to_member(row) for row in rows]

    def list_classes(
        self, min_capacity: Optional[int] = None, trainer_id: Optional[str] = None
    ) -> list[WorkoutClass]:
        conditions = self._class_conditions(min_capacity, trainer_id)
        rows = self._session.execute(
            select(ClassRow).where(*conditions).order_by(ClassRow.id)
        ).scalars().all()

        rosters: dict[str, list[str]] = defaultdict(list)
        pairs = self._session.execute(
            select(BookingRow.class_id, BookingRow.member_id)
            .join(ClassRow, ClassRow.id == BookingRow.class_id)
            .where(*conditions)
            .order_by(BookingRow.member_id)
        )
        for class_id, member_id in pairs:
            rosters[class_id].append(member_id)

        return [self._to_class(row, rosters[row.id]) for row in rows]

    def list_class_details(
        self,
        min_capacity: Optional[int] = None,
        trainer_id: Optional[str] = None,
        member_owner_id: Optional[str] = None,
    ) -> list[ClassDetails]:
        enrolled = (
            select(func.count())
            .select_from(BookingRow)
            .where(BookingRow.class_id == ClassRow.id)
            .scalar_subquery()
        )
        statement = (
            select(ClassRow, enrolled)
            .where(*self._class_conditions(min_capacity, trainer_id))
            .options(joinedload(ClassRow.trainer))
            .order_by(ClassRow.id)
        )
        rows = self._session.execute(statement).all()
        if not rows:
            return []

        member_statement = (
            select(BookingRow.class_id, MemberRow)
            .join(MemberRow, MemberRow.id == BookingRow.member_id)
            .where(BookingRow.class_id.in_([class_row.id for class_row, _ in rows]))
            .order_by(MemberRow.id)
        )
        if member_owner_id is not None:
            member_statement = member_statement.where(MemberRow.owner_id == member_owner_id)

        members_by_class: dict[str, list[Member]] = defaultdict(list)
        for class_id, member_row in self._session.execute(member_statement):
            members_by_class[class_id].append(self._to_member(member_row))

        details = []
        for class_row, enrolled_count in rows:
            members = tuple(members_by_class[class_row.id])
            trainer = Trainer(class_row.trainer.id, class_row.trainer.name) if class_row.trainer else None
            details.append(
                ClassDetails(
                    workout_class=self._to_class(class_row, [member.id for member in members]),
                    trainer=trainer,
                    members=members,
                    enrolled=enrolled_count,
                )
            )
        return details

    def delete_class(self, class_id: str) -> None:
        # The database removes this class's bookings itself (ON DELETE CASCADE)
        self._session.execute(delete(ClassRow).where(ClassRow.id == class_id))

    # --- Users -------------------------------------------------------------
    @staticmethod
    def _to_user(row: UserRow) -> User:
        return User(row.id, row.login, row.role, row.password_hash)

    def next_user_id(self) -> str:
        return self._new_id("u", UserRow)

    def save_user(self, user: User) -> None:
        row = self._session.get(UserRow, user.id)
        try:
            if row is None:
                self._session.add(
                    UserRow(id=user.id, login=user.login, password_hash=user.password_hash, role=user.role)
                )
            else:
                row.login = user.login
                row.password_hash = user.password_hash
                row.role = user.role
            self._session.flush()
        except IntegrityError as error:
            if getattr(error.orig.diag, "constraint_name", None) == "uq_users_login":
                raise RuleViolationError("Login is already taken.") from error
            raise

    def get_user(self, user_id: str, *, for_update: bool = False) -> Optional[User]:
        statement = self._locked(select(UserRow).where(UserRow.id == user_id), for_update)
        row = self._session.execute(statement).scalar_one_or_none()
        return self._to_user(row) if row is not None else None

    def get_user_by_login(self, login: str, *, for_update: bool = False) -> Optional[User]:
        statement = self._locked(select(UserRow).where(UserRow.login == login), for_update)
        row = self._session.execute(statement).scalar_one_or_none()
        return self._to_user(row) if row is not None else None

    def list_users(self) -> list[User]:
        rows = self._session.execute(select(UserRow).order_by(UserRow.id)).scalars().all()
        return [self._to_user(row) for row in rows]

    def list_admins(self, *, for_update: bool = False) -> list[User]:
        statement = self._locked(
            select(UserRow).where(UserRow.role == ROLE_ADMIN).order_by(UserRow.id), for_update
        )
        return [self._to_user(row) for row in self._session.execute(statement).scalars().all()]

    def delete_user(self, user_id: str) -> None:
        self._session.execute(delete(UserRow).where(UserRow.id == user_id))

    def count_members_of_user(self, user_id: str) -> int:
        statement = select(func.count()).select_from(MemberRow).where(MemberRow.owner_id == user_id)
        return self._session.execute(statement).scalar_one()

    def reassign_members(self, from_user_id: str, to_user_id: str) -> int:
        result = self._session.execute(
            update(MemberRow).where(MemberRow.owner_id == from_user_id).values(owner_id=to_user_id)
        )
        return result.rowcount

    # --- Bookings ----------------------------------------------------------
    def count_bookings_of_member(self, member_id: str) -> int:
        statement = select(func.count()).select_from(BookingRow).where(BookingRow.member_id == member_id)
        return self._session.execute(statement).scalar_one()

    def _sync_bookings(self, class_id: str, desired_member_ids: set[str]) -> None:
        """Make the bookings table match the roster of the class object."""
        stored = set(
            self._session.execute(select(BookingRow.member_id).where(BookingRow.class_id == class_id)).scalars()
        )
        for member_id in sorted(desired_member_ids - stored):
            self._session.add(BookingRow(member_id=member_id, class_id=class_id))

        removed = stored - desired_member_ids
        if removed:
            self._session.execute(
                delete(BookingRow).where(BookingRow.class_id == class_id, BookingRow.member_id.in_(removed))
            )
        self._session.flush()

    # --- Trainers ----------------------------------------------------------
    def next_trainer_id(self) -> str:
        return self._new_id("t", TrainerRow)

    def save_trainer(self, trainer: Trainer) -> None:
        row = self._session.get(TrainerRow, trainer.id)
        if row is None:
            self._session.add(TrainerRow(id=trainer.id, name=trainer.name))
        else:
            row.name = trainer.name
        self._session.flush()

    def get_trainer(self, trainer_id: str, *, for_update: bool = False) -> Optional[Trainer]:
        statement = self._locked(select(TrainerRow).where(TrainerRow.id == trainer_id), for_update)
        row = self._session.execute(statement).scalar_one_or_none()
        return Trainer(row.id, row.name) if row is not None else None

    def list_trainers(self) -> list[Trainer]:
        rows = self._session.execute(select(TrainerRow).order_by(TrainerRow.id)).scalars().all()
        return [Trainer(row.id, row.name) for row in rows]

    def delete_trainer(self, trainer_id: str) -> None:
        # The database refuses this while a class still references the trainer (RESTRICT)
        self._session.execute(delete(TrainerRow).where(TrainerRow.id == trainer_id))

    def count_classes_of_trainer(self, trainer_id: str) -> int:
        statement = select(func.count()).select_from(ClassRow).where(ClassRow.trainer_id == trainer_id)
        return self._session.execute(statement).scalar_one()