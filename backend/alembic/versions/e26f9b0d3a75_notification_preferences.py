"""Persist private notification consent and reminder preferences."""

import sqlalchemy as sa

from alembic import op

revision = "e26f9b0d3a75"
down_revision = "d15e8a9c2f64"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("task_reminders_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("obligation_reminders_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("reminder_days", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("reminder_days BETWEEN 0 AND 90", name="ck_notification_preferences_days"),
    )


def downgrade() -> None:
    op.drop_table("notification_preferences")
