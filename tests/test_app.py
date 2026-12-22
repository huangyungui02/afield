"""验证官方组件之间的接线；不访问真实模型或旅游服务。"""

import asyncio
import json
import subprocess
from decimal import Decimal

import httpx2
import pytest
from auth_helpers import authenticate
from mcp.types import Tool
from pg_database import pg_database
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import (
    CompactionPart,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai.toolsets import FunctionToolset
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.testclient import TestClient

from app.agents import main as agent_module
from app.agents import maps, tools
from app.db.flyai import display_price
from app.db.tables import AmapPoi, FlyaiResult
from app.db.travel import TravelRun, TravelStore
from app.models.preferences import Preferences
from app.models.transport import FlightCard, TrainCard
from app.routes.conversations import get_hotel
from app.settings import Settings


@pytest.fixture
def configured(monkeypatch):
    from pydantic_ai.direct import model_request

    from app.db import conversations

    async def local_title_request(model, messages, **kwargs):
        return await model_request(
            FunctionModel(
                lambda messages, info: ModelResponse(
                    parts=[
                        TextPart(
                            str(
                                next(
                                    p.content
                                    for m in messages
                                    for p in m.parts
                                    if isinstance(p, UserPromptPart)
                                )
                            )
                        )
                    ]
                )
            ),
            messages,
            **kwargs,
        )

    monkeypatch.setattr(conversations, "model_request", local_title_request)
    monkeypatch.setenv("AMAP_MAPS_API_KEY", "test-key")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "test-dashscope-key")
    monkeypatch.setenv("TRAVEL_MODEL", "qwen4-max")
    monkeypatch.setenv("PYDANTIC_AI_NO_BANNER", "1")

    def local_map_tools():
        toolset = FunctionToolset(id="mcp.amap.com")
        for name in (
            "maps_text_search",
            "maps_around_search",
            "maps_search_detail",
            "maps_direction_walking",
            "maps_direction_bicycling",
            "maps_direction_driving",
            "maps_direction_transit_integrated",
            "maps_geo",
            "maps_weather",
        ):

            def result() -> str:
                return "车站到酒店：公交 30 分钟（测试数据）"

            toolset.add_function(result, name=name)

        return toolset

    # 保留官方 MCP capability 的筛选及前缀逻辑，只替换本地工具来源。
    monkeypatch.setattr(maps, "MCPToolset", lambda *args, **kwargs: local_map_tools())
    from pydantic_ai_harness.dbos import DBOSDurability

    create_agent = agent_module.create_agent
    create_map_agent = agent_module.create_map_agent
    map_runs = []

    def offline_map_agent(*args, **kwargs):
        agent = create_map_agent(*args, **kwargs)
        agent._root_capability = agent.root_capability.visit_and_replace(
            lambda cap: None if isinstance(cap, DBOSDurability) else cap
        )

        def model(messages, info):
            map_runs.append(
                (messages.copy(), info.model_request_parameters.instruction_parts)
            )
            assert {tool.name for tool in info.function_tools} == {
                "amap_maps_text_search",
                "amap_maps_around_search",
                "amap_maps_search_detail",
                "amap_maps_direction_walking",
                "amap_maps_direction_bicycling",
                "amap_maps_direction_driving",
                "amap_maps_direction_transit_integrated",
            }
            if not any(
                isinstance(p, ToolReturnPart) for m in messages for p in m.parts
            ):
                return ModelResponse(
                    parts=[ToolCallPart("amap_maps_direction_transit_integrated", {})]
                )
            if any(
                isinstance(p, ToolReturnPart) and p.outcome == "failed"
                for p in messages[-1].parts
            ):
                return ModelResponse(parts=[TextPart("暂时无法核实公交路线")])
            return ModelResponse(parts=[TextPart("车站到酒店：公交预计 30 分钟")])

        agent.model = FunctionModel(model)
        return agent

    monkeypatch.setattr(agent_module, "create_map_agent", offline_map_agent)

    def offline_agent(settings=None, store=None):
        settings = settings or Settings()
        store = store or TravelStore(settings.database_url.get_secret_value())
        agent = create_agent(settings, store)
        agent._root_capability = agent.root_capability.visit_and_replace(
            lambda cap: None if isinstance(cap, DBOSDurability) else cap
        )
        return agent

    monkeypatch.setattr(agent_module, "create_agent", offline_agent)
    return map_runs


@pytest.mark.parametrize(
    "name",
    [
        "AMAP_MAPS_API_KEY",
        "QWEATHER_API_HOST",
        "QWEATHER_API_KEY",
    ],
)
def test_missing_service_settings(monkeypatch, name):
    monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError, match=name):
        agent_module.Settings(_env_file=None)


@pytest.mark.anyio
async def test_skill_reference_cli_and_maps(
    configured, monkeypatch, tmp_path, store_factory, create_travel
):
    # 使用本地 CLI 替身，验证完整的 Skill -> 文档 -> call_flyai 调用链。
    cli = tmp_path / "flyai"
    cli.write_text('#!/bin/sh\nprintf \'{"data":{"itemList":[]},"status":0}\\n\'\n')
    cli.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path) + ":/usr/bin:/bin")
    calls = iter(
        [
            ("load_capability", {"id": "flyai"}),
            (
                "read_skill_file",
                {"skill": "flyai", "path": "references/search-train.md"},
            ),
            (
                "call_flyai",
                {
                    "args": [
                        "search-train",
                        "--origin",
                        "上海",
                        "--destination",
                        "杭州",
                        "--dep-date",
                        "2026-12-01",
                    ]
                },
            ),
            (
                "delegate_task",
                {"agent_name": "map", "task": "核实杭州东站到酒店的公交路线"},
            ),
        ]
    )

    def model(messages, info):
        assert "amap_maps_direction_transit_integrated" not in {
            tool.name for tool in info.function_tools
        }
        call = next(calls, None)
        if call:
            return ModelResponse(parts=[ToolCallPart(*call)])
        return ModelResponse(parts=[TextPart("测试完成")])

    store = await store_factory(tmp_path / "map-context")
    agent = agent_module.create_agent(store=store)
    with agent.override(model=FunctionModel(model)):
        trip = await create_travel(store)
        travel = await store.conversations.load_agent(trip.id)
        result = await agent.run(
            "检查旅行工具链",
            deps=TravelRun(trip.id, Preferences()),
            conversation_id=travel.conversation_id,
        )
    results = [
        p
        for m in result.all_messages()
        for p in m.parts
        if isinstance(p, ToolReturnPart)
    ]
    assert len(results) == 4
    assert "loaded" in str(results[0].content)
    assert "FlyAI — Travel" in repr(result.all_messages())
    assert "--origin" in str(results[1].content)
    assert results[2].content == {"data": {"itemList": []}, "status": 0}
    assert "30 分钟" in str(results[3].content)
    assert len(configured) == 2
    map_request, _ = configured[0]
    prompt = next(
        part.content
        for message in map_request
        for part in message.parts
        if isinstance(part, UserPromptPart)
    )
    assert prompt == "核实杭州东站到酒店的公交路线"
    assert "检查旅行工具链" not in repr(map_request)
    assert "amap_maps_direction_transit_integrated" not in repr(result.all_messages())
    assert result.usage.requests == 5


