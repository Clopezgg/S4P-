"""Add private non-financial agenda tasks, without rewriting existing records."""

import sqlalchemy as sa

from alembic import op

revision = "ab19f02c6d71"
down_revision = "74dd297eac13"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "personal_tasks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_user_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("context", sa.String(200), nullable=True),
        sa.Column("scope", sa.String(24), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("completed_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("scope IN ('PERSONAL','BUSINESS','THIRD_PARTY')", name="ck_personal_tasks_scope"),
        sa.CheckConstraint("priority IN ('LOW','NORMAL','HIGH')", name="ck_personal_tasks_priority"),
        sa.CheckConstraint("status IN ('OPEN','DONE','ARCHIVED')", name="ck_personal_tasks_status"),
    )
    op.create_index("ix_personal_tasks_owner_user_id", "personal_tasks", ["owner_user_id"])
    op.create_index("ix_personal_tasks_company_id", "personal_tasks", ["company_id"])
    actor = "NULLIF(current_setting('s4p.user_id', true), '')::uuid"
    predicate = f"""owner_user_id = {actor} AND EXISTS (
        SELECT 1 FROM user_roles ur
        JOIN role_permissions rp ON rp.role_id = ur.role_id
        JOIN permissions p ON p.id = rp.permission_id
        WHERE ur.user_id = {actor} AND p.resource = 'core.company' AND p.action = 'read'
        AND (rp.company_scope = 'ANY' OR EXISTS (
            SELECT 1 FROM user_company_access a
            WHERE a.user_id = ur.user_id AND a.company_id = personal_tasks.company_id)))"""
    op.execute("ALTER TABLE personal_tasks ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY private_task_read ON personal_tasks FOR SELECT USING ({predicate})")
    op.execute(f"CREATE POLICY private_task_insert ON personal_tasks FOR INSERT WITH CHECK ({predicate})")
    op.execute(f"CREATE POLICY private_task_update ON personal_tasks FOR UPDATE USING ({predicate}) WITH CHECK ({predicate})")


def downgrade() -> None:
    op.execute("LOCK TABLE personal_tasks IN ACCESS EXCLUSIVE MODE")
    op.execute("SET LOCAL row_security = off")
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM personal_tasks)")):
        raise RuntimeError("Cannot downgrade while private agenda tasks exist")
    op.drop_table("personal_tasks")
