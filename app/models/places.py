"""地点详情与景点推荐卡片。"""

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class PlaceRecommendation(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    name: str = Field(description="景点名称，有歧义时注明所在地区")
    image_url: HttpUrl | None = Field(
        default=None, description="查询结果中与该景点对应的封面图片，无可靠图片时留空"
    )
    reason: str = Field(description="用一两句话说明能体验什么，以及为什么适合这次旅行")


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
