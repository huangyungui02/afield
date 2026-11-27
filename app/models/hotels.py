"""飞猪住宿详情及推荐工具的输入和输出。"""

from pydantic import (
    AnyHttpUrl,
    BaseModel,
    Field,
    ValidationError,
    ValidatorFunctionWrapHandler,
    field_validator,
)


class HotelDetails(BaseModel):
    hotel_id: str = Field(min_length=1, validation_alias="shId")
    name: str = Field(min_length=1)
    address: str | None = None
    image_url: AnyHttpUrl | None = Field(default=None, validation_alias="mainPic")
    purchase_url: AnyHttpUrl | None = Field(default=None, validation_alias="detailUrl")
    price: str | None = None

    @field_validator("image_url", "purchase_url", mode="wrap")
    @classmethod
    def optional_url(
        cls, value: object, handler: ValidatorFunctionWrapHandler
    ) -> AnyHttpUrl | None:
        try:
            return handler(value)
        except ValidationError:
            return None


class HotelRecommendation(BaseModel):
    hotel_id: str = Field(min_length=1, description="飞猪 search-hotel 返回的原始 shId")
    reason: str = Field(min_length=1, description="简述为什么这家住宿适合本次旅行")


class HotelCard(BaseModel):
    hotel_id: str
    name: str
    description: str
    address: str | None
    image_url: AnyHttpUrl | None
    purchase_url: AnyHttpUrl | None
    price: str | None
