"""Link private tasks to authorized operational dossiers."""
import sqlalchemy as sa

from alembic import op

revision = "f71c2e4a8b30"
down_revision = "e60b1d3f7a20"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("personal_tasks", sa.Column("linked_entity_type", sa.String(32)))
    op.add_column("personal_tasks", sa.Column("linked_entity_id", sa.Uuid()))
    op.create_check_constraint("ck_personal_tasks_link_pair", "personal_tasks", "(linked_entity_type IS NULL) = (linked_entity_id IS NULL)")
    op.create_check_constraint("ck_personal_tasks_link_type", "personal_tasks", "linked_entity_type IS NULL OR linked_entity_type IN ('PROJECT','PROPERTY','VEHICLE','CONTRACTOR')")
    op.create_index("ix_personal_tasks_link", "personal_tasks", ["linked_entity_type", "linked_entity_id"])

def downgrade() -> None:
    op.drop_index("ix_personal_tasks_link", table_name="personal_tasks")
    op.drop_constraint("ck_personal_tasks_link_type", "personal_tasks", type_="check")
    op.drop_constraint("ck_personal_tasks_link_pair", "personal_tasks", type_="check")
    op.drop_column("personal_tasks", "linked_entity_id")
    op.drop_column("personal_tasks", "linked_entity_type")
