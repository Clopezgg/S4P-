import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class RealEstateProperty(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private property dossier; it does not create accounting postings."""

    __tablename__ = "real_estate_properties"
    __table_args__ = (
        CheckConstraint("property_type IN ('LAND','RESIDENCE','COMMERCIAL','OTHER')", name="ck_real_estate_type"),
        CheckConstraint("legal_status IN ('PENDING','IN_REVIEW','REGISTERED','RESTRICTED')", name="ck_real_estate_legal_status"),
        CheckConstraint("acquisition_price IS NULL OR acquisition_price >= 0", name="ck_real_estate_acquisition_price"),
        CheckConstraint("market_value IS NULL OR market_value >= 0", name="ck_real_estate_market_value"),
        CheckConstraint("area_square_meters IS NULL OR area_square_meters > 0", name="ck_real_estate_area"),
    )

    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False)
    project_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    property_type: Mapped[str] = mapped_column(String(24), nullable=False, default="LAND")
    owner_name: Mapped[str] = mapped_column(String(255), nullable=False)
    seller_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    location: Mapped[str | None] = mapped_column(String(500), nullable=True)
    legal_status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING")
    acquisition_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    acquisition_price: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    market_value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"), nullable=False)
    area_square_meters: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    boundaries: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    coordinates: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ina_document_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    full_domain_status: Mapped[str | None] = mapped_column(String(255), nullable=True)
    deed_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tax_identifier: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(4000), nullable=True)
