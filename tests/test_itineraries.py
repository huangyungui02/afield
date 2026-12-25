"""每日行程逐日保存、更新和删除；全部使用离线数据。"""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pydantic_ai import ModelRetry

from app.agents.tools import TravelTools
from app.db.travel import TravelRun
from app.models.itineraries import DayItinerary
from app.models.preferences import Preferences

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
        {
            "start_time": "12:00",
            "end_time": "13:00",
            "title": "午餐",
            "description": "按当天情况选择餐厅。",
        },
    ],
    "notes": "开放信息尚需核实。",
}

LAKE = {
    "amap_place_id": "lake",
    "name": "西湖",
    "longitude": 120.144,
    "latitude": 30.244,
}
GARDEN = {
    "amap_place_id": "garden",
    "name": "杭州植物园",
    "longitude": 120.126,
    "latitude": 30.254,
}
AMAP_POIS = [
    {"id": "lake", "name": "西湖", "location": "120.144,30.244"},
    {"id": "garden", "name": "杭州植物园", "location": "120.126,30.254"},
]

MAP_DAY = {
    **DAY,
    "items": [
        {**DAY["items"][0], "amap_place_id": "lake"},
        DAY["items"][1],
        {
            "start_time": "13:30",
            "end_time": "15:30",
            "title": "逛植物园",
            "description": "在园内散步。",
            "amap_place_id": "garden",
        },
        {
            "start_time": "16:00",
            "end_time": "17:00",
            "title": "取寄存行李",
            "description": "等确认寄存地点。",
        },
        {
            "start_time": "17:30",
            "end_time": "18:30",
            "title": "傍晚再去湖边",
            "description": "留时间看日落。",
            "amap_place_id": "lake",
        },
    ],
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


@pytest.mark.parametrize("field", ["start_time", "end_time"])
def test_new_itinerary_requires_both_times(field):
    item = DAY["items"][0].copy()
    del item[field]
    with pytest.raises(ValidationError, match=field):
        DayItinerary.model_validate({**DAY, "items": [item]})
    with pytest.raises(ValidationError, match=field):
        DayItinerary.model_validate({**DAY, "items": [{**item, field: None}]})


@pytest.mark.anyio
async def test_daily_save_and_delete(tmp_path, store_factory, create_travel):
    store = await store_factory(tmp_path / "itineraries")
    trip = await create_travel(store)
    day = DayItinerary.model_validate(DAY)
    await store.itineraries.save(trip.id, day, "day-first")
    second = day.model_copy(update={"date": day.date.replace(day=5), "title": "第二天"})
    await store.itineraries.save(trip.id, second, "day-second")
    updated = day.model_copy(update={"title": "下午改为休息"})
    await store.itineraries.save(trip.id, updated, "day-update")
    reopened = await store_factory(tmp_path / "itineraries")
    saved = await reopened.itineraries.list(trip.id)
    assert [d.title for d in saved] == ["下午改为休息", "第二天"]
    assert saved[0].id == "day-update"
    assert await store.itineraries.list("other") == []
    await store.delete_conversation(trip.id)
    assert await store.itineraries.list(trip.id) == []


def test_itinerary_map_resolves_saved_poi_ids_in_the_same_conversation(app_factory):
    backend = app_factory()
    with TestClient(backend) as client:
        conversation = client.post("/api/conversations").json()["id"]
        store = backend.state.store
        tools = TravelTools(store, backend.state.settings)
        context = SimpleNamespace(
            deps=TravelRun(conversation, Preferences()),
            tool_call_id="with-map",
        )
        day = DayItinerary.model_validate(MAP_DAY)
        other = client.post("/api/conversations").json()["id"]
        client.portal.call(store.amap_pois.save, other, AMAP_POIS[0])
        client.portal.call(
            store.amap_pois.save, conversation, {**AMAP_POIS[1], "location": "120.126"}
        )
        with pytest.raises(ModelRetry, match="garden, lake"):
            client.portal.call(tools.display_itinerary, context, day)
        assert client.portal.call(store.itineraries.get, conversation, day.date) is None

        for poi in AMAP_POIS:
            client.portal.call(store.amap_pois.save, conversation, poi)
        result = client.portal.call(tools.display_itinerary, context, day)
        assert result == {"id": "with-map"}
        detail = client.get(f"/api/conversations/{conversation}").json()
        assert detail["itineraries"][0]["items"][0] == {
            **DAY["items"][0],
            "start_time": "09:30:00",
            "end_time": "12:00:00",
            "amap_place_id": "lake",
        }

        path = f"/api/conversations/{conversation}/itineraries/{MAP_DAY['date']}/map"
        response = client.get(path, params={"itinerary_id": "with-map"})
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        payload = response.json()
        assert set(payload) == {"stops"}
        stops = payload["stops"]
        assert [stop["item_index"] for stop in stops] == [0, 2, 4]
        assert [stop["place"] for stop in stops] == [LAKE, GARDEN, LAKE]
        assert client.get(path, headers={"Authorization": ""}).status_code == 401
        client.portal.call(
            store.amap_pois.save,
            conversation,
            {**AMAP_POIS[0], "location": "120.1,30.2"},
        )
        refreshed = client.get(path, params={"itinerary_id": "with-map"}).json()
        assert refreshed["stops"][0]["place"] == {
            **LAKE,
            "longitude": 120.1,
            "latitude": 30.2,
        }

        context.tool_call_id = "text-only"
        result = client.portal.call(
            tools.display_itinerary, context, DayItinerary.model_validate(DAY)
        )
        assert result == {"id": "text-only"}
        assert client.get(path, params={"itinerary_id": "with-map"}).status_code == 409
