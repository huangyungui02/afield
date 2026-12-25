"""旅行地图子 Agent 与高德地点缓存。"""

import asyncio
import json
from collections import deque
from functools import partial
from pathlib import Path
from urllib.parse import urlencode

from dbos import DBOS
from pydantic_ai import Agent, RunContext
from pydantic_ai.capabilities import MCP
from pydantic_ai.mcp import CallToolFunc, MCPToolset, ToolResult
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIResponsesModelSettings
from pydantic_ai_harness import ReportToolErrors, ToolBudgets
from pydantic_ai_harness.dbos import DBOSDurability

from app.db.amap import AmapPoiStore
from app.db.travel import TravelRun
from app.settings import Settings


@DBOS.step()
async def _cached_poi_instructions(
    cache: AmapPoiStore, ctx: RunContext[TravelRun]
) -> str | None:
    if pois := await cache.list(ctx.deps.travel_id):
        return "当前对话已核实的高德地点数据：\n" + json.dumps(pois, ensure_ascii=False)
    return None


def create_map_agent(
    model: Model, settings: Settings, cache: AmapPoiStore
) -> Agent[TravelRun, str]:
    rate_lock = asyncio.Lock()
    qps = settings.amap_mcp_qps
    starts: deque[float] = deque(maxlen=qps)

    async def process_tool_call(
        ctx: RunContext[TravelRun], call_tool: CallToolFunc, name: str, args: dict
    ) -> ToolResult:
        # 官方 MCP hook 在 DBOS 持久工具步骤内执行，恢复时复用同一次调用的结果。
        is_detail = name == "maps_search_detail"
        if is_detail:
            cached = await cache.get(ctx.deps.travel_id, args["id"])
            if cached is not None:
                return cached

        clock = asyncio.get_running_loop().time
        async with rate_lock:
            # 满额时等到最早一次调用移出一秒滑动窗口。
            if len(starts) == qps:
                while (delay := starts[0] + 1 - clock()) > 0:
                    await asyncio.sleep(delay)
            starts.append(clock())
        result = await call_tool(name, args)

        if (
            is_detail
            and isinstance(result, dict)
            and isinstance(poi_id := result.get("id"), str)
            and poi_id
        ):
            await cache.save(ctx.deps.travel_id, result)
        return result

    agent = Agent(
        model,
        name="map",
        description=(
            "通过高德地图核实具体地点详情、周边设施、行程点位的高德 POI ID，以及步行、骑行、驾车或公交地铁路线、换乘与预计耗时。"
            "委托时请写明城市、相关地点、交通方式、已知限制及需要核实的字段。"
        ),
        deps_type=TravelRun,
        model_settings=OpenAIResponsesModelSettings(openai_reasoning_effort="none"),
        instructions=Path(__file__)
        .with_name("prompts")
        .joinpath("map_instructions.md")
        .read_text(encoding="utf-8"),
        capabilities=[
            ToolBudgets(total=50),
            ReportToolErrors(),
            DBOSDurability(
                model_step_config={"preemptible": True},
                mcp_step_config={"preemptible": True},
            ),
            MCP(
                id="mcp.amap.com",
                local=MCPToolset(
                    "https://mcp.amap.com/mcp?"
                    + urlencode({"key": settings.amap_maps_api_key.get_secret_value()}),
                    id="mcp.amap.com",
                    include_instructions=False,
                    process_tool_call=process_tool_call,
                ),
                allowed_tools=[
                    "maps_text_search",
                    "maps_around_search",
                    "maps_search_detail",
                    "maps_direction_walking",
                    "maps_direction_bicycling",
                    "maps_direction_driving",
                    "maps_direction_transit_integrated",
                ],
                include_instructions=False,
                tool_prefix="amap",
            ),
        ],
    )
    agent.instructions(partial(_cached_poi_instructions, cache))
    return agent
