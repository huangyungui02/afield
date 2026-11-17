"""地图查询 Agent，仅挂载高德 MCP。"""

from pathlib import Path
from urllib.parse import urlencode

from pydantic_ai import Agent
from pydantic_ai.capabilities import MCP
from pydantic_ai.durable_exec.dbos import DBOSDurability
from pydantic_ai.models.openai import OpenAIResponsesModel, OpenAIResponsesModelSettings

from app.settings import Settings


def create_map_agent(
    model: OpenAIResponsesModel, settings: Settings
) -> Agent[None, str]:
    return Agent(
        model,
        name="地图助手",
        model_settings=OpenAIResponsesModelSettings(openai_reasoning_effort="medium"),
        instructions=Path(__file__)
        .with_name("prompts")
        .joinpath("map_instructions.md")
        .read_text(encoding="utf-8"),
        capabilities=[
            DBOSDurability(
                model_step_config={"preemptible": True},
                mcp_step_config={"preemptible": True},
                parallel_execution_mode="sequential",
            ),
            MCP(
                "https://mcp.amap.com/mcp?"
                + urlencode({"key": settings.amap_maps_api_key.get_secret_value()}),
                tool_prefix="amap",
            ),
        ],
    )
