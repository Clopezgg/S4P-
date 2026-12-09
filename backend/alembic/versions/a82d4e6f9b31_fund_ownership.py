"""Identify protected third-party funds without changing ledger balances."""

import sqlalchemy as sa

from alembic import op

revision = "a82d4e6f9b31"
down_revision = "f71c2e4a8b30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "fund_restrictions",
        sa.Column(
            "owner_type", sa.String(16), nullable=False, server_default="OWNED"
        ),
    )
    op.add_column(
        "fund_restrictions", sa.Column("owner_name", sa.String(255), nullable=True)
    )
    op.create_check_constraint(
        "ck_fund_restrictions_owner_type",
        "fund_restrictions",
        "owner_type IN ('OWNED','THIRD_PARTY')",
    )
    op.create_check_constraint(
        "ck_fund_restrictions_third_party_owner",
        "fund_restrictions",
        "owner_type <> 'THIRD_PARTY' OR owner_name IS NOT NULL",
    )
    op.alter_column("fund_restrictions", "owner_type", server_default=None)


def downgrade() -> None:
    op.drop_constraint(
        "ck_fund_restrictions_third_party_owner",
        "fund_restrictions",
        type_="check",
    )
    op.drop_constraint(
        "ck_fund_restrictions_owner_type", "fund_restrictions", type_="check"
    )
    op.drop_column("fund_restrictions", "owner_name")
    op.drop_column("fund_restrictions", "owner_type")
