"""Persist Root Owner module visibility registry."""

import sqlalchemy as sa

from alembic import op

revision = "c81f9a2d4e30"
down_revision = "ab19f02c6d71"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "module_configurations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Uuid(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("module_key", sa.String(64), nullable=False),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("is_visible", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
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
        sa.UniqueConstraint(
            "company_id", "module_key", name="uq_module_configurations_company_key"
        ),
    )
    op.create_index("ix_module_configurations_company_id", "module_configurations", ["company_id"])
    op.create_index("ix_module_configurations_module_key", "module_configurations", ["module_key"])


def downgrade() -> None:
    op.drop_table("module_configurations")
