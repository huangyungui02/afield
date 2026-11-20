"""用本地 MCP 调用替身和 PostgreSQL 验证地点详情自动入库。"""

from asyncio import wait_for
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic_ai.models.test import TestModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents import maps
from app.db.tables import Place
from app.settings import Settings


@pytest.mark.anyio
async def test_detail_hook(tmp_path, store_factory, monkeypatch, caplog):
    store = await store_factory(tmp_path / "places")
    detail = {
        "id": "B000A8UIN8",
        "name": "故宫博物院",
        "location": "116.397029,39.917839",
        "address": "景山前街4号",
        "city": "北京市",
        "type": "风景名胜",
        "rating": "4.9",
        "photo": "https://example.com/photo.jpg",
    }
    tool_name, arguments = "maps_search_detail", {"id": detail["id"]}
    settings = Settings(
        _env_file=None,
        DASHSCOPE_API_KEY="test",
        AMAP_MAPS_API_KEY="test",
        amap_max_concurrent_calls=1,
    )
    toolset = Mock(wraps=maps.MCPToolset)
    monkeypatch.setattr(maps, "MCPToolset", toolset)
    maps.create_map_agent(TestModel(), settings)
    process_tool_call = toolset.call_args.kwargs["process_tool_call"]
    ctx = SimpleNamespace(deps=store, conversation_id="trip-a")

    async def call_tool(name, args, **kwargs):
        return (
            detail.copy()
            if name == "maps_search_detail"
            else {"keywords": args["keywords"]}
        )

    async def query():
        return await process_tool_call(ctx, call_tool, tool_name, arguments)

    assert await query() == detail
    async with AsyncSession(store.engine) as session:
        place = await session.get(Place, ("trip-a", detail["id"]))
        assert place.name == detail["name"]
        assert place.longitude == 116.397029
        assert place.latitude == 39.917839
        assert place.raw_data == detail
        fetched_at = place.fetched_at

    detail.update(name="故宫", address="", location="")
    assert await query() == detail
    async with AsyncSession(store.engine) as session:
        places = (await session.scalars(select(Place))).all()
        assert len(places) == 1
        assert places[0].name == "故宫"
        assert places[0].address is None
        assert places[0].longitude is None
        assert places[0].raw_data == detail
        assert places[0].fetched_at >= fetched_at

    detail.update(location="999,999", name="无效坐标")
    assert await query() == detail
    detail.update(id="different", location="116,39", name="ID 不符")
    assert await query() == detail
    detail.clear()
    detail.update(error="查询失败")
    assert await query() == detail
    async with AsyncSession(store.engine) as session:
        place = await session.get(Place, ("trip-a", arguments["id"]))
        assert place.name == "故宫"
        assert len((await session.scalars(select(Place))).all()) == 1

    tool_name, arguments = "maps_text_search", {"keywords": "故宫"}
    assert await query() == {"keywords": "故宫"}

    other = {"id": "B000A8UIN8", "name": "另一个会话的地点快照"}
    await store.places.save("trip-b", other, other)
    assert (await store.places.list_details("trip-a"))[0]["name"] == "故宫"
    assert await store.places.list_details("trip-b") == [other]
    await store.delete_conversation("trip-a")
    assert await store.places.list_details("trip-a") == []
    assert await store.places.list_details("trip-b") == [other]

    async def unavailable(*args, **kwargs):
        assert await wait_for(
            process_tool_call(ctx, call_tool, "maps_text_search", {"keywords": "故宫"}),
            timeout=1,
        ) == {"keywords": "故宫"}
        raise SQLAlchemyError("database unavailable")

    monkeypatch.setattr(store.places, "save", unavailable)
    tool_name, arguments = "maps_search_detail", {"id": "B000A8UIN8"}
    detail.clear()
    detail.update(id=arguments["id"], name="故宫", location="116,39")
    assert await query() == detail
    assert "高德地点详情未能保存到缓存" in caplog.text
