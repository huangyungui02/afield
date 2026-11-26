"""火车和飞机候选的卡片展示数据。"""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class _Transport(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    recommended: bool = Field(default=False, description="推荐此班次时设为 true。")
    price: float | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False,
        description="已查到的人民币票价，单位为元，只填数字。若为起价，在正文说明。",
    )
    purchase_url: HttpUrl | None = Field(
        default=None, description="飞猪查询结果返回的真实购票链接，未返回时留空。"
    )


class Train(_Transport):
    train_number: str = Field(description="车次，例如 G11。")
    departure_station: str = Field(description="出发车站，例如北京南站。")
    departure_at: datetime = Field(description="出发日期和时间，使用北京时间。")
    arrival_station: str = Field(description="到达车站，例如上海虹桥站。")
    arrival_at: datetime = Field(
        description="查询结果中的到达日期和时间，使用北京时间。"
    )
    seat_class: str | None = Field(default=None, description="查询结果对应的席别。")


class _TransportRoute(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    departure_city: str = Field(description="本段出发地的城市名，例如成都。")
    arrival_city: str = Field(description="本段到达地的城市名，例如重庆。")
    departure_date: date = Field(description="本段的出发日期，使用北京时间。")


class Trains(_TransportRoute):
    options: list[Train] = Field(
        min_length=1,
        max_length=3,
        description="同一方向、同一出发日期的候选车次，优先展示已核实可购买的车次。",
    )


class Flight(_Transport):
    flight_number: str = Field(description="航班号，例如 CA1883。")
    airline: str = Field(description="查询结果中该航班号对应的航司。")
    departure_airport: str = Field(description="出发机场，例如北京首都国际机场。")
    departure_terminal: str | None = Field(default=None, description="出发航站楼。")
    departure_at: datetime = Field(description="起飞日期和时间，使用北京时间。")
    arrival_airport: str = Field(description="到达机场，例如上海浦东国际机场。")
    arrival_terminal: str | None = Field(default=None, description="到达航站楼。")
    arrival_at: datetime = Field(
        description="查询结果中的到达日期和时间，使用北京时间。"
    )
    cabin_class: str | None = Field(default=None, description="查询结果对应的舱等。")


class Flights(_TransportRoute):
    options: list[Flight] = Field(
        min_length=1,
        max_length=3,
        description="同一方向、同一出发日期的候选航班，优先展示已核实可购买的航班。",
    )
