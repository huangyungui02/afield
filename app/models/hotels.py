"""飞猪住宿详情及推荐工具的输入和输出。"""

from datetime import date, datetime
from typing import Annotated, Self

from pydantic import (
    AliasChoices,
    AnyHttpUrl,
    BaseModel,
    Field,
    StringConstraints,
    ValidationError,
    ValidatorFunctionWrapHandler,
    field_validator,
    model_validator,
)


class HotelDetails(BaseModel):
    hotel_id: str = Field(min_length=1, validation_alias="shId")
    name: str = Field(min_length=1)
    address: str | None = None
    image_url: AnyHttpUrl | None = Field(default=None, validation_alias="mainPic")
    purchase_url: AnyHttpUrl | None = Field(default=None, validation_alias="detailUrl")
    price: str | None = None
    rating: Annotated[float, Field(gt=0, le=5)] | None = Field(
        default=None, validation_alias=AliasChoices("rate", "score")
    )
    longitude: Annotated[float, Field(ge=-180, le=180)] | None = None
    latitude: Annotated[float, Field(ge=-90, le=90)] | None = None

    @field_validator(
        "image_url", "purchase_url", "rating", "longitude", "latitude", mode="wrap"
    )
    @classmethod
    def optional_field(cls, value: object, handler: ValidatorFunctionWrapHandler):
        try:
            return handler(value)
        except ValidationError:
            return None


class HotelRecommendation(BaseModel):
    hotel_id: str = Field(min_length=1, description="飞猪 search-hotel 返回的原始 shId")
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=36)
    ] = Field(description="一句话说清最贴合用户需求的亮点，尽量在 24 字以内。")


class HotelCard(BaseModel):
    snapshot_id: str
    name: str
    reason: str
    image_url: AnyHttpUrl | None
    purchase_url: AnyHttpUrl | None
    price: str | None
    rating: float | None


class HotelStay(BaseModel):
    destination: str = Field(min_length=1)
    check_in: date
    check_out: date

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if self.check_out <= self.check_in:
            raise ValueError("退房日期须晚于入住日期")
        return self


class HotelCards(HotelStay):
    options: list[HotelCard]


class SavedHotel(HotelDetails):
    stay: HotelStay | None
    fetched_at: datetime
