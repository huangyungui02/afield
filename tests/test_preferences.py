import json

from auth_helpers import TEST_PASSWORD
from pydantic_ai.messages import ToolReturnPart, UserPromptPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from starlette.testclient import TestClient
from test_app import configured as configured  # noqa: PLC0414 — 导出 pytest fixture。
from test_server import request

from app.agents import main as agent_module
from app.settings import Settings

PREFERENCES_URL = "/api/me/preferences"


def test_preferences_onboarding_and_account_isolation(app_factory, configured):
    with TestClient(app_factory()) as client:
        me = client.get("/api/auth/me").json()
        assert me["onboarding_required"] is False
        assert client.get(PREFERENCES_URL).json() == {
            "content": "",
            "onboarding_required": False,
            "updated_at": None,
        }
        for name, answers, expected in (
            (
                "questionnaire",
                {"city": " 杭州 ", "interests": "森林、溪流"},
                "常住城市：杭州\n旅行兴趣：森林、溪流",
            ),
            ("skip", {}, ""),
        ):
            response = client.post(
                "/api/auth/register",
                json={
                    "username": name,
                    "password": TEST_PASSWORD,
                    "invite_code": me["invite_code"],
                },
            )
            assert response.status_code == 201
            headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
            assert client.get("/api/auth/me", headers=headers).json()[
                "onboarding_required"
            ]
            saved = client.patch(
                PREFERENCES_URL, headers=headers, json={"answers": answers}
            )
            assert saved.status_code == 200
            assert saved.json()["content"] == expected
            assert not client.get("/api/auth/me", headers=headers).json()[
                "onboarding_required"
            ]

            edit = {
                "content": "只住能听到鸟叫的地方。",
                "updated_at": saved.json()["updated_at"],
            }
            updated = client.patch(PREFERENCES_URL, headers=headers, json=edit)
            assert updated.status_code == 200
            assert updated.json()["content"] == edit["content"]
            assert (
                client.patch(
                    PREFERENCES_URL, headers=headers, json={"answers": answers}
                ).json()
                == updated.json()
            )
            assert (
                client.patch(
                    PREFERENCES_URL,
                    headers=headers,
                    json={**edit, "content": "过期的修改"},
                ).status_code
                == 409
            )
            cleared = client.patch(
                PREFERENCES_URL,
                headers=headers,
                json={"content": "", "updated_at": updated.json()["updated_at"]},
            )
            assert cleared.json()["content"] == ""
            assert cleared.json()["onboarding_required"] is False
            assert client.get(PREFERENCES_URL).json()["updated_at"] is None


def test_preferences_read_and_write_through_chat(app_factory, configured):
    snapshots = []

    async def reply(messages, info):
        snapshots.append(info.model_request_parameters.instruction_parts[-1].content)
        if any(isinstance(part, ToolReturnPart) for part in messages[-1].parts):
            yield "已经记下了。"
        elif any(
            isinstance(part, UserPromptPart) and part.content == "以后请优先坐高铁"
            for part in messages[-1].parts
        ):
            yield {
                0: DeltaToolCall(
                    name="update_travel_preferences",
                    json_args=json.dumps(
                        {
                            "edits": [
                                {"before": "住宿偏好：安静", "after": "住宿偏好：安静"},
                                {"before": None, "after": "出行优先坐高铁。"},
                            ]
                        }
                    ),
                    tool_call_id="preferences",
                )
            }
        else:
            yield "明白。"

    settings = Settings()
    agent = agent_module.create_agent(settings)
    with (
        agent.override(model=FunctionModel(stream_function=reply)),
        TestClient(app_factory(settings, agent)) as client,
    ):
        initial = "常住城市：杭州\n住宿偏好：安静"
        assert (
            client.patch(
                PREFERENCES_URL, json={"content": initial, "updated_at": None}
            ).status_code
            == 200
        )
        first = client.post("/api/conversations").json()["id"]
        response = client.post(
            f"/api/conversations/{first}/chat", json=request("这次从上海走")
        )
        assert response.status_code == 200
        assert "常住城市：杭州" in snapshots[-1]
        assert client.get(PREFERENCES_URL).json()["content"] == initial

        response = client.post(
            f"/api/conversations/{first}/chat", json=request("以后请优先坐高铁")
        )
        assert "已经记下了" in response.text
        assert (
            client.get(PREFERENCES_URL).json()["content"]
            == initial + "\n出行优先坐高铁。"
        )

        second = client.post("/api/conversations").json()["id"]
        assert (
            client.post(
                f"/api/conversations/{second}/chat", json=request("想去山里")
            ).status_code
            == 200
        )
        assert "出行优先坐高铁。" in snapshots[-1]
