"""Create private real estate dossiers."""
import sqlalchemy as sa

from alembic import op

revision = "d91f4a6b2e10"
# This follows the ROOT OWNER registry migration; release order remains
# linear and `alembic --check-heads` never accepts diverging production heads.
down_revision = "c81f9a2d4e30"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("real_estate_properties", sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False), sa.Column("project_id", sa.Uuid(), sa.ForeignKey("projects.id", ondelete="SET NULL")), sa.Column("name", sa.String(255), nullable=False), sa.Column("property_type", sa.String(24), nullable=False), sa.Column("owner_name", sa.String(255), nullable=False), sa.Column("seller_name", sa.String(255)), sa.Column("location", sa.String(500)), sa.Column("legal_status", sa.String(24), nullable=False), sa.Column("acquisition_date", sa.Date()), sa.Column("acquisition_price", sa.Numeric(18,2)), sa.Column("market_value", sa.Numeric(18,2)), sa.Column("currency_code", sa.String(3), sa.ForeignKey("currencies.code"), nullable=False), sa.Column("area_square_meters", sa.Numeric(14,2)), sa.Column("boundaries", sa.String(2000)), sa.Column("coordinates", sa.String(255)), sa.Column("notes", sa.String(4000)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.CheckConstraint("property_type IN ('LAND','RESIDENCE','COMMERCIAL','OTHER')", name="ck_real_estate_type"), sa.CheckConstraint("legal_status IN ('PENDING','IN_REVIEW','REGISTERED','RESTRICTED')", name="ck_real_estate_legal_status"), sa.CheckConstraint("acquisition_price IS NULL OR acquisition_price >= 0", name="ck_real_estate_acquisition_price"), sa.CheckConstraint("market_value IS NULL OR market_value >= 0", name="ck_real_estate_market_value"), sa.CheckConstraint("area_square_meters IS NULL OR area_square_meters > 0", name="ck_real_estate_area"))
    op.create_index("ix_real_estate_properties_company", "real_estate_properties", ["company_id"])

def downgrade() -> None:
    op.drop_table("real_estate_properties")
