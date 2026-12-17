"""add users and member owners

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-17 19:42:16.393728

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("login", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("login", name="uq_users_login"),
        sa.CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
        sa.CheckConstraint("login = lower(login)", name="ck_users_login_lowercase"),
    )

    op.add_column("members", sa.Column("owner_id", sa.String(length=32), nullable=True))
    op.execute(
        "INSERT INTO users (id, login, password_hash, role) "
        "SELECT 'u-legacy', 'legacy', NULL, 'USER' WHERE EXISTS (SELECT 1 FROM members)"
    )
    op.execute("UPDATE members SET owner_id = 'u-legacy' WHERE owner_id IS NULL")
    op.alter_column("members", "owner_id", existing_type=sa.String(length=32), nullable=False)

    op.create_foreign_key(
        "fk_members_owner_id_users", "members", "users", ["owner_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("ix_members_owner_id", "members", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_members_owner_id", table_name="members")
    op.drop_constraint("fk_members_owner_id_users", "members", type_="foreignkey")
    op.drop_column("members", "owner_id")
    op.drop_table("users")