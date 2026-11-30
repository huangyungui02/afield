"""飞猪住宿详情及推荐工具的输入和输出。"""

from datetime import date, datetime
from typing import Annotated

from pydantic import (
    AliasChoices,
    AnyHttpUrl,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    ValidatorFunctionWrapHandler,
    WrapValidator,
)


def _optional_field(value: object, handler: ValidatorFunctionWrapHandler):
    try:
        return handler(value)
    except ValidationError:
        return None


OptionalUrl = Annotated[AnyHttpUrl | None, WrapValidator(_optional_field)]


class HotelSummary(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    name: str
    image_url: OptionalUrl = Field(default=None, validation_alias="mainPic")
    purchase_url: OptionalUrl = Field(default=None, validation_alias="detailUrl")
    price: str | None = None
    rating: Annotated[
        float | None, Field(gt=0, le=5), WrapValidator(_optional_field)
    ] = Field(default=None, validation_alias=AliasChoices("rate", "score"))


class HotelRecommendation(BaseModel):
    option_id: str = Field(min_length=1, description="call_flyai 返回的完整 option_id")
    reason: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=36)
    ] = Field(description="一句话说清最贴合用户需求的亮点，尽量在 24 字以内。")


class HotelCard(HotelSummary):
    snapshot_id: str
    reason: str


class HotelCards(BaseModel):
    destination: str
    check_in: date
    check_out: date
    options: list[HotelCard]


class SavedHotel(HotelSummary):
    hotel_id: str = Field(validation_alias="shId")
    address: str | None = None
    longitude: Annotated[
        float | None, Field(ge=-180, le=180), WrapValidator(_optional_field)
    ] = None
    latitude: Annotated[
        float | None, Field(ge=-90, le=90), WrapValidator(_optional_field)
    ] = None
    fetched_at: datetime
