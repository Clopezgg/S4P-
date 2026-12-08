import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class VehicleProfile(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Vehicle dossier attached to existing Equipment/Maintenance records."""
    __tablename__ = "vehicle_profiles"
    __table_args__ = (
        UniqueConstraint("equipment_id", name="uq_vehicle_profiles_equipment"),
        UniqueConstraint("vin", name="uq_vehicle_profiles_vin"),
        CheckConstraint("model_year >= 1886", name="ck_vehicle_profiles_model_year"),
        CheckConstraint("commercial_value IS NULL OR commercial_value >= 0", name="ck_vehicle_profiles_value"),
    )
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    equipment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False)
    make: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    model_year: Mapped[int] = mapped_column(nullable=False)
    vin: Mapped[str | None] = mapped_column(String(64), nullable=True)
    owner_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    commercial_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"), nullable=False)
    insurance_notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)
