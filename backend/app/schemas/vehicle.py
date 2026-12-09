import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import Field

from app.schemas.base import CamelModel


class VehicleProfileCreate(CamelModel):
    company_id: uuid.UUID
    equipment_id: uuid.UUID
    make: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=120)
    model_year: int = Field(ge=1886, le=9999)
    vin: str | None = None
    owner_name: str | None = None
    commercial_value: Decimal | None = Field(default=None, ge=0)
    currency_code: str = Field(min_length=3, max_length=3)
    insurance_notes: str | None = None


class VehicleProfileResponse(VehicleProfileCreate):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
