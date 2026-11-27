"""每日行程逐日保存、更新和删除；全部使用离线数据。"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.agents.tools import save_day_itinerary
from app.models.itineraries import DayItinerary, SavedDayItinerary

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

MAP_DAY = {
    **DAY,
    "items": [
        {**DAY["items"][0], "map_stop": {"amap_place_id": "lake"}},
        DAY["items"][1],
        {
            "start_time": "13:30",
            "title": "逛植物园",
            "description": "在园内散步。",
            "map_stop": {"amap_place_id": "garden"},
        },
        {
            "start_time": "16:00",
            "title": "取寄存行李",
            "description": "等确认寄存地点。",
            "map_stop": {"amap_place_id": "luggage"},
        },
        {
            "start_time": "17:30",
            "title": "傍晚再去湖边",
            "description": "留时间看日落。",
            "map_stop": {"amap_place_id": "lake"},
        },
    ],
}

MAP_PLACES = [
    {"id": "lake", "name": "西湖", "longitude": 120.144, "latitude": 30.244},
    {"id": "garden", "name": "杭州植物园", "longitude": 120.126, "latitude": 30.254},
    {"id": "luggage", "name": "行李寄存点"},
]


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


def test_legacy_saved_itinerary_has_no_map():
    saved = SavedDayItinerary.model_validate({**DAY, "id": "legacy-day"})
    assert not saved.card().has_map
    assert all(item.map_stop is None for item in saved.items)


@pytest.mark.anyio
async def test_daily_save_and_delete(tmp_path, store_factory):
    store = await store_factory(tmp_path / "itineraries")
    day = DayItinerary.model_validate(DAY)
    await store.itineraries.save("chat", day, "day-first")
    second = day.model_copy(update={"date": day.date.replace(day=5), "title": "第二天"})
    await store.itineraries.save("chat", second, "day-second")
    updated = day.model_copy(update={"title": "下午改为休息"})
    await store.itineraries.save("chat", updated, "day-update")
    reopened = await store_factory(tmp_path / "itineraries")
    saved = await reopened.itineraries.list("chat")
    assert [d.title for d in saved] == ["下午改为休息", "第二天"]
    assert saved[0].id == "day-update"
    assert not saved[0].card().has_map
    assert await store.itineraries.list("other") == []
    await store.delete_conversation("chat")
    assert await store.itineraries.list("chat") == []


def test_itinerary_map_uses_saved_version_and_conversation_places(app_factory):
    backend = app_factory()
    with TestClient(backend) as client:
        conversation = client.post("/api/conversations").json()["id"]
        store = backend.state.store
        client.portal.call(store.places.save, conversation, MAP_PLACES[0], {})
        client.portal.call(store.places.save, "different-chat", MAP_PLACES[1], {})
        client.portal.call(store.places.save, conversation, MAP_PLACES[2], {})

        context = SimpleNamespace(
            conversation_id=conversation, deps=store, tool_call_id="with-map"
        )
        card = client.portal.call(
            save_day_itinerary, context, DayItinerary.model_validate(MAP_DAY)
        )
        assert card.has_map
        detail = client.get(f"/api/conversations/{conversation}").json()
        assert detail["itineraries"][0]["has_map"]
        assert "map_places" not in detail["itineraries"][0]

        path = f"/api/conversations/{conversation}/itineraries/{MAP_DAY['date']}/map"
        response = client.get(path, params={"itinerary_id": "with-map"})
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        stops = response.json()["stops"]
        assert [stop["item_index"] for stop in stops] == [0, 2, 3, 4]
        assert [stop["place"] for stop in stops] == [
            MAP_PLACES[0],
            None,
            None,
            MAP_PLACES[0],
        ]
        assert client.get(path, headers={"Authorization": ""}).status_code == 401

        context.tool_call_id = "text-only"
        card = client.portal.call(
            save_day_itinerary, context, DayItinerary.model_validate(DAY)
        )
        assert not card.has_map
        assert client.get(path, params={"itinerary_id": "with-map"}).status_code == 409
