"""浏览器测试专用：真实 FastAPI/PostgreSQL/流协议，使用离线模型。"""

import json
import os
from pathlib import Path
from unittest.mock import patch

import anyio
from dbos import DBOS
from pg_database import pg_database
from pydantic_ai import Agent, RunContext, ToolOutput
from pydantic_ai.messages import (
    ModelResponse,
    NativeToolCallPart,
    NativeToolReturnPart,
    TextPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import DeltaThinkingPart, DeltaToolCall, FunctionModel
from pydantic_ai_harness.dbos import DBOSDurability

from app.agents.tools import TravelTools
from app.chat.streams import record_events
from app.db.travel import TravelRun
from app.main import create_app as create_backend
from app.models.questions import Questions
from app.settings import Settings

search_replies: dict[str, anyio.Event] = {}


def segment(number, departure, departure_at, arrival, arrival_at, **extra):
    return {
        "marketingTransportNo": number,
        "depStationName": departure,
        "depDateTime": departure_at,
        "arrStationName": arrival,
        "arrDateTime": arrival_at,
        **extra,
    }


TRANSPORT_OPTIONS = [
    (
        "先看火车车次。",
        "train",
        "成都",
        "重庆",
        [
            {
                "journeys": [
                    {
                        "segments": [
                            segment(
                                "G100",
                                "成都东",
                                "2026-12-01 09:00:00",
                                "重庆北",
                                "2026-12-01 10:30:00",
                                seatClassName="二等座",
                            )
                        ]
                    }
                ],
                "adultPrice": "100.50",
                "jumpUrl": "https://example.com/train",
            },
            {
                "journeys": [
                    {
                        "segments": [
                            segment(
                                "D200",
                                "成都南",
                                "2026-12-01T11:30:00",
                                "重庆西",
                                "2026-12-01T12:20:00",
                            )
                        ]
                    }
                ],
            },
        ],
    ),
    (
        "再比较一个航班。",
        "flight",
        "重庆",
        "上海",
        [
            {
                "ticketPrice": "230.00",
                "journeys": [
                    {
                        "segments": [
                            segment(
                                "9C8868",
                                "江北国际机场",
                                "2026-12-01T22:20:00+08:00",
                                "浦东国际机场",
                                "2026-12-02T00:50:00+08:00",
                                marketingTransportName="春秋",
                                depTerm="T2",
                                arrTerm="T1",
                                seatClassName="经济舱",
                            )
                        ]
                    }
                ],
            },
            {
                "ticketPrice": "320.00",
                "journeys": [
                    {
                        "segments": [
                            segment(
                                "PN6373",
                                "江北国际机场",
                                "2026-12-01T09:20:00+08:00",
                                "浦东国际机场",
                                "2026-12-01T11:45:00+08:00",
                                marketingTransportName="新海航｜西部航空",
                                depTerm="T3",
                                arrTerm="T2",
                            )
                        ]
                    }
                ],
            },
        ],
    ),
]

TRANSFER_OPTIONS = [
    (
        "这个方案在重庆换乘。",
        "train",
        "成都",
        "贵阳",
        [
            {
                "adultPrice": "238.00 起",
                "jumpUrl": "https://example.com/transfer",
                "journeys": [
                    {
                        "segments": [
                            segment(
                                "D1234",
                                "成都东",
                                "2026-12-01T09:00:00",
                                "重庆北",
                                "2026-12-01T10:30:00",
                                seatClassName="一等座",
                            ),
                            segment(
                                "C2345",
                                "重庆西",
                                "2026-12-01T12:30:00",
                                "贵阳北",
                                "2026-12-01T14:00:00",
                                seatClassName="二等座",
                            ),
                        ]
                    }
                ],
            }
        ],
    )
]


async def stream(messages, info):
    prompt = next(
        p.content
        for m in reversed(messages)
        for p in m.parts
        if isinstance(p, UserPromptPart)
    )
    if prompt == "行程地图测试":
        from test_itineraries import MAP_DAY

        last = messages[-1].parts[-1]
        if isinstance(last, UserPromptPart):
            yield {
                0: DeltaToolCall(
                    name="search_test_map", json_args="{}", tool_call_id="search-map"
                )
            }
        elif last.tool_name == "search_test_map":
            yield {
                0: DeltaToolCall(
                    name="display_itinerary",
                    json_args=json.dumps(MAP_DAY),
                    tool_call_id="map-itinerary",
                )
            }
        else:
            yield "可以继续告诉我想调整的内容。"
        return
    if prompt in {"交通卡片测试", "交通换乘卡片测试"}:
        groups = TRANSPORT_OPTIONS if prompt == "交通卡片测试" else TRANSFER_OPTIONS
        last = messages[-1].parts[-1]
        if isinstance(last, UserPromptPart):
            yield {
                0: DeltaToolCall(
                    name="search_test_transport",
                    json_args=json.dumps({"transfer": groups is TRANSFER_OPTIONS}),
                    tool_call_id="search-transport",
                )
            }
            return
        displayed = sum(
            isinstance(part, ToolReturnPart) and part.tool_name.startswith("display_")
            for message in messages
            for part in message.parts
        )
        if displayed < len(groups):
            intro, kind, departure_city, arrival_city, _ = groups[displayed]
            found = next(
                part.content
                for message in messages
                for part in message.parts
                if isinstance(part, ToolReturnPart)
                and part.tool_name == "search_test_transport"
            )
            tool = f"display_{kind}s"
            yield intro
            yield {
                0: DeltaToolCall(
                    name=tool,
                    json_args=json.dumps(
                        {
                            "departure_city": departure_city,
                            "arrival_city": arrival_city,
                            "departure_date": "2026-12-01",
                            "options": [
                                {"item_id": item_id} for item_id in found[kind]
                            ],
                        }
                    ),
                    tool_call_id=tool,
                )
            }
        else:
            yield "你更想坐哪一种？"
        return
    if prompt == "商品卡片测试":
        last = messages[-1].parts[-1]
        if isinstance(last, UserPromptPart):
            yield {
                0: DeltaToolCall(
                    name="search_test_products",
                    json_args="{}",
                    tool_call_id="find-products",
                )
            }
        elif (
            isinstance(last, ToolReturnPart)
            and last.tool_name == "search_test_products"
        ):
            yield "上午入园可以选成人票。"
            yield {
                0: DeltaToolCall(
                    name="display_products",
                    json_args=json.dumps(
                        {
                            "item_ids": [
                                last.content[1],
                                last.content[0],
                                last.content[2],
                            ],
                            "category": "门票",
                        }
                    ),
                    tool_call_id="show-ticket",
                )
            }
        elif isinstance(last, ToolReturnPart) and last.tool_call_id == "show-ticket":
            yield "回程可以比较景区直通车。"
            found = next(
                p.content
                for message in messages
                for p in message.parts
                if isinstance(p, ToolReturnPart)
                and p.tool_name == "search_test_products"
            )
            yield {
                0: DeltaToolCall(
                    name="display_products",
                    json_args=json.dumps(
                        {"item_ids": [found[3]], "category": "景区直通车"}
                    ),
                    tool_call_id="show-bus",
                )
            }
        else:
            yield "直通车的发车时间还待核实。"
        return
    if prompt == "景点卡片测试":
        last = messages[-1].parts[-1]
        if isinstance(last, UserPromptPart):
            yield "这两个景点适合不同的玩法。"
            yield {
                0: DeltaToolCall(
                    name="search_test_pois", json_args="{}", tool_call_id="search-pois"
                )
            }
        elif isinstance(last, ToolReturnPart) and last.tool_name == "search_test_pois":
            yield "第一处适合逛古村。"
            yield {
                0: DeltaToolCall(
                    name="display_poi",
                    json_args=json.dumps(
                        {
                            "poi": {
                                "item_id": "search-pois:1",
                                "reason": "沿着石巷看碉楼，适合慢慢逛。",
                            }
                        }
                    ),
                    tool_call_id="village",
                )
            }
        elif isinstance(last, ToolReturnPart) and last.tool_call_id == "village":
            yield "第二处适合走溪边。"
            yield {
                0: DeltaToolCall(
                    name="display_poi",
                    json_args=json.dumps(
                        {
                            "poi": {
                                "item_id": "search-pois:2",
                                "reason": "适合沿溪谷散步。",
                            }
                        }
                    ),
                    tool_call_id="creek",
                )
            }
        else:
            yield "你更想看碉楼还是沿溪谷散步？"
        return
    if prompt == "住宿卡片测试":
        last = messages[-1].parts[-1]
        if isinstance(last, UserPromptPart):
            yield "先查杭州西湖附近的住宿。"
            yield {
                0: DeltaToolCall(
                    name="search_test_hotels",
                    json_args="{}",
                    tool_call_id="find-hotels",
                )
            }
        elif (
            isinstance(last, ToolReturnPart) and last.tool_name == "search_test_hotels"
        ):
            yield "这两家到西湖都方便。"
            yield {
                0: DeltaToolCall(
                    name="display_hotels",
                    json_args=json.dumps(
                        {
                            "destination": "杭州西湖",
                            "check_in": "2026-12-01",
                            "check_out": "2026-12-03",
                            "hotels": [
                                {
                                    "item_id": "west-lake:1",
                                    "reason": "适合沿湖散步。",
                                },
                                {
                                    "item_id": "west-lake:2",
                                    "reason": "适合想住得安静的人。",
                                },
                            ],
                        }
                    ),
                    tool_call_id="hotels-test",
                )
            }
        elif isinstance(last, ToolReturnPart) and last.tool_call_id == "hotels-test":
            yield "下一段住宿在临安。"
            yield {
                0: DeltaToolCall(
                    name="display_hotels",
                    json_args=json.dumps(
                        {
                            "destination": "临安",
                            "check_in": "2026-12-03",
                            "check_out": "2026-12-04",
                            "hotels": [
                                {"item_id": "linan:1", "reason": "方便去青山湖。"}
                            ],
                        }
                    ),
                    tool_call_id="linan-hotels-test",
                )
            }
        else:
            yield "你更喜欢哪一家？"
        return
    if isinstance(messages[-1].parts[-1], UserPromptPart):
        if prompt == "问题卡测试":
            yield "先聊聊你想怎样度过这趟旅行。"
            yield {
                0: DeltaToolCall(
                    name="ask_question",
                    json_args=json.dumps(
                        {
                            "questions": [
                                {
                                    "prompt": "这次想怎么过？",
                                    "answer_label": "旅行偏好",
                                    "options": ["山里散步", "小城逛吃"],
                                },
                                {
                                    "prompt": "打算和谁去？",
                                    "answer_label": "同行人",
                                    "options": ["一个人", "和朋友"],
                                },
                                {
                                    "prompt": "想待多久？",
                                    "answer_label": "旅行时长",
                                    "options": ["两天", "四天"],
                                },
                            ]
                        }
                    ),
                    tool_call_id="explore-test",
                )
            }
            return
        if prompt in ("每日行程测试", "修改当天行程"):
            from test_itineraries import DAY

            days = [
                DAY,
                {
                    **DAY,
                    "date": "2026-12-05",
                    "title": "第二天",
                    "notes": "**穿衣**：带防滑鞋。\\n\\n**待核实**：开放信息尚需核实。",
                },
            ]
            if prompt == "修改当天行程":
                days = [{**DAY, "title": "调整后的第一天"}]
            yield "根据已确认的交通住宿，安排如下："
            for i, day in enumerate(days):
                yield {
                    i: DeltaToolCall(
                        name="display_itinerary",
                        json_args=json.dumps(day),
                        tool_call_id=f"{prompt}-{i}",
                    )
                }
            return
        if prompt == "失败恢复测试":
            yield "失败前已经生成的建议。"
            raise RuntimeError("离线模型失败")
        if str(prompt).startswith("搜索恢复测试"):
            finished = search_replies[str(prompt)] = anyio.Event()
            yield {0: DeltaThinkingPart(content="首次思考，不应展示")}
            yield "好的，继续。"
            yield "最后核实回程班车的班次，确认后即可锁定方案。"
            yield {
                1: NativeToolCallPart(
                    "web_search", {"query": "回程班车"}, tool_call_id="search-test"
                )
            }
            yield {
                2: NativeToolReturnPart(
                    "web_search", {"status": "completed"}, tool_call_id="search-test"
                )
            }
            yield {3: DeltaThinkingPart(content="搜索后的思考，不应展示")}
            try:
                await finished.wait()
            finally:
                search_replies.pop(str(prompt), None)
            yield {
                4: DeltaToolCall(
                    name="current_time", json_args="{}", tool_call_id="search-clock"
                )
            }
            return
        if prompt == "后台测试":
            yield "正在后台整理旅行…"
            await anyio.sleep(3)
            yield "后台旅行建议已完成。"
            return
        if prompt == "思考测试":
            yield {0: DeltaThinkingPart(content="这是不应展示的思考内容")}
            await anyio.sleep(2)
            yield "旅行建议已整理好。"
            await anyio.sleep(2)
            yield "接下来一起确定出发日期。"
            return
        if prompt == "展示交通住宿":
            yield "建议乘 G123 到杭州，入住测试酒店。请在聊天中确认。"
            return
        if prompt == "确认交通住宿":
            yield "好的，接下来安排每日行程。"
            return
        if prompt == "换酒店":
            yield "已更新酒店建议，请在聊天中确认。"
            return
    if (
        prompt == "每日行程测试"
        and messages[-1].parts[-1].tool_name == "display_itinerary"
    ):
        yield {
            0: DeltaToolCall(
                name="display_packing_list",
                json_args=json.dumps({"items": ["身份证", "充电宝", "折叠伞"]}),
                tool_call_id="packing-list-test",
            )
        }
        return
    if prompt in ("每日行程测试", "修改当天行程"):
        yield "可以继续告诉我想调整的内容。"
        return
    if str(prompt).startswith("搜索恢复测试"):
        yield "回程班车已核实，请确认交通和住宿。"
        return
    if isinstance(messages[-1].parts[-1], UserPromptPart):
        yield {
            0: DeltaToolCall(
                name="current_time", json_args="{}", tool_call_id="clock-test"
            )
        }
    else:
        prompt = next(
            p.content
            for m in reversed(messages)
            for p in m.parts
            if isinstance(p, UserPromptPart)
        )
        if "停止测试" in str(prompt):
            yield "正在安排这次旅行…"
            await anyio.sleep(30)
        yield f"收到你的旅行想法：{prompt}。"
        yield "\n\n请告诉我具体出发日期，我们先选交通和住宿。"


def create_ui_agent(settings, store, title):
    agent = Agent(
        FunctionModel(stream_function=stream),
        deps_type=TravelRun,
        output_type=[
            str,
            ToolOutput(Questions, name="ask_question"),
        ],
        end_strategy="early",
        name="offline-ui",
        capabilities=[
            DBOSDurability(
                event_stream_handler=record_events,
                model_step_config={"preemptible": True},
                parallel_execution_mode="sequential",
            )
        ],
    )

    TravelTools(store, settings).register_tools(agent)

    @agent.tool
    @DBOS.step()
    async def search_test_map(ctx: RunContext[TravelRun]) -> list[str]:
        from test_itineraries import AMAP_POIS

        for poi in AMAP_POIS:
            await store.amap_pois.save(ctx.deps.travel_id, poi)
        return [poi["id"] for poi in AMAP_POIS]

    @agent.tool
    @DBOS.step()
    async def search_test_transport(
        ctx: RunContext[TravelRun], transfer: bool
    ) -> dict[str, list[str]]:
        ids = {}
        for _, kind, _, _, items in TRANSFER_OPTIONS if transfer else TRANSPORT_OPTIONS:
            search_id = f"{ctx.tool_call_id}-{kind}"
            saved = await store.flyai.save(
                ctx.deps.travel_id,
                search_id,
                kind,
                items,
            )
            ids[kind] = [option["item_id"] for option in saved]
        return ids

    @agent.tool
    @DBOS.step()
    async def search_test_products(ctx: RunContext[TravelRun]) -> list[str]:
        saved = await store.flyai.save(
            ctx.deps.travel_id,
            "find-products",
            "other",
            [
                {"info": {"title": "青山景区早场门票"}},
                {
                    "info": {
                        "title": "青山景区成人门票",
                        "price": "¥50 起",
                        "picUrl": "https://example.com/ticket.svg",
                        "jumpUrl": "https://example.com/ticket",
                    }
                },
                {"info": {"title": "青山景区免排队门票"}},
                {"info": {"title": "青山景区直通车"}},
            ],
        )
        return [item["item_id"] for item in saved]

    @agent.tool
    @DBOS.step()
    async def search_test_pois(ctx: RunContext[TravelRun]) -> list[str]:
        saved = await store.flyai.save(
            ctx.deps.travel_id,
            "search-pois",
            "poi",
            [
                {
                    "id": "14901",
                    "name": "桃坪羌寨",
                    "listRank": "阿坝本地人推荐景点榜第2名",
                    "mainPic": "https://example.com/village.svg",
                    "category": "古镇古村",
                    "address": "四川省阿坝州理县桃坪镇",
                    "longitude": "103.442845",
                    "latitude": "31.564535",
                    "description": "沿着石巷，可以看见羌族碉楼。",
                    "ticketInfo": {"ticketName": "成人票", "price": "¥60"},
                    "jumpUrl": "https://example.com/booking",
                },
                {
                    "id": "14902",
                    "name": "小鱼洞",
                    "mainPic": "https://example.com/missing.jpg",
                },
            ],
        )
        return [item["item_id"] for item in saved]

    @agent.tool_plain
    @DBOS.step()
    def current_time() -> str:
        """浏览器测试的本地时间工具。"""
        return "2026-11-06 10:00"

    @agent.tool
    @DBOS.step()
    async def search_test_hotels(ctx: RunContext[TravelRun]) -> list[str]:
        await store.flyai.save(
            ctx.deps.travel_id,
            "west-lake",
            "hotel",
            [
                {
                    "shId": "001",
                    "name": "西湖测试酒店",
                    "address": "杭州西湖区测试路1号",
                    "latitude": "30.224256",
                    "longitude": "120.137519",
                    "rate": "4.6",
                    "price": "¥513",
                    "detailUrl": "https://example.com/hotel?hotelId=001",
                    "mainPic": "https://example.com/hotel.png",
                },
                {"shId": "002", "name": "西湖测试民宿", "rate": "0"},
            ],
        )
        await store.flyai.save(
            ctx.deps.travel_id,
            "linan",
            "hotel",
            [{"shId": "003", "name": "临安测试民宿"}],
        )
        return ["west-lake", "linan"]

    agent.model.function = title
    return agent


def create_app():
    def title(messages, info):
        prompt = str(
            next(
                p.content
                for m in messages
                for p in m.parts
                if isinstance(p, UserPromptPart)
            )
        )
        return ModelResponse(parts=[TextPart(prompt)])

    settings = Settings(
        _env_file=None,
        jwt_secret_key="offline-signing-key-for-tests-only-32",
        initial_username="offline",
        initial_password="offline-test-password",
        DASHSCOPE_API_KEY="test-key",
        AMAP_MAPS_API_KEY="test-map-key",
        QWEATHER_API_HOST="weather.example",
        QWEATHER_API_KEY="test-weather-key",
        database_url=pg_database(Path(os.environ["UI_TEST_DATABASE"])),
        logfire_token="",
    )
    with (
        patch("app.main.Settings", return_value=settings),
        patch(
            "app.main.create_agent",
            side_effect=lambda settings, store: create_ui_agent(settings, store, title),
        ),
    ):
        backend = create_backend()

    @backend.post("/api/__test/finish-search")
    async def finish_search(prompt: str):
        search_replies[prompt].set()

    return backend
