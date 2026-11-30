"""火车和航班展示工具使用的类型。"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class TransportRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    item_id: str = Field(min_length=1, description="call_flyai 返回的完整 item_id")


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


class _TransportItem(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    item_id: str
    price: str | None = None
    purchase_url: str | None = None


class TrainItem(_TransportItem):
    journeys: list[TrainJourney]


class FlightItem(_TransportItem):
    journeys: list[FlightJourney]


class _TransportCard(BaseModel):
    departure_city: str
    arrival_city: str
    departure_date: date


class TrainCard(_TransportCard):
    """一组火车候选方案。"""

    recommendations: list[TrainItem]


class FlightCard(_TransportCard):
    """一组航班候选方案。"""

    recommendations: list[FlightItem]
