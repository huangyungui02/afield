"""验证官方组件之间的接线；不访问真实模型或旅游服务。"""

import asyncio
import json
import subprocess

import httpx2
import pytest
from auth_helpers import authenticate
from pg_database import pg_database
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
from app.db.tables import Hotel, Transport
from app.db.travel import TravelRun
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
    monkeypatch.setenv("TRAVEL_MODEL", "qwen3.8-flash")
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
    from pydantic_ai.durable_exec.dbos import DBOSDurability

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
            return ModelResponse(parts=[TextPart("车站到酒店：公交预计 30 分钟")])

        agent.model = FunctionModel(model)
        return agent

    monkeypatch.setattr(agent_module, "create_map_agent", offline_map_agent)

    def offline_agent(*args, **kwargs):
        agent = create_agent(*args, **kwargs)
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
        "AMAP_JSAPI_KEY",
        "AMAP_JSAPI_SECURITY_CODE",
        "QWEATHER_API_HOST",
        "QWEATHER_API_KEY",
    ],
)
def test_missing_service_settings(monkeypatch, name):
    monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError, match=name):
        agent_module.Settings(_env_file=None)


@pytest.mark.parametrize("name", ["AMAP_JSAPI_KEY", "AMAP_JSAPI_SECURITY_CODE"])
@pytest.mark.parametrize("value", ["", "   "])
def test_blank_jsapi_credentials_prevent_startup(monkeypatch, app_factory, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=name):
        app_factory()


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
    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        trip = await create_travel(store)
        travel = await store.conversations.load_agent(trip.id)
        result = await agent.run(
            "检查旅行工具链",
            deps=TravelRun(store, trip.id),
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
    assert result.usage.requests == 7


@pytest.mark.anyio
async def test_map_delegation_continues_only_its_own_travel_history(
    configured, tmp_path, store_factory, create_travel
):

    def model(messages, info):
        if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
            return ModelResponse(parts=[TextPart("查询完成")])
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "delegate_task", {"agent_name": "map", "task": "核实公交路线"}
                )
            ]
        )

    store = await store_factory(tmp_path / "map-history")
    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        first = await create_travel(store)
        second = await create_travel(store)
        for trip in (first, first, second):
            travel = await store.conversations.load_agent(trip.id)
            await agent.run(
                "主会话的消息",
                deps=TravelRun(store, trip.id),
                conversation_id=travel.conversation_id,
            )

    assert len(configured) == 5
    for index, expected in ((0, 0), (2, 1), (3, 0)):
        messages, _ = configured[index]
        assert "主会话的消息" not in repr(messages)
        assert (
            sum(
                isinstance(part, ToolReturnPart)
                for message in messages
                for part in message.parts
            )
            == expected
        )
    history = await store.conversations.load_agent(first.id, "map")
    assert history is not None
    assert len({message.run_id for message in history.messages}) == 2
    await store.delete_conversation(first.id)
    assert await store.conversations.load_agent(first.id, "map") is None
    assert await store.conversations.load_agent(second.id, "map") is not None


def test_main_agent_has_no_amap_tools(configured):
    def model(messages, info):
        assert all(not tool.name.startswith("amap_") for tool in info.function_tools)
        return ModelResponse(parts=[TextPart("测试完成")])

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        assert agent.run_sync("杭州天气如何").output == "测试完成"
    assert configured == []


@pytest.mark.parametrize(
    "outcome", ["forecast", "first_match", "missing", "upstream_error"]
)
def test_weather_lookup(configured, monkeypatch, outcome):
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

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        assert agent.run_sync("朝阳区天气如何").output == "测试完成"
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
        assert agent.run_sync("检查工具限制").output == "已拒绝"


