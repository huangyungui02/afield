"""火车和航班展示工具使用的类型。"""

from datetime import date
from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

TransportKind = Literal["train", "flight"]


class TransportOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    option_id: str = Field(min_length=1, description="call_flyai 返回的完整 option_id")


class Segment(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    number: str = Field(validation_alias="marketingTransportNo")
    departure_station: str = Field(validation_alias="depStationName")
    arrival_station: str = Field(validation_alias="arrStationName")
    departure_at: str = Field(validation_alias="depDateTime")
    arrival_at: str = Field(validation_alias="arrDateTime")


class TrainSegment(Segment):
    seat_class: str | None = Field(None, validation_alias="seatClassName")


class FlightSegment(Segment):
    carrier: str | None = Field(None, validation_alias="marketingTransportName")
    departure_terminal: str | None = Field(None, validation_alias="depTerm")
    arrival_terminal: str | None = Field(None, validation_alias="arrTerm")


class TrainJourney(BaseModel):
    segments: list[TrainSegment]


class FlightJourney(BaseModel):
    segments: list[FlightSegment]


class Ticket(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    option_id: str
    price: str | int | float | None = Field(None, validation_alias="adultPrice")
    purchase_url: str | None = Field(None, validation_alias="jumpUrl")


class TrainTicket(Ticket):
    journeys: list[TrainJourney]


class FlightTicket(Ticket):
    journeys: list[FlightJourney]
    price: str | int | float | None = Field(
        None, validation_alias=AliasChoices("ticketPrice", "adultPrice")
    )

    @model_validator(mode="before")
    @classmethod
    def use_adult_price_if_null(cls, data: object) -> object:
        if (
            isinstance(data, dict)
            and "ticketPrice" in data
            and data["ticketPrice"] is None
        ):
            return {key: value for key, value in data.items() if key != "ticketPrice"}
        return data


class _TransportCard(BaseModel):
    departure_city: str
    arrival_city: str
    departure_date: date


class TrainCard(_TransportCard):
    """一组火车候选方案。"""

    options: list[TrainTicket]


class FlightCard(_TransportCard):
    """一组航班候选方案。"""

    options: list[FlightTicket]
