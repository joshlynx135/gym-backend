from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from domain.limits import ID_MAX_LENGTH, LOGIN_MAX_LENGTH, NAME_MAX_LENGTH


class Base(DeclarativeBase):
    """Parent of all ORM classes. Base.metadata collects every table definition."""


class UserRow(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(ID_MAX_LENGTH), primary_key=True)
    login: Mapped[str] = mapped_column(String(LOGIN_MAX_LENGTH), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (
        UniqueConstraint("login", name="uq_users_login"),
        CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
        CheckConstraint("login = lower(login)", name="ck_users_login_lowercase"),
    )


class MemberRow(Base):
    __tablename__ = "members"

    id: Mapped[str] = mapped_column(String(ID_MAX_LENGTH), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)
    type: Mapped[str] = mapped_column(String(16), nullable=False)
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT", name="fk_members_owner_id_users"),
        nullable=False,
        index=True,
    )

    # The database itself refuses any type other than these two
    __table_args__ = (CheckConstraint("type IN ('BASIC', 'PREMIUM')", name="ck_members_type"),)


class TrainerRow(Base):
    __tablename__ = "trainers"

    id: Mapped[str] = mapped_column(String(ID_MAX_LENGTH), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)


class ClassRow(Base):
    __tablename__ = "classes"

    id: Mapped[str] = mapped_column(String(ID_MAX_LENGTH), primary_key=True)
    name: Mapped[str] = mapped_column(String(NAME_MAX_LENGTH), nullable=False)
    max_capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    trainer_id: Mapped[str | None] = mapped_column(
        ForeignKey("trainers.id", ondelete="RESTRICT", name="fk_classes_trainer_id_trainers"),
        nullable=True,
        index=True,
    )
    trainer: Mapped[TrainerRow | None] = relationship(viewonly=True, lazy="raise")

    __table_args__ = (CheckConstraint("max_capacity > 0", name="ck_classes_max_capacity"),)


class BookingRow(Base):
    __tablename__ = "bookings"

    # Composite primary key: a member can be in a given class at most once
    member_id: Mapped[str] = mapped_column(
        ForeignKey("members.id", ondelete="CASCADE", name="fk_bookings_member_id_members"),
        primary_key=True,
    )
    class_id: Mapped[str] = mapped_column(
        ForeignKey("classes.id", ondelete="CASCADE", name="fk_bookings_class_id_classes"),
        primary_key=True,
        index=True,
    )
