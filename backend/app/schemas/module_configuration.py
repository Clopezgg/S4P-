import uuid

from pydantic import Field

from app.schemas.base import CamelModel


class ModuleConfigurationUpdate(CamelModel):
    label: str = Field(min_length=1, max_length=120)
    is_visible: bool
    display_order: int = Field(ge=0, le=10000)


class ModuleConfigurationResponse(ModuleConfigurationUpdate):
    id: uuid.UUID
    company_id: uuid.UUID
    module_key: str
