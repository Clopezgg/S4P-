import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from app.schemas.base import CamelModel


class RealEstatePropertyCreate(CamelModel):
    company_id: uuid.UUID
    project_id: uuid.UUID | None = None
    name: str = Field(min_length=1, max_length=255)
    property_type: str = "LAND"
    owner_name: str = Field(min_length=1, max_length=255)
    seller_name: str | None = None
    location: str | None = None
    legal_status: str = "PENDING"
    acquisition_date: date | None = None
    acquisition_price: Decimal | None = None
    market_value: Decimal | None = None
    currency_code: str = Field(min_length=3, max_length=3)
    area_square_meters: Decimal | None = None
    boundaries: str | None = None
    coordinates: str | None = None
    ina_document_reference: str | None = Field(default=None, max_length=255)
    full_domain_status: str | None = Field(default=None, max_length=255)
    deed_reference: str | None = Field(default=None, max_length=255)
    tax_identifier: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class RealEstatePropertyUpdate(RealEstatePropertyCreate):
    company_id: uuid.UUID | None = None


class RealEstatePropertyResponse(RealEstatePropertyCreate):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
