"""飞猪旅行商品卡片。"""

from pydantic import BaseModel

from app.models.pois import OptionalUrl, Text


class ProductItem(BaseModel):
    item_id: str
    title: Text
    price: str | None = None
    image_url: OptionalUrl = None
    purchase_url: OptionalUrl = None


class ProductCard(BaseModel):
    category: Text
    recommendations: list[ProductItem]