@pytest.mark.anyio
@pytest.mark.parametrize("tool_fails", [False, True])
async def test_map_delegation_stops_at_its_usage_limit(
    configured,
    monkeypatch,
    tmp_path,
    store_factory,
    create_travel,
    tool_fails,
):
    create_toolset = maps.MCPToolset
    create_map_agent = agent_module.create_map_agent
    requests = 0
    calls = 0

    def counted_mcp(*args, **kwargs):
        toolset = create_toolset(*args, **kwargs)
        call_tool = toolset.call_tool

        async def counted_call(*args, **kwargs):
            nonlocal calls
            calls += 1
            if tool_fails:
                raise TimeoutError("测试查询超时")
            return await call_tool(*args, **kwargs)

        monkeypatch.setattr(toolset, "call_tool", counted_call)
        return toolset

    def map_model(messages, info):
        nonlocal requests
        requests += 1
        return ModelResponse(
            parts=[ToolCallPart("amap_maps_text_search", {}) for _ in range(5)]
        )

    def looping_map_agent(*args, **kwargs):
        agent = create_map_agent(*args, **kwargs)
        agent.model = FunctionModel(map_model)
        return agent

    def model(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                assert "reached its usage budget" in str(part.content)
                return ModelResponse(parts=[TextPart("部分地点暂时无法核实。")])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "delegate_task", {"agent_name": "map", "task": "核实行程地点"}
                )
            ]
        )

    monkeypatch.setattr(maps, "MCPToolset", counted_mcp)
    monkeypatch.setattr(agent_module, "create_map_agent", looping_map_agent)
    store = await store_factory(tmp_path / "map-budget")
    trip = await create_travel(store)
    agent = agent_module.create_agent(store=store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run(
            "核实行程地点",
            deps=TravelRun(trip.id, Preferences()),
        )

    assert requests == 20
    assert calls == 50
    assert result.output == "部分地点暂时无法核实。"


@pytest.mark.anyio
async def test_map_reuses_only_its_conversation_poi_cache(
    monkeypatch, tmp_path, store_factory, create_travel
):
    poi = {
        "id": "west-lake",
        "name": "杭州西湖风景名胜区",
        "alias": "西湖景区",
        "city": "杭州市",
        "location": "120.121358,30.222692",
        "cost": "",
    }
    search = "maps_text_search"
    detail = "maps_search_detail"
    remote_calls = []

    class OfflineMapToolset(MCPToolset):
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def list_tools(self):
            return [
                Tool(
                    name=name,
                    inputSchema={
                        "type": "object",
                        "properties": {arg: {"type": "string"}},
                        "required": [arg],
                    },
                )
                for name, arg in ((search, "keywords"), (detail, "id"))
            ]

        async def direct_call_tool(self, name, args, **kwargs):
            remote_calls.append(name)
            if name == search:
                return {"pois": [{"id": poi["id"], "name": poi["name"]}]}
            assert args == {"id": poi["id"]}
            return poi

    def model(messages, info):
        if returned := [
            part for part in messages[-1].parts if isinstance(part, ToolReturnPart)
        ]:
            assert len(returned) == 1
            result = returned[0]
            if result.tool_name == f"amap_{detail}":
                assert result.content == poi
                return ModelResponse(parts=[TextPart("地点已核实")])
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        f"amap_{detail}", {"id": result.content["pois"][0]["id"]}
                    )
                ]
            )
        assert len(messages) == 1
        prompt = next(
            part.content
            for part in messages[0].parts
            if isinstance(part, UserPromptPart)
        )
        if prompt == "按 POI ID 核实西湖景区":
            return ModelResponse(
                parts=[ToolCallPart(f"amap_{detail}", {"id": poi["id"]})]
            )
        assert prompt == "核实杭州的西湖景区"
        for part in info.model_request_parameters.instruction_parts:
            if part.content.startswith("当前对话已核实的高德地点数据：\n"):
                assert json.loads(part.content.split("\n", 1)[1]) == [poi]
                return ModelResponse(parts=[TextPart("使用上下文中的地点")])
        return ModelResponse(
            parts=[ToolCallPart(f"amap_{search}", {"keywords": "西湖景区"})]
        )

    monkeypatch.setattr(maps, "MCPToolset", OfflineMapToolset)
    store = await store_factory(tmp_path / "map-cache")
    first = await create_travel(store)
    second = await create_travel(store)
    settings = Settings()
    agent = maps.create_map_agent(FunctionModel(model), settings, store.amap_pois)

    async def run(trip, prompt="核实杭州的西湖景区"):
        return await agent.run(prompt, deps=TravelRun(trip.id, Preferences()))

    assert (await run(first)).output == "地点已核实"
    assert await store.amap_pois.get(first.id, poi["id"]) == poi
    assert await store.amap_pois.list(second.id) == []
    first_poi = (first.id, poi["id"])
    async with AsyncSession(store.engine) as session:
        updated_at = (await session.get(AmapPoi, first_poi)).updated_at
    assert (await run(first)).output == "使用上下文中的地点"
    assert (await run(first, "按 POI ID 核实西湖景区")).output == "地点已核实"
    assert remote_calls == [search, detail]
    async with AsyncSession(store.engine) as session:
        assert (await session.get(AmapPoi, first_poi)).updated_at == updated_at

    assert (await run(second)).output == "地点已核实"
    assert remote_calls == [search, detail, search, detail]
    assert await store.conversations.load_agent(first.id, "map") is None
    assert await store.conversations.load_agent(second.id, "map") is None
    refreshed = {**poi, "cost": "10"}
    await store.amap_pois.save(first.id, refreshed)
    async with AsyncSession(store.engine) as session:
        cached = await session.get(AmapPoi, first_poi)
        assert cached.raw_data == refreshed
        assert cached.updated_at > updated_at
    await store.delete_conversation(first.id)
    assert await store.amap_pois.list(first.id) == []
    assert await store.amap_pois.list(second.id) == [poi]


