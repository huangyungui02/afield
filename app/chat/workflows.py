"""一轮旅行咨询由 DBOS 工作流持有，HTTP 请求只提交和订阅。"""

from dataclasses import replace
from uuid import uuid4

import logfire
from dbos import (
    DBOS,
    DBOSConfiguredInstance,
    PropagateOtelContext,
    SetEnqueueOptions,
    SetWorkflowID,
    error,
)
from fastapi import HTTPException
from pydantic_ai import Agent
from pydantic_ai.messages import ModelMessage, ModelRequest, UserPromptPart
from pydantic_ai.run import AgentRunResultEvent
from pydantic_ai.ui.vercel_ai import VercelAIAdapter
from pydantic_ai.ui.vercel_ai.request_types import SubmitMessage, TextUIPart

from app.db.travel import TravelRun, TravelStore
from app.models.preferences import Preferences
from app.models.questions import Questions
from app.settings import Settings

from .streams import STREAM, partial_messages, snapshot

QUEUE = "conversations"
ACTIVE = {"ENQUEUED", "PENDING", "DELAYED", "SUSPENDED"}
SELECTION_CONTEXT_PREFIX = "[行程选择更新]\n"


def _user_text(incoming: list[ModelMessage]) -> str:
    return "\n".join(
        str(part.content)
        for message in incoming
        for part in message.parts
        if not str(part.content).startswith(SELECTION_CONTEXT_PREFIX)
    )


