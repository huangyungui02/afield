"""按日期组织的每日行程。"""

import datetime
from datetime import time

from pydantic import BaseModel, ConfigDict, Field


class MapStop(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    amap_place_id: str = Field(description="高德地点详情返回的原始 POI ID")
    name: str = Field(description="高德地点详情返回的名称")
    longitude: float = Field(ge=-180, le=180, description="高德 GCJ-02 经度")
    latitude: float = Field(ge=-90, le=90, description="高德 GCJ-02 纬度")


class ItineraryItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    start_time: time = Field(description="当天建议开始时间，使用北京时间，例如 09:30。")
    end_time: time | None = Field(
        default=None, description="当天建议结束时间，例如 12:00；不确定时留空。"
    )
    title: str = Field(
        description="简短的活动或节点名称，可标明固定时间、建议安排或可选活动。"
    )
    description: str = Field(
        description="活动、路线、交通耗时和必要缓冲，可用 Markdown 附信息来源。"
    )
    map_stop: MapStop | None = Field(
        default=None,
        description="地图助手核实的完整点位；没有具体到访安排或坐标待核实时留空。",
    )


class DayItinerary(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    date: datetime.date = Field(description="当天行程对应的具体日期（YYYY-MM-DD）。")
    title: str = Field(description="当天行程的简短主题标题。")
    items: list[ItineraryItem] = Field(
        min_length=1, description="按时间顺序排列的当天完整安排。"
    )
    notes: str | None = Field(default=None, description="当天整体提醒，支持 Markdown。")


class DayItineraryCard(DayItinerary):
    id: str
    has_map: bool = False


class SavedDayItinerary(DayItinerary):
    id: str

    def card(self) -> DayItineraryCard:
        return DayItineraryCard(
            **self.model_dump(),
            has_map=any(item.map_stop is not None for item in self.items),
        )


class ItineraryMapStop(BaseModel):
    item_index: int
    title: str
    start_time: time
    place: MapStop


class ItineraryMap(BaseModel):
    stops: list[ItineraryMapStop]
    jsapi_key: str
