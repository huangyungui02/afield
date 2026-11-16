"""按日期组织的每日行程。"""

from datetime import date, time

from pydantic import BaseModel, ConfigDict, Field


class ItineraryItem(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    start_time: time = Field(description="当天建议开始时间，使用北京时间，例如 09:30。")
    end_time: time | None = Field(
        default=None, description="当天建议结束时间，例如 12:00；不确定时留空。"
    )
    title: str
    description: str = Field(
        description="活动、路线、交通耗时和必要缓冲，可用 Markdown 附信息来源。"
    )


class DayItinerary(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, str_min_length=1)

    date: date
    title: str
    items: list[ItineraryItem] = Field(min_length=1)
    notes: str | None = Field(default=None, description="当天整体提醒，支持 Markdown。")


class SavedDayItinerary(DayItinerary):
    id: str
