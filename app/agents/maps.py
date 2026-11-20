"""地图 Agent，仅开放高德地点查询与路线规划 MCP 工具。"""

import json
import logging
import math
from asyncio import Semaphore
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from dbos import DBOS
from pydantic_ai import Agent, RunContext
from pydantic_ai.capabilities import MCP
from pydantic_ai.durable_exec.dbos import DBOSDurability
from pydantic_ai.mcp import CallToolFunc, MCPToolset, ToolResult
from pydantic_ai.models.openai import OpenAIResponsesModel, OpenAIResponsesModelSettings
from sqlalchemy.exc import SQLAlchemyError

from app.db.travel import TravelStore
from app.models.places import PlaceDetails
from app.settings import Settings

logger = logging.getLogger(__name__)


@DBOS.step()
async def load_map_context(store: TravelStore, conversation_id: str) -> list[dict]:
    """记录本次委托使用的地点快照，供工作流恢复时复用。"""
    try:
        return await store.places.list_details(conversation_id)
    except SQLAlchemyError:
        logger.warning("未能读取当前会话的地点详情")
        return []


def create_map_agent(
    model: OpenAIResponsesModel, settings: Settings
) -> Agent[TravelStore, str]:
    limiter = Semaphore(settings.amap_max_concurrent_calls)

    async def process_tool_call(
        ctx: RunContext[TravelStore],
        call_tool: CallToolFunc,
        name: str,
        arguments: dict[str, Any],
    ) -> ToolResult:
        async with limiter:
            result = await call_tool(name, arguments)
        if name == "maps_search_detail":
            assert ctx.conversation_id is not None
            try:
                detail = PlaceDetails.model_validate(result)
                if detail.id != arguments["id"]:
                    raise ValueError("地点详情 ID 与请求不符")
                longitude = latitude = None
                if detail.location is not None:
                    longitude, latitude = map(float, detail.location.split(","))
                    if not (
                        math.isfinite(longitude)
                        and math.isfinite(latitude)
                        and -180 <= longitude <= 180
                        and -90 <= latitude <= 90
                    ):
                        raise ValueError("地点坐标无效")
                await ctx.deps.places.save(
                    ctx.conversation_id,
                    {
                        **detail.model_dump(exclude={"location"}),
                        "longitude": longitude,
                        "latitude": latitude,
                    },
                    result,
                )
            except (ValueError, KeyError, TypeError, SQLAlchemyError):
                # 缓存是附加写入，解析或数据库失败不影响已成功的地图查询。
                # 不输出异常详情，避免原始响应或数据库连接信息进入日志。
                logger.warning("高德地点详情未能保存到缓存")
        return result

    map_agent = Agent(
        model,
        name="地图助手",
        deps_type=TravelStore,
        model_settings=OpenAIResponsesModelSettings(openai_reasoning_effort="medium"),
        instructions=Path(__file__)
        .with_name("prompts")
        .joinpath("map_instructions.md")
        .read_text(encoding="utf-8"),
        capabilities=[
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

    @map_agent.instructions(name="saved_places")
    async def saved_places(ctx: RunContext[TravelStore]) -> str | None:
        assert ctx.conversation_id is not None
        details = await load_map_context(ctx.deps, ctx.conversation_id)
        if details:
            return "本会话已保存的高德地点详情（JSON）：\n" + json.dumps(
                details, ensure_ascii=False
            )
        return None

    return map_agent