@pytest.mark.parametrize(
    "outcome",
    [
        "command_failed",
        "timeout",
        "cli_not_found",
        "invalid_json",
        "json_list",
        "query_failed",
    ],
)
def test_flyai_execution_errors(configured, monkeypatch, outcome):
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
        elif outcome in {"invalid_json", "json_list"}:
            assert result["error"] == "invalid_response"
        else:
            assert result["error"] == outcome
        if outcome == "query_failed":
            assert result["status"] == 1
        return ModelResponse(parts=[TextPart("已说明查询失败")])

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        assert agent.run_sync("查询酒店").output == "已说明查询失败"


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
                    "mainPic": "https://example.com/changping.jpg",
                    "description": "沿木栈道走进峡谷。",
                    "longitude": "102.859271",
                    "latitude": "31.012171",
                    "ticketInfo": {"price": "¥90", "commissionMoneyYuan": "0.00"},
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
                    json_args='{"poi":{"poi_id":"00123","reason":"适合想看雪山的人"}}',
                    tool_call_id="recommend",
                )
            }
        else:
            yield "推荐完成"

    agent = agent_module.create_agent()
    with (
        agent.override(model=FunctionModel(stream_function=stream_model)),
        TestClient(
            app_factory(
                Settings(database_url=pg_database(tmp_path / "test.db")), agent
            ),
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
        assert received[0] == result
        card = next(
            event["output"]
            for line in response.text.splitlines()
            if line.startswith("data: ")
            and line != "data: [DONE]"
            and (event := json.loads(line[6:])).get("type") == "tool-output-available"
            and event.get("toolCallId") == "recommend"
        )
        assert card == {
            "poi_id": "00123",
            "name": "四姑娘山长坪沟景区",
            "image_url": "https://example.com/changping.jpg",
            "reason": "适合想看雪山的人",
        }
        details = client.get(f"/api/conversations/{conversation_id}/pois/00123")
        assert details.status_code == 200
        assert details.json()["description"] == "沿木栈道走进峡谷。"
        assert details.json()["longitude"] == 102.859271
        assert details.json()["latitude"] == 31.012171
        assert details.json()["ticket"] == {
            "name": None,
            "price": "¥90",
            "price_date": None,
        }
        other = client.post("/api/conversations").json()["id"]
        assert client.get(f"/api/conversations/{other}/pois/00123").status_code == 404
        authenticate(client, "another-traveler")
        assert (
            client.get(f"/api/conversations/{conversation_id}/pois/00123").status_code
            == 404
        )


def test_ios_cors(app_factory, configured, tmp_path):
    settings = Settings(
        database_url=pg_database(tmp_path / "test.db"),
        cors_origins=["capacitor://localhost"],
    )
    with TestClient(app_factory(settings)) as client:
        for method in ["GET", "POST", "PATCH", "DELETE"]:
            response = client.options(
                "/api/conversations",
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


def test_web_allows_more_than_50_model_requests(
    app_factory, configured, monkeypatch, tmp_path
):
    requests = 0
    monkeypatch.setattr(
        tools.subprocess,
        "run",
        lambda command, **_: subprocess.CompletedProcess(
            command, 0, '{"status": 0, "data": {"itemList": []}}', ""
        ),
    )

    async def stream_model(messages, info):
        nonlocal requests
        requests += 1
        if requests <= 50:
            yield {
                0: DeltaToolCall(
                    name="call_flyai",
                    json_args='{"args": ["search-poi", "--query", "西湖"]}',
                    tool_call_id=f"call-{requests}",
                )
            }
        else:
            yield "超过50次请求后正常完成"

    agent = agent_module.create_agent()

    with (
        agent.override(model=FunctionModel(stream_function=stream_model)),
        TestClient(
            app_factory(
                Settings(database_url=pg_database(tmp_path / "test.db")), agent
            ),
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
    assert "超过50次请求后正常完成" in response.text
    assert requests == 51


def test_settings_dotenv_and_environment(monkeypatch, tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DASHSCOPE_API_KEY=file-secret\nAMAP_MAPS_API_KEY=file-map-key\n"
        "AMAP_JSAPI_KEY=file-jsapi-key\nAMAP_JSAPI_SECURITY_CODE=file-jsapi-code\n"
        "TRAVEL_MODEL=qwen3.8-flash\nFLYAI_API_KEY=file-flyai-key\n"
        "QWEATHER_API_HOST=weather.example\nQWEATHER_API_KEY=file-weather-key\n"
    )
    for name in [
        "DASHSCOPE_API_KEY",
        "AMAP_MAPS_API_KEY",
        "AMAP_JSAPI_KEY",
        "AMAP_JSAPI_SECURITY_CODE",
        "TRAVEL_MODEL",
        "FLYAI_API_KEY",
        "QWEATHER_API_HOST",
        "QWEATHER_API_KEY",
    ]:
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=env_file)
    assert settings.dashscope_api_key.get_secret_value() == "file-secret"
    assert settings.amap_jsapi_key.get_secret_value() == "file-jsapi-key"
    assert settings.amap_jsapi_security_code.get_secret_value() == "file-jsapi-code"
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
        "model": "qwen3.8-flash",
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
            agent = agent_module.create_agent()
            if streaming:
                async with agent.run_stream("测试网页工具配置") as result:
                    assert await result.get_output() == "测试完成"
            else:
                assert (await agent.run("测试网页工具配置")).output == "测试完成"

    asyncio.run(run())
    body = captured[0]
    assert body["model"] == "qwen3.8-flash"
    assert body["reasoning"]["effort"] == "medium"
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
    agent = agent_module.create_agent()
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
    trip = await create_travel(store)
    saved = await store.conversations.load_agent(trip.id)
    deps = TravelRun(store, trip.id)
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
        await store.conversations.save(saved)
        saved = await store.conversations.load_agent(trip.id)
        resumed = await agent.run("酒店还没买", conversation=saved, deps=deps)
        assert resumed.output == summary
        assert any(
            isinstance(part, CompactionPart) and part.content == summary
            for message in requests[-1]
            for part in message.parts
        )


@pytest.mark.parametrize(
    "invalid",
    [
        None,
        [],
        [
            {
                "name": "酒店",
                "description": "说明",
                "purchase_url": "javascript:alert(1)",
            }
        ],
    ],
)
@pytest.mark.anyio
async def test_present_products_continues_conversation(
    configured, invalid, tmp_path, store_factory
):
    from app.models.products import Product

    requests = 0
    product = {
        "name": "测试酒店",
        "description": "近景区",
        "purchase_url": "https://example.com/hotel",
    }

    def model(messages, info):
        nonlocal requests
        requests += 1
        assert "present_products" in {tool.name for tool in info.function_tools}
        if requests == 1:
            return ModelResponse(
                parts=[
                    TextPart("推荐这家酒店："),
                    ToolCallPart(
                        "present_products",
                        {"products": [product] if invalid is None else invalid},
                    ),
                ]
            )
        result = next(p for p in messages[-1].parts if isinstance(p, ToolReturnPart))
        if invalid is None:
            assert result.content == [Product.model_validate(product)]
        else:
            assert result.outcome == "retried"
        return ModelResponse(parts=[TextPart("你希望再比较一下吗？")])

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        store = await store_factory(tmp_path / "products.db")
        assert (
            await agent.run(
                "推荐酒店",
                deps=TravelRun(store, "products-test"),
                conversation_id="model-history",
            )
        ).output == "你希望再比较一下吗？"
        assert len(await store.products.list("products-test")) == (
            1 if invalid is None else 0
        )
    assert requests == 2


@pytest.mark.anyio
@pytest.mark.parametrize("kind", ["train", "flight"])
async def test_flyai_transport_resolves_complete_options_by_id(
    kind, configured, monkeypatch, tmp_path, store_factory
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
                    "adultPrice": "¥1,200.50 起",
                    **({"ticketPrice": "1200.50"} if kind == "flight" else {}),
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
                {**item, "option_id": f"search_abc:{index}"}
                for index, item in enumerate(response["data"]["itemList"], start=1)
            ]
            part = ToolCallPart(
                tool_name,
                {
                    "departure_city": "用户的出发地点",
                    "arrival_city": "用户的目的地",
                    "departure_date": "2026-12-01",
                    "options": [
                        {"option_id": "search_abc:3"},
                        {"option_id": "search_abc:2"},
                    ],
                },
            )
        else:
            card = returned[1]
            assert isinstance(card, card_type)
            payload = card.model_dump(mode="json")
            tickets = payload.pop("options")
            assert payload == {
                "departure_city": "用户的出发地点",
                "arrival_city": "用户的目的地",
                "departure_date": "2026-12-01",
            }
            direct_ticket, bundle = tickets
            assert direct_ticket["option_id"] == "search_abc:3"
            assert direct_ticket["price"] == "待定"
            assert set(bundle) == {"option_id", "journeys", "price", "purchase_url"}
            assert bundle["option_id"] == "search_abc:2"
            assert bundle["price"] == (
                "1200.50" if kind == "flight" else "¥1,200.50 起"
            )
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

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        result = await agent.run("比较交通方案", deps=TravelRun(store, "trip"))
    assert result.output == "推荐完成"

    items = response["data"]["itemList"]
    expected = [
        {**item, "option_id": f"search_abc:{index}"}
        for index, item in enumerate(items, start=1)
    ]
    assert (
        await store.transport.save("trip", "search_abc", kind, items[::-1] * 2)
        == expected
    )
    assert await store.transport.save("trip", "search_abc", kind, []) == expected
    assert await store.transport.save("trip", "search_empty", kind, []) == []
    async with AsyncSession(store.engine) as session:
        rows = await session.scalars(select(Transport).order_by(Transport.id))
        assert [(row.id, row.type, row.raw_data) for row in rows] == [
            (option["option_id"], kind, item) for option, item in zip(expected, items)
        ]

    assert await store.transport.get_options("other-trip", kind, ["search_abc:2"]) == {}
    other_kind = "train" if kind == "flight" else "flight"
    assert await store.transport.get_options("trip", other_kind, ["search_abc:2"]) == {}
    await store.delete_conversation("trip")
    assert await store.transport.get_options("trip", kind, ["search_abc:2"]) == {}


@pytest.mark.anyio
async def test_flyai_hotel_search_persists_cards(
    configured, monkeypatch, tmp_path, store_factory
):
    store = await store_factory(tmp_path / "hotels.db")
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

    def execute(command, **kwargs):
        assert command[:2] == ["flyai", "search-hotel"]
        return subprocess.CompletedProcess(command, 0, json.dumps(response), "")

    monkeypatch.setattr(tools.subprocess, "run", execute)

    def model(messages, info):
        tool_defs = {tool.name: tool for tool in info.function_tools}
        assert "present_products" in tool_defs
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
                        "search-hotel",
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
                        {**item, "option_id": f"find-hotels:{item['shId']}"}
                        for item in response["data"]["itemList"]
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
                        {"option_id": "find-hotels:001", "reason": "适合到西湖散步"},
                        {"option_id": "find-hotels:002", "reason": "另一个住宿选择"},
                    ],
                },
            )
        else:
            group = returned[1].model_dump(mode="json")
            assert group["destination"] == "杭州"
            assert group["check_in"] == "2026-12-04"
            assert group["check_out"] == "2026-12-06"
            first, second = group["options"]
            assert first == {
                "snapshot_id": "find-hotels:001",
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

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(model)):
        result = await agent.run(
            "推荐西湖附近的住宿",
            deps=TravelRun(store, "hotel-test"),
            conversation_id="model-history",
        )
    assert result.output == "推荐完成"
    hotel = await store.hotels.get("hotel-test", "find-hotels:001")
    assert hotel is not None
    assert hotel.raw_data == response["data"]["itemList"][1]
    unshown = await store.hotels.get("hotel-test", "find-hotels:003")
    assert unshown is not None
    assert unshown.raw_data == response["data"]["itemList"][2]
    await store.hotels.save(
        "hotel-test",
        "later-hotels",
        [{"shId": "001", "name": "测试民宿", "price": "¥680"}],
    )
    assert (await store.hotels.get("hotel-test", "find-hotels:001")).raw_data[
        "price"
    ] == "¥513"
    assert (await store.hotels.get("hotel-test", "later-hotels:001")).raw_data[
        "price"
    ] == "¥680"
    async with AsyncSession(store.engine) as session, session.begin():
        session.add(
            Hotel(
                conversation_id="hotel-test",
                id="old-search:001",
                fetched_at=hotel.fetched_at,
                raw_data={"item": hotel.raw_data, "stay": {"check_in": "2026-12-04"}},
            )
        )
    old_details = await get_hotel("hotel-test", "old-search:001", store)
    assert old_details.price == "¥513"
    assert "stay" not in old_details.model_dump()
    assert await store.hotels.get("other-trip", "find-hotels:001") is None
    await store.delete_conversation("hotel-test")
    assert await store.hotels.get("hotel-test", "find-hotels:001") is None
