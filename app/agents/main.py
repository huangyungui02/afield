"""旅行 Agent 的模型、能力与工具装配。"""

from pathlib import Path
from urllib.parse import urlencode

from pydantic_ai import Agent, ToolOutput
from pydantic_ai.capabilities import MCP, WebSearch
from pydantic_ai.durable_exec.dbos import DBOSDurability
from pydantic_ai.models.openai import OpenAIResponsesModel, OpenAIResponsesModelSettings
from pydantic_ai.providers.alibaba import AlibabaProvider
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness import Skills
from pydantic_ai_harness.compaction import SummarizingCompaction, drain_summary_events

from app.chat.streams import record_events
from app.db.travel import TravelStore
from app.models.arrangements import TravelArrangements
from app.models.questions import Questions
from app.settings import Settings

from .maps import create_map_agent
from .tools import present_arrangements, register_tools


def create_agent(
    settings: Settings | None = None,
) -> Agent[TravelStore, str | TravelArrangements | Questions]:
    settings = settings or Settings()
    model = OpenAIResponsesModel(
        settings.travel_model,
        provider=AlibabaProvider(
            api_key=settings.dashscope_api_key.get_secret_value(),
            base_url=settings.dashscope_base_url,
        ),
    )
    map_agent = create_map_agent(model, settings)
    agent = Agent(
        model,
        name="出走 Outset",
        deps_type=TravelStore,
        output_type=[
            str,
            ToolOutput(present_arrangements, name="present_arrangements"),
            ToolOutput(Questions, name="ask_question"),
        ],
        end_strategy="early",
        model_settings=OpenAIResponsesModelSettings(openai_reasoning_effort="medium"),
        instructions=Path(__file__)
        .with_name("prompts")
        .joinpath("instructions.md")
        .read_text(encoding="utf-8"),
        capabilities=[
            DBOSDurability(
                event_stream_handler=record_events,
                model_step_config={"preemptible": True},
                mcp_step_config={"preemptible": True},
            ),
            SummarizingCompaction(
                max_tokens=settings.compact_max_tokens,
                keep_messages=12,
                model_settings=OpenAIResponsesModelSettings(
                    openai_reasoning_effort="medium",
                ),
                event_stream_handler=drain_summary_events,
                instructions=Path(__file__)
                .with_name("prompts")
                .joinpath("summary_instructions.md")
                .read_text(encoding="utf-8"),
            ),
            MCP(
                "https://mcp.amap.com/mcp?"
                + urlencode({"key": settings.amap_maps_api_key.get_secret_value()}),
                allowed_tools=["maps_weather"],
                tool_prefix="amap",
            ),
            WebSearch(),
            Skills(
                "skills",
                include=["flyai"],
                workspace=LocalWorkspaceBackend(Path(__file__).parent),
                read_files=True,
            ),
        ],
    )

    register_tools(agent, map_agent, settings)
    return agent
