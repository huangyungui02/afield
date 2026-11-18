"""高德地点详情的数据校验。"""

from pydantic import BaseModel, Field, field_validator


class PlaceDetails(BaseModel):
    """高德详情的入库边界；扩展字段保留在原始快照中。"""

    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    address: str | None = None
    city: str | None = None
    type: str | None = None
    location: str | None = None

    @field_validator("address", "city", "type", "location", mode="before")
    @classmethod
    def empty_to_none(cls, value):
        return None if value == "" or value == [] else value
