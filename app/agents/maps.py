"""旅行地图子 Agent 及其独立会话。"""

from dataclasses import replace
from pathlib import Path
from urllib.parse import urlencode

from dbos import DBOS
from pydantic_ai import Agent, Conversation, RunContext
from pydantic_ai.capabilities import MCP, Hooks
from pydantic_ai.conversation_store import ConversationConflict
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import ModelMessage
from pydantic_ai.models import Model
from pydantic_ai.models.openai import OpenAIResponsesModelSettings
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.usage import UsageLimits
from pydantic_ai_harness import ReportToolErrors, ToolBudgets
from pydantic_ai_harness.dbos import DBOSDurability
from pydantic_ai_harness.sub_agents import SubAgent, SubAgents

from app.db.travel import TravelRun
from app.settings import Settings


@DBOS.step()
async def _load_history(deps: TravelRun) -> Conversation:
    return await deps.store.conversations.load_or_create_agent(deps.travel_id, "map")


@DBOS.step()
async def _save_history(
    deps: TravelRun, history: Conversation, run_id: str, messages: list[ModelMessage]
) -> None:
    try:
        await deps.store.conversations.save_agent(
            deps.travel_id, replace(history, messages=[*history.messages, *messages])
        )
    except ConversationConflict:
        # 恢复时业务提交可能已完成，但 DBOS 尚未记录步骤结果。
        latest = await deps.store.conversations.load_agent(deps.travel_id, "map")
        if latest is None or not any(m.run_id == run_id for m in latest.messages):
            raise


class MapAgent(Agent[TravelRun, str]):
    async def run(self, user_prompt=None, *, deps: TravelRun | None = None, **kwargs):
        if deps is None:
            raise ValueError("地图 Agent 运行需要 TravelRun 依赖。")
        history = await _load_history(deps)
        kwargs.update(
            conversation_id=history.conversation_id, message_history=history.messages
        )
        result = await super().run(user_prompt, deps=deps, **kwargs)
        await _save_history(deps, history, result.run_id, result.new_messages())
        return result


def map_delegation(
    map_agent: MapAgent,
) -> tuple[SubAgents[TravelRun], Hooks[TravelRun]]:
    async def sequence_delegation(
        _ctx: RunContext[TravelRun], tool_defs: list[ToolDefinition]
    ) -> list[ToolDefinition]:
        return [
            replace(tool, sequential=True) if tool.name == "delegate_task" else tool
            for tool in tool_defs
        ]

    # 在当前工作流中委托，地图 Agent 的模型和 MCP 调用各自使用 DBOS 步骤。
    return (
        SubAgents(
            agents=[
                SubAgent(
                    map_agent,
                    usage_limits=UsageLimits(request_limit=20),
                )
            ],
            forward_usage=False,
        ),
        Hooks(
            id="map_delegation",
            prepare_tools=sequence_delegation,
        ),
    )


def create_map_agent(model: Model, settings: Settings) -> MapAgent:
    return MapAgent(
        model,
        name="map",
        description="在制定或调整每日行程时，用高德核实地点、坐标和路线。",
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
