"""Add vehicle dossiers linked to equipment maintenance."""
import sqlalchemy as sa

from alembic import op

revision = "e60b1d3f7a20"
down_revision = "d91f4a6b2e10"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.create_table("vehicle_profiles", sa.Column("id", sa.Uuid(), primary_key=True), sa.Column("company_id", sa.Uuid(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False), sa.Column("equipment_id", sa.Uuid(), sa.ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False), sa.Column("make", sa.String(80), nullable=False), sa.Column("model", sa.String(120), nullable=False), sa.Column("model_year", sa.Integer(), nullable=False), sa.Column("vin", sa.String(64)), sa.Column("owner_name", sa.String(255)), sa.Column("commercial_value", sa.Numeric(18,2)), sa.Column("currency_code", sa.String(3), sa.ForeignKey("currencies.code"), nullable=False), sa.Column("insurance_notes", sa.String(1000)), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), sa.UniqueConstraint("equipment_id", name="uq_vehicle_profiles_equipment"), sa.UniqueConstraint("vin", name="uq_vehicle_profiles_vin"), sa.CheckConstraint("model_year >= 1886", name="ck_vehicle_profiles_model_year"), sa.CheckConstraint("commercial_value IS NULL OR commercial_value >= 0", name="ck_vehicle_profiles_value"))

def downgrade() -> None:
    op.drop_table("vehicle_profiles")