@pytest.mark.anyio
async def test_mcp_tool_timeout_keeps_reply_running(
    configured, monkeypatch, tmp_path, store_factory, create_travel
):
    create_toolset = maps.MCPToolset

    def timeout_mcp(*args, **kwargs):
        toolset = create_toolset(*args, **kwargs)

        async def timeout(*args, **kwargs):
            raise TimeoutError("internal endpoint")

        monkeypatch.setattr(toolset, "call_tool", timeout)
        return toolset

    monkeypatch.setattr(maps, "MCPToolset", timeout_mcp)

    def model(messages, info):
        for part in messages[-1].parts:
            if isinstance(part, ToolReturnPart):
                assert "暂时无法核实公交路线" in str(part.content)
                return ModelResponse(parts=[TextPart("公交路线暂时无法核实。")])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "delegate_task", {"agent_name": "map", "task": "核实公交路线"}
                )
            ]
        )

    store = await store_factory(tmp_path / "map-timeout")
    trip = await create_travel(store)
    agent = agent_module.create_agent(store=store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run("酒店怎么去", deps=TravelRun(trip.id, Preferences()))

    assert result.output == "公交路线暂时无法核实。"
    parts = configured[-1][0][-1].parts
    failure = next(part for part in parts if isinstance(part, ToolReturnPart))
    assert failure.outcome == "failed"
    assert "TimeoutError" in str(failure.content)
    assert "internal endpoint" not in str(failure.content)


def test_main_agent_has_no_amap_tools(configured):
    def model(messages, info):
        assert all(not tool.name.startswith("amap_") for tool in info.function_tools)
        return ModelResponse(parts=[TextPart("测试完成")])

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        assert (
            agent.run_sync("杭州天气如何", deps=TravelRun("trip", Preferences())).output
            == "测试完成"
        )
    assert configured == []


@pytest.mark.parametrize(
    "outcome", ["forecast", "first_match", "missing", "upstream_error"]
)
@pytest.mark.anyio
async def test_weather_lookup(configured, monkeypatch, outcome, store_factory):
    calls = []
    forecast = {
        "metadata": {
            "tag": "forecast-tag",
            "attributions": ["https://developer.qweather.com/attribution.html"],
        },
        "days": [
            {
                "forecastStartTime": "2026-11-21T06:00+08:00",
                "temperatureMax": {"value": 12, "unit": "°C"},
                "daytime": {"condition": {"text": "小雨"}},
            }
        ],
    }

    def respond(request):
        calls.append(request.url.path)
        assert request.url.host == "weather.example"
        assert request.headers["X-QW-Api-Key"] == "test-weather-key"
        if request.url.path == "/geo/v2/city/lookup":
            params = {"location": "朝阳区", "range": "cn", "lang": "zh"}
            if outcome == "forecast":
                params["adm"] = "北京市"
            assert dict(request.url.params) == params
            places = [
                {
                    "name": "朝阳区",
                    "adm1": "北京市",
                    "adm2": "北京市",
                    "lat": "39.9219",
                    "lon": "116.4435",
                }
            ]
            if outcome == "missing":
                return httpx2.Response(200, json={"code": "404"})
            if outcome == "first_match":
                places[0]["name"] = "朝阳"
                places.append(
                    {
                        "name": "朝阳区",
                        "adm1": "吉林省",
                        "adm2": "长春市",
                        "lat": "43.83",
                        "lon": "125.29",
                    }
                )
            if outcome == "upstream_error":
                return httpx2.Response(429)
            return httpx2.Response(200, json={"code": "200", "location": places})

        assert request.url.path == "/weather/v1/daily/39.92/116.44"
        assert dict(request.url.params) == {
            "days": "3" if outcome == "forecast" else "10",
            "localTime": "true",
            "lang": "zh",
        }
        return httpx2.Response(200, json=forecast)

    monkeypatch.setattr(
        tools,
        "AsyncClient",
        lambda **kwargs: httpx2.AsyncClient(
            transport=httpx2.MockTransport(respond), **kwargs
        ),
    )

    def model(messages, info):
        result = next(
            (
                part.content
                for m in messages
                for part in m.parts
                if isinstance(part, ToolReturnPart)
            ),
            None,
        )
        if result is None:
            args = {"location": " 朝阳区 "}
            if outcome == "forecast":
                args.update(adm="北京市", days=3)
            return ModelResponse(parts=[ToolCallPart("get_weather_forecast", args)])

        if outcome in {"forecast", "first_match"}:
            assert result["location"] == (
                "北京市 朝阳" if outcome == "first_match" else "北京市 朝阳区"
            )
            assert result["forecast"] == forecast
            assert set(result) == {"location", "forecast"}
        else:
            assert (
                "未查到该地区" if outcome == "missing" else "暂时无法取得"
            ) in result["message"]
            assert "forecast" not in result
        return ModelResponse(parts=[TextPart("测试完成")])

    settings = Settings()
    store = await store_factory(settings.database_url.get_secret_value())
    agent = agent_module.create_agent(settings, store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run(
            "朝阳区天气如何", deps=TravelRun("trip", Preferences())
        )
    assert result.output == "测试完成"
    assert calls == ["/geo/v2/city/lookup"] + (
        ["/weather/v1/daily/39.92/116.44"]
        if outcome in {"forecast", "first_match"}
        else []
    )
    assert configured == []


@pytest.mark.parametrize(
    "tool,args",
    [
        ("read_skill_file", {"skill": "flyai", "path": "../../../.env"}),
        ("call_flyai", {"args": ["config", "set", "FLYAI_API_KEY", "unexpected"]}),
        ("call_flyai", {"args": []}),
        ("get_weather_forecast", {"location": "杭州", "days": 0}),
        ("get_weather_forecast", {"location": "杭州", "days": 11}),
        ("display_products", {"category": "门票", "item_ids": []}),
        (
            "display_products",
            {"category": "门票", "item_ids": ["q:1", "q:2", "q:3", "q:4"]},
        ),
        ("display_products", {"category": "门票", "item_ids": ["q:1", "q:1"]}),
    ],
)
def test_tool_constraints(configured, tool, args):
    calls = iter(
        ([("load_capability", {"id": "flyai"})] if tool == "read_skill_file" else [])
        + [(tool, args)]
    )

    def model(messages, info):
        if call := next(calls, None):
            return ModelResponse(parts=[ToolCallPart(*call)])
        assert any(
            isinstance(p, ToolReturnPart) and p.outcome == "retried"
            for p in messages[-1].parts
        )
        return ModelResponse(parts=[TextPart("已拒绝")])

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        assert (
            agent.run_sync("检查工具限制", deps=TravelRun("trip", Preferences())).output
            == "已拒绝"
        )


@pytest.mark.parametrize(
    "outcome",
    [
        "command_failed",
        "timeout",
        "cli_not_found",
        "invalid_json",
        "json_list",
        "null_data",
        "missing_data",
        "missing_item_list",
        "null_item_list",
        "invalid_item_list",
        "query_failed",
    ],
)
@pytest.mark.anyio
async def test_flyai_execution_errors(
    configured, monkeypatch, outcome, store_factory, tmp_path
):
    def execute(command, **kwargs):
        assert command == ["flyai", "search-hotel", "--query", "杭州; echo unexpected"]
        assert kwargs["timeout"] == 60
        if outcome == "timeout":
            raise subprocess.TimeoutExpired(command, 60)
        if outcome == "cli_not_found":
            raise FileNotFoundError("flyai")
        if outcome == "command_failed":
            return subprocess.CompletedProcess(command, 2, "原始输出", "查询失败")
        stdout = {
            "invalid_json": "原始输出",
            "json_list": "[]",
            "null_data": '{"status": 0, "data": null}',
            "missing_data": '{"status": 0}',
            "missing_item_list": '{"status": 0, "data": {}}',
            "null_item_list": '{"status": 0, "data": {"itemList": null}}',
            "invalid_item_list": '{"status": 0, "data": {"itemList": {}}}',
            "query_failed": '{"status": 1, "message": "error"}',
        }[outcome]
        return subprocess.CompletedProcess(command, 0, stdout, "")

    monkeypatch.setattr(tools.subprocess, "run", execute)
    requests = 0

    def model(messages, info):
        nonlocal requests
        requests += 1
        assert "run_command" not in {tool.name for tool in info.function_tools}
        if requests == 1:
            return ModelResponse(
                parts=[
                    ToolCallPart(
                        "call_flyai",
                        {"args": ["search-hotel", "--query", "杭州; echo unexpected"]},
                    )
                ]
            )
        result = next(
            part.content
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        )
        assert result["message"]
        assert not {"stdout", "stderr"}.intersection(result)
        if outcome == "command_failed":
            assert result == {
                "error": "command_failed",
                "returncode": 2,
                "message": "查询失败",
            }
        elif outcome == "query_failed":
            assert result["error"] == outcome
            assert result["status"] == 1
        elif outcome in {"timeout", "cli_not_found"}:
            assert result["error"] == outcome
        else:
            assert result["error"] == "invalid_response"
        return ModelResponse(parts=[TextPart("已说明查询失败")])

    store = await store_factory(tmp_path / "flyai-errors.db")
    agent = agent_module.create_agent(store=store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run("查询酒店", deps=TravelRun("trip", Preferences()))
    assert result.output == "已说明查询失败"
    async with AsyncSession(store.engine) as session:
        assert await session.scalar(select(FlyaiResult.id)) is None


def test_web_endpoints(app_factory, configured, tmp_path):

    settings = Settings(database_url=pg_database(tmp_path / "test.db"))
    with TestClient(app_factory(settings), base_url="http://127.0.0.1") as client:
        assert client.get("/api/health").status_code == 200
        response = client.get("/api/conversations")
        assert response.status_code == 200
        assert response.json() == []


def test_flyai_poi_search_cards_and_details(
    app_factory, configured, monkeypatch, tmp_path
):
    result = {
        "status": 0,
        "data": {
            "itemList": [
                {"id": "00123", "name": "待更新名称"},
                {
                    "id": "00123",
                    "name": "四姑娘山长坪沟景区",
                    "listRank": "阿坝本地人推荐景点榜第2名",
                    "mainPic": "https://example.com/changping.jpg",
                    "description": "沿木栈道走进峡谷。",
                    "longitude": "102.859271",
                    "latitude": "31.012171",
                    "ticketInfo": {"price": "¥90", "commissionMoneyYuan": "0.00"},
                    "jumpUrl": "https://example.com/booking",
                },
                {"id": "00456"},
            ]
        },
    }

    def execute(command, **kwargs):
        assert command[:2] == ["flyai", "search-poi"]
        return subprocess.CompletedProcess(command, 0, json.dumps(result), "")

    monkeypatch.setattr(tools.subprocess, "run", execute)
    received = []

    async def stream_model(messages, info):
        received[:] = [
            part.content
            for message in messages
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        if not received:
            yield {
                0: DeltaToolCall(
                    name="call_flyai",
                    json_args='{"args":["search-poi","--city-name","阿坝州","--keyword","长坪沟"]}',
                    tool_call_id="query",
                )
            }
        elif len(received) == 1:
            yield {
                0: DeltaToolCall(
                    name="display_poi",
                    json_args='{"poi":{"item_id":"query:2","reason":"适合想看雪山的人"}}',
                    tool_call_id="recommend",
                )
            }
        else:
            yield "推荐完成"

    settings = Settings(database_url=pg_database(tmp_path / "test.db"))
    agent = agent_module.create_agent(settings)
    with (
        agent.override(model=FunctionModel(stream_function=stream_model)),
        TestClient(
            app_factory(settings, agent),
            base_url="http://127.0.0.1",
        ) as client,
    ):
        conversation_id = client.post("/api/conversations").json()["id"]
        response = client.post(
            f"/api/conversations/{conversation_id}/chat",
            json={
                "id": conversation_id,
                "trigger": "submit-message",
                "messages": [
                    {
                        "id": "user-poi",
                        "role": "user",
                        "parts": [{"type": "text", "text": "推荐长坪沟"}],
                    }
                ],
            },
        )
        assert response.status_code == 200
        assert "推荐完成" in response.text
        assert received[0]["data"]["itemList"] == [
            {**item, "item_id": f"query:{index}"}
            for index, item in enumerate(result["data"]["itemList"], start=1)
        ]
        card = next(
            event["output"]
            for line in response.text.splitlines()
            if line.startswith("data: ")
            and line != "data: [DONE]"
            and (event := json.loads(line[6:])).get("type") == "tool-output-available"
            and event.get("toolCallId") == "recommend"
        )
        assert card == {
            "item_id": "query:2",
            "name": "四姑娘山长坪沟景区",
            "image_url": "https://example.com/changping.jpg",
            "reason": "适合想看雪山的人",
            "list_rank": "阿坝本地人推荐景点榜第2名",
        }
        details = client.get(f"/api/conversations/{conversation_id}/pois/query:2")
        assert details.status_code == 200
        assert details.json()["item_id"] == "query:2"
        assert details.json()["description"] == "沿木栈道走进峡谷。"
        assert details.json()["longitude"] == 102.859271
        assert details.json()["latitude"] == 31.012171
        assert details.json()["booking_url"] == "https://example.com/booking"
        assert details.json()["ticket"] == {
            "name": None,
            "price": "¥90",
            "price_date": None,
        }
        cart_path = f"/api/conversations/{conversation_id}/cart"
        assert client.get(cart_path).json() == {
            "transport": [],
            "lodging": [],
            "other": [],
        }
        other = client.post("/api/conversations").json()["id"]
        assert client.get(f"/api/conversations/{other}/pois/query:2").status_code == 404
        authenticate(client, "another-traveler")
        assert client.get(cart_path).status_code == 404
        assert (
            client.put(
                f"/api/conversations/{conversation_id}/recommendations/recommend/items/query:2/adoption",
                json={"adopted": True},
            ).status_code
            == 404
        )
        assert (
            client.get(f"/api/conversations/{conversation_id}/pois/query:2").status_code
            == 404
        )


def test_ios_cors(app_factory, configured, tmp_path):
    settings = Settings(
        database_url=pg_database(tmp_path / "test.db"),
        cors_origins=["capacitor://localhost"],
    )
    with TestClient(app_factory(settings)) as client:
        for method, path in [
            ("GET", "/api/conversations"),
            ("POST", "/api/conversations"),
            (
                "PUT",
                "/api/conversations/trip/recommendations/call/items/query%3A1/adoption",
            ),
            ("PATCH", "/api/conversations"),
            ("DELETE", "/api/conversations"),
        ]:
            response = client.options(
                path,
                headers={
                    "Origin": "capacitor://localhost",
                    "Access-Control-Request-Method": method,
                    "Access-Control-Request-Headers": "authorization,content-type",
                },
            )
            assert response.status_code == 200
            assert (
                response.headers["access-control-allow-origin"]
                == "capacitor://localhost"
            )
        response = client.get(
            "/api/conversations", headers={"Origin": "capacitor://localhost"}
        )
        assert response.json() == []
        assert (
            response.headers["access-control-allow-origin"] == "capacitor://localhost"
        )
        response = client.options(
            "/api/conversations",
            headers={
                "Origin": "https://other.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers


def test_web_allows_more_than_50_tool_calls(
    app_factory, configured, monkeypatch, tmp_path
):
    requests = 0
    tool_calls = 0

    def execute(command, **kwargs):
        nonlocal tool_calls
        tool_calls += 1
        return subprocess.CompletedProcess(
            command, 0, '{"status": 0, "data": {"itemList": []}}', ""
        )

    monkeypatch.setattr(tools.subprocess, "run", execute)

    async def stream_model(messages, info):
        nonlocal requests
        requests += 1
        if requests <= 26:
            yield {
                index: DeltaToolCall(
                    name="call_flyai",
                    json_args='{"args": ["search-poi", "--query", "西湖"]}',
                    tool_call_id=f"call-{requests}-{index}",
                )
                for index in range(2)
            }
        else:
            yield "超过50次工具调用后正常完成"

    settings = Settings(database_url=pg_database(tmp_path / "test.db"))
    agent = agent_module.create_agent(settings)

    with (
        agent.override(model=FunctionModel(stream_function=stream_model)),
        TestClient(
            app_factory(settings, agent),
            base_url="http://127.0.0.1",
        ) as client,
    ):
        conversation_id = client.post("/api/conversations").json()["id"]
        response = client.post(
            f"/api/conversations/{conversation_id}/chat",
            json={
                "id": conversation_id,
                "trigger": "submit-message",
                "messages": [
                    {
                        "id": "user-1",
                        "role": "user",
                        "parts": [{"type": "text", "text": "测试请求上限"}],
                    }
                ],
            },
        )
    assert response.status_code == 200
    assert "超过50次工具调用后正常完成" in response.text
    assert requests == 27
    assert tool_calls == 52


def test_settings_dotenv_and_environment(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DASHSCOPE_API_KEY=file-secret\nAMAP_MAPS_API_KEY=file-map-key\n"
        "TRAVEL_MODEL=qwen3.8-flash\nFLYAI_API_KEY=file-flyai-key\n"
        "QWEATHER_API_HOST=weather.example\nQWEATHER_API_KEY=file-weather-key\n"
    )
    for name in [
        "DASHSCOPE_API_KEY",
        "AMAP_MAPS_API_KEY",
        "TRAVEL_MODEL",
        "FLYAI_API_KEY",
        "QWEATHER_API_HOST",
        "QWEATHER_API_KEY",
    ]:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=env_file)
    assert settings.travel_model == "qwen3.8-flash"
    assert settings.dashscope_api_key.get_secret_value() == "file-secret"
    assert settings.amap_maps_api_key.get_secret_value() == "file-map-key"
    assert settings.flyai_api_key.get_secret_value() == "file-flyai-key"
    assert settings.qweather_api_host == "weather.example"
    assert settings.qweather_api_key.get_secret_value() == "file-weather-key"
    assert "file-secret" not in repr(settings)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "env-secret")
    assert (
        Settings(_env_file=env_file).dashscope_api_key.get_secret_value()
        == "env-secret"
    )


@pytest.mark.parametrize("streaming", [False, True])
def test_bailian_native_tools_request(configured, monkeypatch, streaming):
    """真实适配器 + HTTP Mock：原生搜索与函数工具共存，普通/流式响应均可读。"""
    monkeypatch.delenv("TRAVEL_MODEL", raising=False)
    provider_class = agent_module.AlibabaProvider
    captured = []
    message = {
        "id": "msg_test",
        "type": "message",
        "role": "assistant",
        "status": "completed",
        "content": [{"type": "output_text", "text": "测试完成", "annotations": []}],
    }
    response = {
        "id": "resp_test",
        "object": "response",
        "created_at": 1793836800,
        "model": "qwen4-max",
        "status": "completed",
        "error": None,
        "output": [message],
        "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
    }

    def respond(request):
        captured.append(json.loads(request.content))
        assert str(request.url).endswith("/compatible-mode/v1/responses")
        assert captured[-1]["stream"] is streaming
        if not streaming:
            return httpx2.Response(200, json=response)
        events = [
            {
                "type": "response.created",
                "response": {**response, "output": [], "status": "in_progress"},
            },
            {
                "type": "response.output_item.added",
                "output_index": 0,
                "item": {**message, "content": [], "status": "in_progress"},
            },
            {
                "type": "response.content_part.added",
                "output_index": 0,
                "item_id": "msg_test",
                "content_index": 0,
                "part": {"type": "output_text", "text": "", "annotations": []},
            },
            {
                "type": "response.output_text.delta",
                "output_index": 0,
                "item_id": "msg_test",
                "content_index": 0,
                "delta": "测试完成",
            },
            {"type": "response.output_item.done", "output_index": 0, "item": message},
            {"type": "response.completed", "response": response},
        ]
        data = "".join(
            "data: " + json.dumps({**event, "sequence_number": i}) + "\n\n"
            for i, event in enumerate(events)
        )
        return httpx2.Response(
            200, text=data, headers={"content-type": "text/event-stream"}
        )

    async def run():
        async with httpx2.AsyncClient(
            transport=httpx2.MockTransport(respond)
        ) as client:
            monkeypatch.setattr(
                agent_module,
                "AlibabaProvider",
                lambda **kwargs: provider_class(
                    **kwargs,
                    http_client=client,
                ),
            )
            agent = agent_module.create_agent(Settings(_env_file=None))
            deps = TravelRun("trip", Preferences())
            if streaming:
                async with agent.run_stream("测试网页工具配置", deps=deps) as result:
                    assert await result.get_output() == "测试完成"
            else:
                assert (
                    await agent.run("测试网页工具配置", deps=deps)
                ).output == "测试完成"

    asyncio.run(run())
    body = captured[0]
    assert body["model"] == "qwen4-max"
    assert body["reasoning"]["effort"] == "high"
    assert {t["type"] for t in body["tools"]} == {"web_search", "function"}
    assert {t["name"] for t in body["tools"] if t["type"] == "function"} >= {
        "load_capability",
        "read_skill_file",
        "call_flyai",
        "delegate_task",
        "get_weather_forecast",
        "ask_question",
    }
    assert all(tool.get("name") != "current_time" for tool in body["tools"])
    assert "x-anthropic-billing-header" not in str(body)


@pytest.mark.anyio
async def test_auto_compaction_persists_and_resumes(
    configured, monkeypatch, tmp_path, store_factory, create_travel
):
    monkeypatch.setenv("COMPACT_MAX_TOKENS", "2000")
    requests = []
    summary = "上海往返杭州，两人预算3000元，酒店未购买，等待确认方案。"

    async def respond(messages, info):
        requests.append(messages)
        return ModelResponse(parts=[TextPart(summary)])

    async def stream(messages, info):
        requests.append(messages)
        yield summary

    history = []
    for i in range(20):
        history.extend(
            [
                ModelRequest(parts=[UserPromptPart(f"需求{i}：" + "旅行偏好" * 100)]),
                ModelResponse(parts=[TextPart("已了解需求。")]),
            ]
        )
    history.append(ModelRequest(parts=[UserPromptPart("最近需求：酒店未购买")]))

    store = await store_factory(tmp_path / "history.db")
    agent = agent_module.create_agent(store=store)
    trip = await create_travel(store)
    saved = await store.conversations.load_agent(trip.id)
    deps = TravelRun(trip.id, Preferences())
    with agent.override(model=FunctionModel(respond, stream_function=stream)):
        result = await agent.run(
            "继续安排",
            message_history=history,
            conversation_id=saved.conversation_id,
            deps=deps,
        )
        compacted = result.all_messages()
        assert len(compacted) < len(history)
        assert any(
            isinstance(part, CompactionPart) and part.content == summary
            for message in compacted
            for part in message.parts
        )
        assert any(
            isinstance(part, UserPromptPart) and part.content == "最近需求：酒店未购买"
            for message in compacted
            for part in message.parts
        )
        saved.messages = compacted
        await store.conversations.save_agent(trip.id, saved)
        saved = await store.conversations.load_agent(trip.id)
        resumed = await agent.run("酒店还没买", conversation=saved, deps=deps)
        assert resumed.output == summary
        assert any(
            isinstance(part, CompactionPart) and part.content == summary
            for message in requests[-1]
            for part in message.parts
        )


@pytest.mark.parametrize(
    ("command", "item"),
    [
        (
            "keyword-search",
            {
                "info": {
                    "title": "测试门票",
                    "jumpUrl": "https://example.com/ticket",
                    "price": "¥50 起",
                    "picUrl": "https://example.com/ticket.png",
                }
            },
        ),
        (
            "search-marriott-package",
            {
                "name": "测试旅行套餐",
                "detailUrl": "https://example.com/ticket",
                "price": "¥50 起",
                "mainPic": "https://example.com/ticket.png",
            },
        ),
    ],
)
@pytest.mark.anyio
async def test_flyai_saves_and_displays_products(
    configured, command, item, monkeypatch, tmp_path, store_factory, create_travel
):
    category = "门票" if command == "keyword-search" else "旅行套餐"

    def execute(args, **kwargs):
        assert args[:2] == ["flyai", command]
        response = {"status": 0, "data": {"itemList": [item]}}
        return subprocess.CompletedProcess(args, 0, json.dumps(response), "")

    monkeypatch.setattr(tools.subprocess, "run", execute)

    def model(messages, info):
        last = messages[-1].parts[-1]
        if isinstance(last, UserPromptPart):
            part = ToolCallPart(
                "call_flyai", {"args": [command]}, tool_call_id="find-other"
            )
        elif last.tool_name == "call_flyai":
            assert last.content["data"]["itemList"] == [
                {**item, "item_id": "find-other:1"}
            ]
            part = ToolCallPart(
                "display_products",
                {"item_ids": ["find-other:1"], "category": category},
            )
        else:
            assert last.tool_name == "display_products"
            assert last.model_response_object() == {
                "category": category,
                "recommendations": [
                    {
                        "item_id": "find-other:1",
                        "title": f"测试{category}",
                        "price": "¥50 起",
                        "image_url": "https://example.com/ticket.png",
                        "purchase_url": "https://example.com/ticket",
                    }
                ],
            }
            part = TextPart("查询完成")
        return ModelResponse(parts=[part])

    store = await store_factory(tmp_path / "other.db")
    agent = agent_module.create_agent(store=store)
    trip = await create_travel(store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run("查找门票", deps=TravelRun(trip.id, Preferences()))
    assert result.output == "查询完成"
    rows = await store.flyai.get_items(trip.id, "other", ["find-other:1"])
    row = rows["find-other:1"]
    assert (row.raw_data, row.price, row.purchase_url) == (
        item,
        Decimal("50.00"),
        "https://example.com/ticket",
    )


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["train", "flight"])
async def test_flyai_transport_resolves_complete_options_by_id(
    kind, configured, monkeypatch, tmp_path, store_factory, create_travel
):
    def segment(number, departure, arrival, start, end):
        return {
            "marketingTransportNo": number,
            "marketingTransportName": "测试航司" if kind == "flight" else "",
            "depStationName": departure,
            "arrStationName": arrival,
            "depTerm": "T2" if kind == "flight" else "",
            "depDateTime": start,
            "arrDateTime": end,
            "seatClassName": "经济舱" if kind == "flight" else "二等座",
        }

    first = segment(
        "A100", "实际出发站", "中转站", "2026-12-01 21:00:00", "2026-12-01 23:00:00"
    )
    second = segment(
        "B200", "换乘出发站", "实际到达站", "2026-12-02 00:00:00", "2026-12-02 01:00:00"
    )
    direct = {**first, "arrStationName": "实际到达站"}
    journeys = [{"segments": [first, second]}]
    expected_price = Decimal("1200.50") if kind == "flight" else Decimal("601.00")
    expected_display_price = "¥1200.5" if kind == "flight" else "¥601"
    if kind == "flight":
        journeys.append(
            {
                "segments": [
                    {
                        **direct,
                        "depDateTime": "2026-12-03 12:00:00",
                        "arrDateTime": "2026-12-03 14:00:00",
                    }
                ]
            }
        )
    response = {
        "status": 0,
        "data": {
            "itemList": [
                {"journeys": []},
                {
                    "journeys": journeys,
                    **(
                        {"ticketPrice": "1200.50"}
                        if kind == "flight"
                        else {"price": "601.00"}
                    ),
                    "jumpUrl": "https://example.com/bundle",
                    "extraOfferData": {"providerValue": "  原样保留  "},
                },
                {
                    "journeys": [{"segments": [direct]}],
                    "adultPrice": "待定",
                    **({"ticketPrice": None} if kind == "flight" else {}),
                    "jumpUrl": "...",
                },
            ]
        },
    }

    def execute(command, **kwargs):
        assert command[:2] == ["flyai", f"search-{kind}"]
        return subprocess.CompletedProcess(command, 0, json.dumps(response), "")

    monkeypatch.setattr(tools.subprocess, "run", execute)
    store = await store_factory(tmp_path / "transport")
    trip = await create_travel(store)
    tool_name = f"display_{kind}s"
    card_type = TrainCard if kind == "train" else FlightCard

    def model(messages, info):
        returned = [
            part.content
            for message in messages
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        if not returned:
            part = ToolCallPart(
                "call_flyai",
                {"args": [f"search-{kind}", "--origin", "出发地"]},
                tool_call_id="search_abc",
            )
        elif len(returned) == 1:
            options = returned[0]["data"]["itemList"]
            assert options == [
                {**item, "item_id": f"search_abc:{index}"}
                for index, item in enumerate(response["data"]["itemList"], start=1)
            ]
            part = ToolCallPart(
                tool_name,
                {
                    "departure_city": "用户的出发地点",
                    "arrival_city": "用户的目的地",
                    "departure_date": "2026-12-01",
                    "options": [
                        {"item_id": "search_abc:3"},
                        {"item_id": "search_abc:2"},
                    ],
                },
            )
        else:
            card = returned[1]
            assert isinstance(card, card_type)
            payload = card.model_dump(mode="json")
            tickets = payload.pop("recommendations")
            assert payload == {
                "departure_city": "用户的出发地点",
                "arrival_city": "用户的目的地",
                "departure_date": "2026-12-01",
            }
            direct_ticket, bundle = tickets
            assert direct_ticket["item_id"] == "search_abc:3"
            assert direct_ticket["price"] == "待定"
            assert set(bundle) == {"item_id", "journeys", "price", "purchase_url"}
            assert bundle["item_id"] == "search_abc:2"
            assert bundle["price"] == expected_display_price
            assert bundle["purchase_url"] == "https://example.com/bundle"
            assert len(bundle["journeys"]) == len(journeys)
            outbound = bundle["journeys"][0]["segments"]
            assert [segment["number"] for segment in outbound] == ["A100", "B200"]
            assert outbound[0] == {
                "number": "A100",
                "departure_station": "实际出发站",
                "arrival_station": "中转站",
                "departure_at": "2026-12-01 21:00:00",
                "arrival_at": "2026-12-01 23:00:00",
                **(
                    {
                        "carrier": "测试航司",
                        "departure_terminal": "T2",
                        "arrival_terminal": None,
                    }
                    if kind == "flight"
                    else {"seat_class": "二等座"}
                ),
            }
            part = TextPart("推荐完成")
        return ModelResponse(parts=[part])

    agent = agent_module.create_agent(store=store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run("比较交通方案", deps=TravelRun(trip.id, Preferences()))
        assert result.output == "推荐完成"

        def unexpected_cli(*args, **kwargs):
            pytest.fail("已保存的调用重试时应直接读取原有方案")

        monkeypatch.setattr(tools.subprocess, "run", unexpected_cli)
        retry = await agent.run("比较交通方案", deps=TravelRun(trip.id, Preferences()))
        assert retry.output == "推荐完成"

    items = response["data"]["itemList"]
    expected = [
        {**item, "item_id": f"search_abc:{index}"}
        for index, item in enumerate(items, start=1)
    ]
    assert (
        await store.flyai.save(trip.id, "search_abc", kind, items[::-1] * 2) == expected
    )
    assert await store.flyai.save(trip.id, "search_abc", kind, []) == expected
    assert await store.flyai.save(trip.id, "search_empty", kind, []) == []
    async with AsyncSession(store.engine) as session:
        rows = list(await session.scalars(select(FlyaiResult).order_by(FlyaiResult.id)))
        assert [row.price for row in rows] == [None, expected_price, None]
        assert [(row.id, row.type, row.raw_data) for row in rows] == [
            (option["item_id"], kind, item) for option, item in zip(expected, items)
        ]

    rows[1].price = None
    assert display_price(rows[1]) == expected_display_price

    assert await store.flyai.get_items("other-trip", kind, ["search_abc:2"]) == {}
    other_kind = "train" if kind == "flight" else "flight"
    assert await store.flyai.get_items(trip.id, other_kind, ["search_abc:2"]) == {}
    await store.delete_conversation(trip.id)
    assert await store.flyai.get_items(trip.id, kind, ["search_abc:2"]) == {}


@pytest.mark.anyio
@pytest.mark.parametrize("command", ["search-hotel", "search-marriott-hotel"])
async def test_flyai_hotel_search_persists_cards(
    configured, monkeypatch, tmp_path, store_factory, command, create_travel
):
    store = await store_factory(tmp_path / "hotels.db")
    trip = await create_travel(store)
    response = {
        "status": 0,
        "data": {
            "itemList": [
                {"shId": "001", "name": "旧名称"},
                {
                    "shId": "001",
                    "name": "测试民宿",
                    "address": "西湖区",
                    "brandName": None,
                    "price": "¥513",
                    "rate": "4.6",
                    "longitude": "120.137519",
                    "latitude": "30.224256",
                    "mainPic": "https://example.com/hotel.jpg",
                    "detailUrl": "https://example.com/hotel?shId=001",
                },
                {"shId": "003", "extraOfferData": {"providerValue": "  原样保留  "}},
                {"shId": "002", "name": "测试酒店", "detailUrl": "", "rate": "0"},
            ]
        },
    }

    def execute(args, **kwargs):
        assert args[:2] == ["flyai", command]
        return subprocess.CompletedProcess(args, 0, json.dumps(response), "")

    monkeypatch.setattr(tools.subprocess, "run", execute)

    def model(messages, info):
        tool_defs = {tool.name: tool for tool in info.function_tools}
        schema = tool_defs["display_hotels"].parameters_json_schema
        assert set(schema["properties"]) == {
            "destination",
            "check_in",
            "check_out",
            "hotels",
        }
        for field in ("check_in", "check_out"):
            assert field in schema["required"]
            assert schema["properties"][field]["type"] == "string"
            assert schema["properties"][field]["format"] == "date"
        returned = [
            part.content
            for message in messages
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        if not returned:
            part = ToolCallPart(
                "call_flyai",
                {
                    "args": [
                        command,
                        "--dest-name",
                        "杭州",
                        "--check-in-date",
                        "2026-12-04",
                        "--check-out-date=2026-12-06",
                    ]
                },
                tool_call_id="find-hotels",
            )
        elif len(returned) == 1:
            assert returned[0] == {
                "status": 0,
                "data": {
                    "itemList": [
                        {**item, "item_id": f"find-hotels:{index}"}
                        for index, item in enumerate(
                            response["data"]["itemList"], start=1
                        )
                    ]
                },
            }
            part = ToolCallPart(
                "display_hotels",
                {
                    "destination": "杭州",
                    "check_in": "2026-12-04",
                    "check_out": "2026-12-06",
                    "hotels": [
                        {"item_id": "find-hotels:2", "reason": "适合到西湖散步"},
                        {"item_id": "find-hotels:4", "reason": "另一个住宿选择"},
                    ],
                },
            )
        else:
            group = returned[1].model_dump(mode="json")
            assert group["destination"] == "杭州"
            assert group["check_in"] == "2026-12-04"
            assert group["check_out"] == "2026-12-06"
            first, second = group["recommendations"]
            assert first == {
                "item_id": "find-hotels:2",
                "name": "测试民宿",
                "reason": "适合到西湖散步",
                "image_url": "https://example.com/hotel.jpg",
                "purchase_url": "https://example.com/hotel?shId=001",
                "price": "¥513",
                "rating": 4.6,
            }
            assert second["purchase_url"] is None
            assert second["rating"] is None
            part = TextPart("推荐完成")
        return ModelResponse(parts=[part])

    agent = agent_module.create_agent(store=store)
    with agent.override(model=FunctionModel(model)):
        result = await agent.run(
            "推荐西湖附近的住宿",
            deps=TravelRun(trip.id, Preferences()),
            conversation_id="model-history",
        )
    assert result.output == "推荐完成"
    rows = await store.flyai.get_items(
        trip.id, "hotel", ["find-hotels:1", "find-hotels:2", "find-hotels:3"]
    )
    assert [rows[f"find-hotels:{index}"].raw_data for index in range(1, 4)] == response[
        "data"
    ]["itemList"][:3]
    details = await get_hotel(trip.id, "find-hotels:2", store)
    assert details.item_id == "find-hotels:2"
    assert details.price == "¥513"
    assert str(details.purchase_url) == "https://example.com/hotel?shId=001"
    assert "stay" not in details.model_dump()
    await store.flyai.save(
        trip.id,
        "later-hotels",
        "hotel",
        [{"shId": "001", "name": "测试民宿", "price": "¥680"}],
    )
    prices = await store.flyai.get_items(
        trip.id, "hotel", ["find-hotels:2", "later-hotels:1"]
    )
    assert {id: row.price for id, row in prices.items()} == {
        "find-hotels:2": Decimal("513.00"),
        "later-hotels:1": Decimal("680.00"),
    }


def test_recommendation_status_sync_and_tool(app_factory, configured, tmp_path):
    from app.db.recommendations import recommendation_card
    from app.models.hotels import HotelCard

    seen_prompts: list[list[str]] = []

    async def stream_model(messages, info):
        if messages[-1].parts[-1].part_kind == "tool-return":
            returned = messages[-1].parts[-1].content
            yield f"checked:{len(returned)}"
            return
        user_parts = [
            str(part.content)
            for part in messages[-1].parts
            if part.part_kind == "user-prompt"
        ]
        seen_prompts.append(user_parts)
        yield {
            0: DeltaToolCall(
                name="get_trip_selections", json_args="{}", tool_call_id="check-sel"
            )
        }

    settings = Settings(database_url=pg_database(tmp_path / "sync.db"))
    agent = agent_module.create_agent(settings)
    with (
        agent.override(model=FunctionModel(stream_function=stream_model)),
        TestClient(app_factory(settings, agent)) as client,
    ):
        conversation_id = client.post("/api/conversations").json()["id"]

        async def seed():
            store = client.app.state.store
            await store.flyai.save(
                conversation_id,
                "hotels",
                "hotel",
                [
                    {"name": "西湖甲酒店", "price": "¥400"},
                    {"name": "西湖乙民宿", "price": "¥520"},
                ],
            )
            rows = await store.flyai.get_items(
                conversation_id, "hotel", ["hotels:1", "hotels:2"]
            )
            card = recommendation_card(
                HotelCard,
                {
                    "destination": "杭州",
                    "check_in": "2026-12-10",
                    "check_out": "2026-12-12",
                },
                [rows["hotels:1"], rows["hotels:2"]],
                ["靠近西湖", "安静舒适"],
            )
            await store.recommendations.save(conversation_id, "rec-1", "hotel", card)

        client.portal.call(seed)

        base = f"/api/conversations/{conversation_id}/recommendations/rec-1/items"
        res = client.put(f"{base}/hotels:1/adoption", json={"adopted": True})
        assert res.status_code == 200
        assert res.json() == {"adopted_item_ids": ["hotels:1"]}

        # Same group cannot select another item before cancelling.
        conflict = client.put(f"{base}/hotels:2/adoption", json={"adopted": True})
        assert conflict.status_code == 409

        def submit_body(msg_id: str, text: str):
            return {
                "id": conversation_id,
                "trigger": "submit-message",
                "messages": [
                    {
                        "id": msg_id,
                        "role": "user",
                        "parts": [{"type": "text", "text": text}],
                    }
                ],
            }

        reply = client.post(
            f"/api/conversations/{conversation_id}/chat",
            json=submit_body("user-1", "按我选好的酒店排行程"),
        )
        assert reply.status_code == 200
        assert "checked:1" in reply.text
        assert len(seen_prompts) == 1
        assert any("加入行程" in p and "西湖甲酒店" in p for p in seen_prompts[0])
        assert any(p == "按我选好的酒店排行程" for p in seen_prompts[0])

        # UI messages hide the injected context part and return recommendation adoptions.
        detail = client.get(f"/api/conversations/{conversation_id}").json()
        assert detail["recommendations"] == {"rec-1": ["hotels:1"]}
        user_msg = next(m for m in detail["messages"] if m["role"] == "user")
        assert [p["text"] for p in user_msg["parts"] if p["type"] == "text"] == [
            "按我选好的酒店排行程"
        ]

        # Sending another message without changes does not re-inject old changes.
        reply2 = client.post(
            f"/api/conversations/{conversation_id}/chat",
            json=submit_body("user-2", "谢谢"),
        )
        assert reply2.status_code == 200
        assert seen_prompts[1] == ["谢谢"]
