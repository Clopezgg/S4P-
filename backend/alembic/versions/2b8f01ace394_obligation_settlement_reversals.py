"""Record off-ledger corrections while preserving original payment evidence."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "2b8f01ace394"
down_revision = "742fbe13c921"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "obligation_settlement_reversals",
        sa.Column("settlement_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("obligation_settlements.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("reversed_by_user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reason", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(btrim(reason)) >= 3", name="ck_obligation_reversal_reason"),
    )


def downgrade() -> None:
    # Hold the table until DDL completes so a correction cannot race the check.
    op.execute("LOCK TABLE obligation_settlement_reversals IN ACCESS EXCLUSIVE MODE")
    if op.get_bind().scalar(sa.text("SELECT EXISTS (SELECT 1 FROM obligation_settlement_reversals)")):
        raise RuntimeError("Cannot downgrade after obligation payment reversals have been recorded")
    op.drop_table("obligation_settlement_reversals")
