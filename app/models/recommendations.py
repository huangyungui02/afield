"""Recommendation cards and adoption state returned by the API."""

from typing import Literal

from pydantic import BaseModel

from app.models.hotels import HotelCard
from app.models.products import ProductCard
from app.models.transport import FlightCard, TrainCard

type Card = TrainCard | FlightCard | HotelCard | ProductCard
type Kind = Literal["train", "flight", "hotel", "product"]


class Adoption(BaseModel):
    adopted: bool


class AdoptionState(BaseModel):
    adopted_item_ids: list[str]


class CartGroup(AdoptionState):
    tool_call_id: str
    kind: Literal["train", "flight", "hotel"]
    card: TrainCard | FlightCard | HotelCard


class ProductCartGroup(BaseModel):
    tool_call_id: str
    kind: Literal["product"]
    card: ProductCard


class Cart(BaseModel):
    transport: list[CartGroup]
    lodging: list[CartGroup]
    other: list[ProductCartGroup]
