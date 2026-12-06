"""Link a settled installment to its unique ledger posting and voucher."""

import sqlalchemy as sa

from alembic import op

revision = "74dd297eac13"
down_revision = "43ed97c6af10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("obligation_settlements", sa.Column("accounting_document_id", sa.Uuid(), nullable=True))
    op.create_foreign_key("fk_obligation_settlement_document", "obligation_settlements",
                          "accounting_documents", ["accounting_document_id"], ["id"], ondelete="RESTRICT")
    op.create_unique_constraint("uq_obligation_settlement_document", "obligation_settlements",
                                ["accounting_document_id"])


def downgrade() -> None:
    op.execute("LOCK TABLE obligation_settlements IN ACCESS EXCLUSIVE MODE")
    # Fail closed with a restricted migration role instead of overlooking a hidden receipt.
    op.execute("SET LOCAL row_security = off")
    if op.get_bind().scalar(sa.text("SELECT EXISTS(SELECT 1 FROM obligation_settlements "
                                    "WHERE accounting_document_id IS NOT NULL)")):
        raise RuntimeError("Cannot downgrade after an obligation payment has been posted")
    op.drop_column("obligation_settlements", "accounting_document_id")
