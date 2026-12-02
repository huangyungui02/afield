"""飞猪景点工具的输入、卡片和详情。"""

from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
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


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
OptionalText = Annotated[Text | None, WrapValidator(_optional_field)]
OptionalUrl = Annotated[HttpUrl | None, WrapValidator(_optional_field)]


class PoiRecommendation(BaseModel):
    item_id: str = Field(min_length=1, description="call_flyai 返回的完整 item_id")
    reason: Text = Field(description="用一两句话说明能体验什么，以及为什么适合这次旅行")


class PoiSummary(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    item_id: str
    name: Text
    image_url: OptionalUrl = Field(default=None, validation_alias="mainPic")


class PoiCard(PoiSummary):
    reason: Text
    list_rank: OptionalText = Field(default=None, validation_alias="listRank")


class PoiTicket(BaseModel):
    name: OptionalText = Field(default=None, validation_alias="ticketName")
    price: OptionalText = None
    price_date: OptionalText = Field(default=None, validation_alias="priceDate")


class PoiDetail(PoiSummary):
    category: OptionalText = None
    address: OptionalText = None
    longitude: Annotated[
        float | None, Field(ge=-180, le=180), WrapValidator(_optional_field)
    ] = None
    latitude: Annotated[
        float | None, Field(ge=-90, le=90), WrapValidator(_optional_field)
    ] = None
    description: OptionalText = None
    booking_url: OptionalUrl = Field(default=None, validation_alias="jumpUrl")
    ticket: Annotated[PoiTicket | None, WrapValidator(_optional_field)] = Field(
        default=None, validation_alias="ticketInfo"
    )
    fetched_at: datetime