@DBOS.dbos_class()
class Replies(DBOSConfiguredInstance):
    def __init__(
        self,
        agent: Agent[TravelRun, str | Questions],
        store: TravelStore,
        settings: Settings,
    ):
        super().__init__("afield")
        self.agent = agent
        self.store = store
        self.settings = settings

    async def latest(self, conversation_id: str):
        runs = await DBOS.list_workflows_async(
            workflow_id_prefix=f"{conversation_id}/reply/",
            name="Replies.execute",
            sort_desc=True,
            limit=1,
            load_output=True,
        )
        return runs[0] if runs else None

    async def outcome(self, conversation_id: str, fallback: str):
        run = await self.latest(conversation_id)
        if run is None:
            return "cancelled" if fallback == "running" else fallback
        if run.status == "SUCCESS":
            return run.output
        return {
            "ENQUEUED": "queued",
            "PENDING": "running",
            "CANCELLED": "cancelled",
        }.get(run.status, "failed")

    async def recovery(self, conversation_id: str):
        run = await self.latest(conversation_id)
        if run is None:
            return None
        baseline = await DBOS.get_event_async(
            run.workflow_id, "baseline", timeout_seconds=0
        )
        if baseline is None:
            # 尚未执行的排队回复也能立即显示用户输入。
            saved = await self.store.conversations.load_agent(conversation_id)
            body = SubmitMessage.model_validate_json(run.input["args"][2])
            adapter = VercelAIAdapter(self.agent, body, sdk_version=6)
            baseline = self.ui_messages([*saved.messages, *adapter.messages])
        records = await snapshot(f"{run.workflow_id}/generation")
        return {
            "run_id": run.workflow_id,
            "cursor": str(len(records)) if run.status in ACTIVE else None,
            "messages": baseline,
        }

    @staticmethod
    def ui_messages(messages):
        result = []
        for message in VercelAIAdapter.dump_messages(messages, sdk_version=6):
            dumped = message.model_dump(mode="json", by_alias=True, exclude_none=True)
            if dumped.get("role") == "user":
                dumped["parts"] = [
                    part
                    for part in dumped.get("parts", [])
                    if not (
                        part.get("type") == "text"
                        and isinstance(part.get("text"), str)
                        and part["text"].startswith(SELECTION_CONTEXT_PREFIX)
                    )
                ]
            result.append(dumped)
        return result

    async def submit(self, conversation_id, operation, payload):
        try:
            with (
                PropagateOtelContext(),
                SetWorkflowID(f"{conversation_id}/{operation}/{uuid4()}"),
                SetEnqueueOptions(deduplication_id=conversation_id),
            ):
                return await DBOS.enqueue_workflow_async(
                    QUEUE, self.execute, conversation_id, operation, payload
                )
        except error.DBOSQueueDeduplicatedError:
            raise HTTPException(409, "当前会话正在处理，请稍候") from None

    async def start(self, conversation_id: str, body: SubmitMessage):
        if not body.messages or body.messages[-1].role != "user":
            raise HTTPException(422, "请发送一条文本消息")
        latest = body.messages[-1]
        texts = [part.text for part in latest.parts if isinstance(part, TextUIPart)]
        if len(texts) != len(latest.parts) or not "\n".join(texts).strip():
            raise HTTPException(422, "请发送一条非空文本消息")
        body.messages = body.messages[-1:]
        handle = await self.submit(conversation_id, "reply", body.model_dump_json())
        return handle.workflow_id

    async def stop(self, conversation_id: str):
        run = await self.latest(conversation_id)
        if run is None or run.status not in ACTIVE:
            return
        with SetWorkflowID(f"{run.workflow_id}/stop"):
            handle = await DBOS.start_workflow_async(self.cancel_reply, run.workflow_id)
        await handle.get_result()

    @DBOS.workflow()
    async def cancel_reply(self, run_id: str):
        await DBOS.send_async(run_id, True, topic="stop")
        run = await DBOS.get_workflow_status_async(run_id)
        if run.status == "ENQUEUED":
            await DBOS.resume_workflow_async(run_id)
        execution = await DBOS.get_event_async(
            run_id, "execution", timeout_seconds=3600
        )
        if execution:
            await DBOS.cancel_workflow_async(execution)
        handle = await DBOS.retrieve_workflow_async(run_id)
        await handle.get_result()

    @DBOS.step()
    async def prepare(self, conversation_id: str, payload: str):
        saved = await self.store.conversations.load_agent(conversation_id)
        if saved is None:
            raise ValueError("会话不存在")
        body = SubmitMessage.model_validate_json(payload)
        adapter = VercelAIAdapter(self.agent, body, sdk_version=6)
        incoming = list(adapter.messages)
        changes = await self.store.recommendations.consume_changes(conversation_id)
        if changes and incoming and isinstance(incoming[-1], ModelRequest):
            context_part = UserPromptPart(
                content=(
                    f"{SELECTION_CONTEXT_PREFIX}"
                    "用户刚在推荐卡片上更新了以下行程选择：\n" + "\n".join(changes)
                )
            )
            incoming[-1] = replace(
                incoming[-1], parts=[context_part, *incoming[-1].parts]
            )
        conversation = await self.store.conversations.get(conversation_id)
        preferences = await self.store.preferences.get(conversation.user_id)
        return saved.conversation_id, saved.messages, incoming, preferences

    @DBOS.step()
    async def save(
        self, conversation_id: str, messages: list[ModelMessage], outcome: str
    ):
        # 重读后保存：即使业务提交后进程退出、DBOS 尚未记下步骤结果，重放也不会重复追加。
        saved = await self.store.conversations.load_agent(conversation_id)
        if saved is not None:
            await self.store.conversations.save_messages(
                conversation_id, saved, messages, outcome
            )

    @DBOS.step()
    async def rename_initial(self, conversation_id, incoming):
        await self.store.conversations.rename(
            conversation_id, _user_text(incoming)[:40]
        )

    @DBOS.step()
    async def title(self, conversation_id, text):
        await self.store.conversations.generate_title(
            self.agent.model, conversation_id, text
        )

    @DBOS.step(name="Replies.mutate")  # 保留已排队删除操作的持久步骤名。
    async def delete(self, conversation_id: str):
        await self.store.delete_conversation(conversation_id)

    @DBOS.workflow()
    async def generate(
        self,
        conversation_id: str,
        agent_conversation_id: str,
        messages: list[ModelMessage],
        run_id: str,
        preferences: Preferences,
    ):
        result = await self.agent.run(
            message_history=messages,
            conversation_id=agent_conversation_id,
            run_id=run_id,
            deps=TravelRun(conversation_id, preferences),
        )
        await DBOS.write_stream_async(
            STREAM, ("result", "result", AgentRunResultEvent(result))
        )
        return result.all_messages()

    @DBOS.step()
    async def partial_messages(self, execution_id: str, baseline):
        return partial_messages(await snapshot(execution_id), baseline)

    @DBOS.workflow()
    async def execute(self, conversation_id: str, operation: str, payload: str):
        if operation == "delete":
            return await self.delete(conversation_id)
        if operation != "reply":
            raise ValueError(f"不支持的会话操作：{operation}")
        try:
            agent_conversation_id, history, incoming, preferences = await self.prepare(
                conversation_id, payload
            )
            messages = [*history, *incoming]
            await DBOS.set_event_async("baseline", self.ui_messages(messages))
            await self.save(conversation_id, messages, "running")
            if not history:
                await self.rename_initial(conversation_id, incoming)
        except Exception:
            await DBOS.set_event_async("execution", "")
            raise
        if await DBOS.recv_async(topic="stop", timeout_seconds=0):
            await DBOS.set_event_async("execution", "")
            await self.save(conversation_id, messages, "cancelled")
            return "cancelled"
        with PropagateOtelContext(), SetWorkflowID(f"{DBOS.workflow_id}/generation"):
            execution = await DBOS.start_workflow_async(
                self.generate,
                conversation_id,
                agent_conversation_id,
                messages,
                DBOS.workflow_id,
                preferences,
            )
        await DBOS.set_event_async("execution", execution.workflow_id)
        try:
            completed = await execution.get_result()
        except error.DBOSAwaitedWorkflowCancelledError:
            partial = await self.partial_messages(execution.workflow_id, messages)
            await self.save(conversation_id, partial, "cancelled")
            return "cancelled"
        except Exception:
            logfire.exception("旅行回复执行失败")
            partial = await self.partial_messages(execution.workflow_id, messages)
            await self.save(conversation_id, partial, "failed")
            raise
        await self.save(conversation_id, completed, "completed")
        if not history:
            await self.title(conversation_id, _user_text(incoming))
        return "completed"
