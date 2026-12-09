"""Complete private task editing, notes, categories and recurrence."""

import sqlalchemy as sa

from alembic import op

revision = "d15e8a9c2f64"
down_revision = "c04f6a8b1d53"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("personal_tasks", sa.Column("category", sa.String(80)))
    op.add_column("personal_tasks", sa.Column("notes", sa.Text()))
    op.add_column(
        "personal_tasks",
        sa.Column("recurrence", sa.String(16), nullable=False, server_default="NONE"),
    )
    op.add_column("personal_tasks", sa.Column("generated_from_task_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_personal_tasks_generated_from", "personal_tasks", "personal_tasks",
        ["generated_from_task_id"], ["id"], ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_personal_tasks_generated_from", "personal_tasks", ["generated_from_task_id"]
    )
    op.create_check_constraint(
        "ck_personal_tasks_recurrence", "personal_tasks",
        "recurrence IN ('NONE','DAILY','WEEKLY','MONTHLY','YEARLY')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_personal_tasks_recurrence", "personal_tasks", type_="check")
    op.drop_constraint("uq_personal_tasks_generated_from", "personal_tasks", type_="unique")
    op.drop_constraint("fk_personal_tasks_generated_from", "personal_tasks", type_="foreignkey")
    op.drop_column("personal_tasks", "generated_from_task_id")
    op.drop_column("personal_tasks", "recurrence")
    op.drop_column("personal_tasks", "notes")
    op.drop_column("personal_tasks", "category")
