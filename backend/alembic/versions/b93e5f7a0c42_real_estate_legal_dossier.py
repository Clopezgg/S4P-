"""Complete non-financial legal references for real-estate dossiers."""

import sqlalchemy as sa

from alembic import op

revision = "b93e5f7a0c42"
down_revision = "a82d4e6f9b31"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "real_estate_properties",
        sa.Column("ina_document_reference", sa.String(255), nullable=True),
    )
    op.add_column(
        "real_estate_properties",
        sa.Column("full_domain_status", sa.String(255), nullable=True),
    )
    op.add_column(
        "real_estate_properties",
        sa.Column("deed_reference", sa.String(255), nullable=True),
    )
    op.add_column(
        "real_estate_properties",
        sa.Column("tax_identifier", sa.String(120), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("real_estate_properties", "tax_identifier")
    op.drop_column("real_estate_properties", "deed_reference")
    op.drop_column("real_estate_properties", "full_domain_status")
    op.drop_column("real_estate_properties", "ina_document_reference")
