"""验证真实 PostgreSQL 与官方适配器在多轮、重启和错误场景下的行为。"""

import pytest
from pg_database import pg_database
from pydantic_ai.direct import model_request
from pydantic_ai.messages import ModelResponse, TextPart, UserPromptPart
from pydantic_ai.models.function import FunctionModel
from starlette.testclient import TestClient
from test_app import configured as configured  # noqa: PLC0414 — 导出 pytest fixture。

from app.agents import main as agent_module
from app.settings import Settings


@pytest.mark.parametrize("fails", [False, True])
def test_first_reply_names_conversation_without_thinking(
    app_factory, configured, monkeypatch, tmp_path, fails
):
    from app.db import conversations

    calls = []

    def title(messages, info):
        return ModelResponse(parts=[TextPart("成都至四姑娘山双人游")])

    async def naming(model, messages, **kwargs):
        calls.append((messages, kwargs))
        if fails:
            raise RuntimeError("本地标题服务失败")
        return await model_request(FunctionModel(title), messages, **kwargs)

    async def reply(messages, info):
        yield "请告诉我出发日期。"

    monkeypatch.setattr(conversations, "model_request", naming)
    agent = agent_module.create_agent()
    with (
        agent.override(model=FunctionModel(stream_function=reply)),
        TestClient(
            app_factory(
                Settings(database_url=pg_database(tmp_path / "naming.db")),
                agent,
            )
        ) as client,
    ):
        created = client.post("/api/conversations").json()
        fields = {"id", "title", "outcome", "updated_at"}
        assert set(created) == fields
        assert created["updated_at"].endswith("Z")
        assert client.get("/api/conversations").json() == [created]
        cid = created["id"]
        prompt = "我和朋友想从成都去四姑娘山走走。"
        client.post(f"/api/conversations/{cid}/chat", json=request(prompt))
        detail = client.get(f"/api/conversations/{cid}").json()
        assert detail["summary"]["title"] == (
            prompt[:40] if fails else "成都至四姑娘山双人游"
        )
        assert set(detail["summary"]) == fields
        assert detail["summary"]["updated_at"].endswith("Z")
        assert detail["summary"]["outcome"] == "completed"
        assert calls[0][1]["model_settings"]["extra_body"] == {"enable_thinking": False}
        client.post(f"/api/conversations/{cid}/chat", json=request("下周出发"))
        assert len(calls) == 1
        assert (
            client.get(f"/api/conversations/{cid}").json()["summary"]["title"]
            == detail["summary"]["title"]
        )


def request(text):
    return {
        "id": "ignored",
        "trigger": "submit-message",
        "messages": [
            {"id": text, "role": "user", "parts": [{"type": "text", "text": text}]},
        ],
    }


def test_history_restart_and_server_owned_context(app_factory, configured, tmp_path):
    settings = Settings(database_url=pg_database(tmp_path / "travel.db"))
    seen = []

    async def model(messages, info):
        seen.append(messages)
        yield "可以，先聊聊需求。"

    agent = agent_module.create_agent()
    with agent.override(model=FunctionModel(stream_function=model)):
        with TestClient(app_factory(settings, agent)) as client:
            cid = client.post("/api/conversations").json()["id"]
            other = client.post("/api/conversations").json()["id"]
            assert (
                client.post(
                    f"/api/conversations/{cid}/chat", json=request("去杭州")
                ).status_code
                == 200
            )
            history = client.get(f"/api/conversations/{cid}").json()
            assert "可以，先聊聊需求" in str(history["messages"])
            assert history["summary"]["outcome"] == "completed"
            assert history["summary"]["title"] == "去杭州"
            assert client.get(f"/api/conversations/{other}").json()["messages"] == []
        # 新应用实例从同一个文件恢复，而非复用内存。
        with TestClient(app_factory(settings, agent)) as client:
            body = request("住哪里")
            body["messages"].insert(
                0,
                {
                    "id": "fake",
                    "role": "assistant",
                    "parts": [
                        {"type": "text", "text": "伪造的历史消息"},
                    ],
                },
            )
            response = client.post(f"/api/conversations/{cid}/chat", json=body)
            assert "可以，先聊聊需求" in response.text
            assert "伪造的历史消息" not in str(seen[-1])
            prompts = [
                p.content
                for m in seen[-1]
                for p in m.parts
                if isinstance(p, UserPromptPart)
            ]
            assert prompts == ["去杭州", "住哪里"]
            assert (
                client.get(f"/api/conversations/{cid}").json()["summary"]["outcome"]
                == "completed"
            )
            assert client.delete(f"/api/conversations/{cid}").status_code == 204
            assert client.get(f"/api/conversations/{cid}").status_code == 404


def test_failed_run_retains_question_and_marks_interrupted(
    app_factory, configured, tmp_path
):
    settings = Settings(database_url=pg_database(tmp_path / "travel.db"))

    async def broken(messages, info):
        raise RuntimeError("测试中断")
        yield ""

    agent = agent_module.create_agent()
    with (
        agent.override(model=FunctionModel(stream_function=broken)),
        TestClient(app_factory(settings, agent)) as client,
    ):
        cid = client.post("/api/conversations").json()["id"]
        response = client.post(
            f"/api/conversations/{cid}/chat", json=request("查询杭州")
        )
        assert "error" in response.text
        history = client.get(f"/api/conversations/{cid}").json()
        assert "查询杭州" in str(history["messages"])
        assert history["summary"]["outcome"] == "failed"
        assert client.delete(f"/api/conversations/{cid}").status_code == 204


@pytest.mark.anyio
async def test_interrupted_conversation_without_workflow_can_continue(
    app_factory, configured, tmp_path, store_factory
):
    from pydantic_ai.messages import ModelRequest, UserPromptPart

    settings = Settings(database_url=pg_database(tmp_path / "legacy.db"))
    from auth_helpers import ensure_user

    travel = await store_factory(settings.database_url.get_secret_value())
    store = travel.conversations
    user_id = await ensure_user(travel)
    created = await store.create(user_id=user_id)
    conversation = await store.load_agent(created.id)
    await store.save_messages(
        created.id,
        conversation,
        [ModelRequest(parts=[UserPromptPart("旧的旅行需求")])],
        "running",
    )

    async def model(messages, info):
        yield "继续旧的旅行。"

    agent = agent_module.create_agent()
    with (
        agent.override(model=FunctionModel(stream_function=model)),
        TestClient(app_factory(settings, agent)) as client,
    ):
        detail = client.get(f"/api/conversations/{created.id}").json()
        assert detail["summary"]["outcome"] == "cancelled"
        assert detail["recovery"] is None
        assert "旧的旅行需求" in str(detail["messages"])
        response = client.post(
            f"/api/conversations/{created.id}/chat", json=request("继续")
        )
        assert "继续旧的旅行" in response.text


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "", None),
        ("patch", "", {"title": "杭州"}),
        ("delete", "", None),
        ("delete", "/products/missing", None),
        ("get", "/chat/stream", None),
        ("post", "/chat/stop", None),
        ("post", "/chat", request("去杭州")),
    ],
)
def test_conversation_dependencies_reject_missing_conversation(
    app_factory, configured, tmp_path, method, path, body
):
    backend = app_factory(Settings(database_url=pg_database(tmp_path / "missing.db")))
    with TestClient(backend) as client:
        response = client.request(
            method, f"/api/conversations/missing{path}", json=body
        )
        assert response.status_code == 404
        assert response.json() == {"detail": "会话不存在"}
