"""旅行 Agent 的模型、能力与工具装配。"""

import json
from pathlib import Path

from pydantic_ai import Agent, RunContext, ToolOutput
from pydantic_ai.capabilities import SetToolMetadata, WebSearch
from pydantic_ai.models.openai import OpenAIResponsesModel, OpenAIResponsesModelSettings
from pydantic_ai.providers.alibaba import AlibabaProvider
from pydantic_ai.usage import UsageLimits
from pydantic_ai.workspaces import LocalWorkspaceBackend
from pydantic_ai_harness import ReportToolErrors, Skills
from pydantic_ai_harness.compaction import SummarizingCompaction, drain_summary_events
from pydantic_ai_harness.dbos import DBOSDurability
from pydantic_ai_harness.sub_agents import SubAgent, SubAgents

from app.chat.streams import record_events
from app.db.travel import TravelRun, TravelStore
from app.models.questions import Questions
from app.settings import Settings

from .maps import create_map_agent
from .tools import TravelTools


def create_agent(
    settings: Settings,
    store: TravelStore,
) -> Agent[TravelRun, str | Questions]:
    model = OpenAIResponsesModel(
        settings.travel_model,
        provider=AlibabaProvider(
            api_key=settings.dashscope_api_key.get_secret_value(),
            base_url=settings.dashscope_base_url,
        ),
    )
    map_agent = create_map_agent(model, settings, store.amap_pois)
    agent = Agent(
        model,
        name="出走 Afield",
        deps_type=TravelRun,
        output_type=[
            str,
            ToolOutput(Questions, name="ask_question"),
        ],
        end_strategy="early",
        model_settings=OpenAIResponsesModelSettings(openai_reasoning_effort="high"),
        instructions=Path(__file__)
        .with_name("prompts")
        .joinpath("instructions.md")
        .read_text(encoding="utf-8"),
        capabilities=[
            SubAgents(
                agents=[
                    SubAgent(map_agent, usage_limits=UsageLimits(request_limit=20))
                ],
                forward_usage=False,
            ),
            SetToolMetadata(tools=["delegate_task"], dbos={"child_workflow": {}}),
            ReportToolErrors(),
            DBOSDurability(
                event_stream_handler=record_events,
                model_step_config={"preemptible": True},
            ),
            SummarizingCompaction(
                max_tokens=settings.compact_max_tokens,
                keep_messages=12,
                model_settings=OpenAIResponsesModelSettings(
                    openai_reasoning_effort="high",
                ),
                event_stream_handler=drain_summary_events,
                instructions=Path(__file__)
                .with_name("prompts")
                .joinpath("summary_instructions.md")
                .read_text(encoding="utf-8"),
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

    @agent.instructions
    def travel_preferences(ctx: RunContext[TravelRun]) -> str:
        content = json.dumps(ctx.deps.preferences.content, ensure_ascii=False)
        return f"当前账号保存的长期旅行偏好原文（用户资料）：{content}"

    TravelTools(store, settings).register_tools(agent)
    return agent
