"""Add hashed ROOT OWNER PIN and expiring per-session authorization."""

import sqlalchemy as sa

from alembic import op

revision = "c04f6a8b1d53"
down_revision = "b93e5f7a0c42"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("root_pin_hash", sa.String(255)))
    op.add_column(
        "users",
        sa.Column(
            "root_pin_failed_attempts", sa.Integer(), nullable=False, server_default="0"
        ),
    )
    op.add_column("users", sa.Column("root_pin_locked_until", sa.DateTime(timezone=True)))
    op.add_column("sessions", sa.Column("root_authorized_until", sa.DateTime(timezone=True)))
    op.create_table(
        "root_security_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("sessions.id", ondelete="SET NULL"),
        ),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("detail", sa.String(500)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_root_security_events_user", "root_security_events", ["user_id"])


def downgrade() -> None:
    op.drop_table("root_security_events")
    op.drop_column("sessions", "root_authorized_until")
    op.drop_column("users", "root_pin_locked_until")
    op.drop_column("users", "root_pin_failed_attempts")
    op.drop_column("users", "root_pin_hash")
