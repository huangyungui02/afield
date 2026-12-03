"""独立进程恢复测试：只有官方离线模型和本地工具，不访问网络。"""

import json
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pg_database import pg_database

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anyio
from dbos import DBOS
from mcp.types import Tool
from pydantic_ai import Agent
from pydantic_ai.capabilities import SetToolMetadata
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import (
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from pydantic_ai_harness.dbos import DBOSDurability
from pydantic_ai_harness.sub_agents import SubAgent, SubAgents
from starlette.testclient import TestClient
from test_server import request

from app.agents.maps import create_map_agent
from app.agents.tools import TravelTools
from app.chat.streams import record_events
from app.db.travel import TravelRun
from app.main import create_app
from app.settings import Settings

folder = Path(sys.argv[1])


async def model(messages, info):
    results = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
    with (folder / "model-calls").open("a") as log:
        log.write("response\n" if results else "tool\n")
    if not results:
        yield {
            0: DeltaToolCall(
                name="call_flyai",
                json_args='{"args":["search-poi","--query","地点 0"]}',
                tool_call_id="query-0",
            ),
            1: DeltaToolCall(
                name="call_flyai",
                json_args='{"args":["search-poi","--query","地点 1"]}',
                tool_call_id="query-1",
            ),
            2: DeltaToolCall(
                name="delegate_task",
                json_args=json.dumps({"agent_name": "map", "task": "place-0"}),
                tool_call_id="map-0",
            ),
            3: DeltaToolCall(
                name="delegate_task",
                json_args=json.dumps({"agent_name": "map", "task": "place-1"}),
                tool_call_id="map-1",
            ),
        }
        return
    first, second, first_map, second_map = results
    assert [p.content["data"]["itemList"] for p in (first, second)] == [
        [{"name": "地点 0", "item_id": "query-0:1"}],
        [{"name": "地点 1", "item_id": "query-1:1"}],
    ]
    assert [(p.tool_call_id, p.content) for p in (first_map, second_map)] == [
        ("map-0", "已核实 place-0"),
        ("map-1", "已核实 place-1"),
    ]
    if not (folder / "release").exists():
        yield "中断前的部分输出。"
        (folder / "started").touch()
        while not (folder / "release").exists():
            await anyio.sleep(0.02)
    yield "恢复后的完整答复。"


def create_travel_agent(map_agent):
    return Agent(
        FunctionModel(
            lambda messages, info: ModelResponse(parts=[TextPart("恢复测试")]),
            stream_function=model,
        ),
        name="recovery-test",
        deps_type=TravelRun,
        capabilities=[
            SubAgents(agents=[SubAgent(map_agent)], forward_usage=False),
            SetToolMetadata(tools=["delegate_task"], dbos={"child_workflow": {}}),
            DBOSDurability(
                event_stream_handler=record_events,
                model_step_config={"preemptible": True},
            ),
        ],
    )


def run_flyai(command, **kwargs):
    """离线 CLI，要求第二个查询在第一个完成前开始。"""
    name = command[-1]
    second_started = folder / "second-tool-started"
    if name == "地点 0":
        deadline = time.monotonic() + 5
        while not second_started.exists():
            assert time.monotonic() < deadline, "第二个飞猪查询未并发启动"
            time.sleep(0.02)
    else:
        second_started.touch()
    with (folder / "tool-calls").open("a") as log:
        log.write(f"{name}\n")
    stdout = json.dumps({"status": 0, "data": {"itemList": [{"name": name}]}})
    return subprocess.CompletedProcess(command, 0, stdout, "")


class OfflineMapToolset(MCPToolset):
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def list_tools(self):
        return [
            Tool(
                name="maps_search_detail",
                inputSchema={
                    "type": "object",
                    "properties": {"id": {"type": "string"}},
                    "required": ["id"],
                },
            )
        ]

    async def direct_call_tool(self, name, args, **kwargs):
        place_id = args["id"]
        if place_id == "place-0":
            with anyio.fail_after(10):
                while (
                    not (folder / "place-1-ready").exists()
                    or not (folder / "place-2-ready").exists()
                ):
                    await anyio.sleep(0.02)
            if (folder / "pause-map").exists():
                (folder / "map-started").touch()
                while not (folder / "release").exists():
                    await anyio.sleep(0.02)
        elif place_id == "place-2":
            (folder / "place-2-ready").touch()
        with (folder / "map-tool-calls").open("a") as log:
            log.write(f"{place_id}\n")
        (folder / f"{place_id}-workflow").write_text(DBOS.workflow_id)
        return {"id": place_id, "name": place_id}


def map_model(messages, info):
    place = next(
        p.content for m in messages for p in m.parts if isinstance(p, UserPromptPart)
    )
    places = (place, "place-2") if place == "place-0" else (place,)
    results = [p for m in messages for p in m.parts if isinstance(p, ToolReturnPart)]
    if not results:
        return ModelResponse(
            parts=[
                ToolCallPart("amap_maps_search_detail", {"id": place_id}, place_id)
                for place_id in places
            ]
        )
    assert [(p.tool_call_id, p.content["id"]) for p in results] == [
        (place_id, place_id) for place_id in places
    ]
    if place == "place-1":
        (folder / "place-1-ready").touch()
    return ModelResponse(parts=[TextPart(f"已核实 {place}")])


settings = Settings(
    _env_file=None,
    jwt_secret_key="offline-signing-key-for-tests-only-32",
    initial_username="offline",
    initial_password="offline-test-password",
    DASHSCOPE_API_KEY="test",
    AMAP_MAPS_API_KEY="test",
    AMAP_JSAPI_KEY="test-jsapi-key",
    AMAP_JSAPI_SECURITY_CODE="test-jsapi-security-code",
    QWEATHER_API_HOST="weather.example",
    QWEATHER_API_KEY="test-weather-key",
    database_url=pg_database(folder / "travel.db"),
    logfire_token="",
)


def create_offline_agent(settings, store):
    with patch("app.agents.maps.MCPToolset", OfflineMapToolset):
        map_agent = create_map_agent(
            FunctionModel(map_model), settings, store.amap_pois
        )
    agent = create_travel_agent(map_agent)
    TravelTools(store, settings).register_tools(agent)
    return agent


with (
    patch("app.main.Settings", return_value=settings),
    patch("app.main.create_agent", side_effect=create_offline_agent),
):
    backend = create_app()

cli = SimpleNamespace(run=run_flyai, TimeoutExpired=subprocess.TimeoutExpired)
with patch("app.agents.tools.subprocess", cli), TestClient(backend) as client:
    from auth_helpers import authenticate

    authenticate(client)
    if not (folder / "cid").exists():
        from pydantic_ai.ui.vercel_ai.request_types import SubmitMessage

        cid = client.post("/api/conversations").json()["id"]
        (folder / "cid").write_text(cid)
        client.portal.call(
            backend.state.replies.start,
            cid,
            SubmitMessage.model_validate(request("恢复旅行")),
        )
    else:
        cid = (folder / "cid").read_text()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if (folder / "shutdown").exists():
            break
        detail = client.get(f"/api/conversations/{cid}").json()
        if detail["summary"]["outcome"] == "completed" and detail["messages"]:
            store = backend.state.store
            for place_id in ("place-0", "place-1", "place-2"):
                assert client.portal.call(store.amap_pois.get, cid, place_id) == {
                    "id": place_id,
                    "name": place_id,
                }
            assert (
                client.portal.call(store.conversations.load_agent, cid, "map") is None
            )
            replay = client.get(f"/api/conversations/{cid}/chat/stream")
            (folder / "replay").write_text(replay.text)
            (folder / "done").write_text(json.dumps(detail, ensure_ascii=False))
            break
        time.sleep(0.05)
    else:
        raise RuntimeError("恢复测试超时")
