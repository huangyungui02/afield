"""每日行程逐日保存、确认前置检查及删除；全部使用离线数据。"""

import pytest
from pydantic import ValidationError
from test_arrangements import ITINERARY

from app.models.arrangements import TravelArrangements
from app.models.itineraries import DayItinerary

DAY = {
    "date": "2026-12-04",
    "title": "抵达杭州，西湖散步",
    "items": [
        {
            "start_time": "09:30",
            "end_time": "12:00",
            "title": "西湖散步",
            "description": "打车约30分钟，预留休息时间。",
        },
        {"start_time": "12:00", "title": "午餐", "description": "按当天情况选择餐厅。"},
    ],
    "notes": "开放信息尚需核实。",
}


def test_empty_itinerary_is_rejected():
    with pytest.raises(ValidationError):
        DayItinerary.model_validate({**DAY, "items": []})
    with pytest.raises(ValidationError):
        DayItinerary.model_validate({**DAY, "title": "  "})


@pytest.mark.parametrize("field", ["start_time", "end_time"])
def test_invalid_item_time_is_rejected(field):
    item = {**DAY["items"][0], field: "25:00"}
    with pytest.raises(ValidationError):
        DayItinerary.model_validate({**DAY, "items": [item]})


def test_optional_end_time():
    day = DayItinerary.model_validate(DAY)
    assert day.items[0].start_time.isoformat() == "09:30:00"
    assert day.items[0].end_time.isoformat() == "12:00:00"
    assert day.items[1].end_time is None


@pytest.mark.anyio
async def test_daily_save_and_delete(tmp_path, store_factory):
    store = await store_factory(tmp_path / "itineraries")
    day = DayItinerary.model_validate(DAY)
    with pytest.raises(ValueError, match="先确认"):
        await store.itineraries.save("chat", day, "day-first")
    plan = TravelArrangements.model_validate(ITINERARY)
    await store.arrangements.present("chat", plan, "proposal-first")
    with pytest.raises(ValueError, match="先确认"):
        await store.itineraries.save("chat", day, "day-first")
    await store.arrangements.confirm("chat")
    await store.itineraries.save("chat", day, "day-first")
    second = day.model_copy(update={"date": day.date.replace(day=5), "title": "第二天"})
    await store.itineraries.save("chat", second, "day-second")
    updated = day.model_copy(update={"title": "下午改为休息"})
    await store.itineraries.save("chat", updated, "day-update")
    reopened = await store_factory(tmp_path / "itineraries")
    saved = await reopened.itineraries.list("chat")
    assert [d.title for d in saved] == ["下午改为休息", "第二天"]
    assert saved[0].id == "day-update"
    assert await store.itineraries.list("other") == []
    with pytest.raises(ValueError, match="日期"):
        await store.itineraries.save(
            "chat", day.model_copy(update={"date": day.date.replace(day=7)}), "outside"
        )
    await store.arrangements.present("chat", plan, "proposal-new")
    with pytest.raises(ValueError, match="先确认"):
        await store.itineraries.save("chat", day, "pending")
    await store.arrangements.confirm("chat")
    assert (await store.itineraries.list("chat"))[0].title == "下午改为休息"
    await store.itineraries.save("chat", day, "refreshed")
    await store.delete_conversation("chat")
    assert await store.itineraries.list("chat") == []
