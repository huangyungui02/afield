"""旅行安排、地图委派、飞猪查询和天气工具。"""

import asyncio
import json
import os
import subprocess
from datetime import date
from pathlib import Path
from typing import Annotated, cast

from dbos import DBOS
from httpx2 import AsyncClient, HTTPError, InvalidURL
from pydantic import Field, StringConstraints, ValidationError
from pydantic_ai import Agent, ModelRetry, RunContext

from app.db.flyai import FlyaiType
from app.db.preferences import PreferencesChanged
from app.db.recommendations import recommendation_card
from app.db.tables import FlyaiResult
from app.db.travel import TravelRun, TravelStore
from app.models.hotels import HotelCard, HotelRecommendation
from app.models.itineraries import DayItinerary
from app.models.pois import PoiCard, PoiRecommendation, Text
from app.models.preferences import CONTENT_LIMIT, EditPreferences, PreferenceEdit
from app.models.products import ProductCard
from app.models.questions import Questions
from app.models.transport import FlightCard, TrainCard, TransportRecommendation
from app.settings import Settings

TransportPlace = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


FLYAI_RESULT_TYPES: dict[str, FlyaiType] = {
    "search-poi": "poi",
    "search-train": "train",
    "search-flight": "flight",
    "search-hotel": "hotel",
    "keyword-search": "other",
    "search-marriott-hotel": "hotel",
    "search-marriott-package": "other",
}


class TravelTools:
    def __init__(self, store: TravelStore, settings: Settings):
        self.store = store
        self.settings = settings

    async def _flyai_items(
        self, ctx: RunContext[TravelRun], kind: FlyaiType, item_ids: list[str]
    ) -> list[FlyaiResult]:
        saved = await self.store.flyai.get_items(ctx.deps.travel_id, kind, item_ids)
        for item_id in item_ids:
            if item_id not in saved:
                raise ModelRetry(
                    f"找不到候选 {item_id}，请核对本次旅行对应查询返回的完整 item_id。"
                )
        return [saved[item_id] for item_id in item_ids]

    @DBOS.step(name="display_poi")
    async def display_poi(
        self, ctx: RunContext[TravelRun], poi: PoiRecommendation
    ) -> PoiCard:
        """在对应景点的正文介绍之后，展示单张景点卡片。

        调用时机：推荐具体景点且已通过飞猪 search-poi 查到匹配记录时，每写完一处介绍立即调用一次。
        卡片会自动展示名称、封面和详情入口，正文无需重复这些信息。查无匹配记录时直接用文字介绍。
        """
        (record,) = await self._flyai_items(ctx, "poi", [poi.item_id])
        return PoiCard.model_validate(
            {**record.raw_data, "item_id": record.id, "reason": poi.reason}
        )

    @DBOS.step(name="display_products")
    async def display_products(
        self,
        ctx: RunContext[TravelRun],
        category: Annotated[
            Text,
            Field(
                description="这组候选共同的简短类型，如「门票」「景区直通车」「船票」或「旅行套餐」。"
            ),
        ],
        item_ids: Annotated[
            list[Text],
            Field(
                min_length=1,
                max_length=3,
                description="按推荐顺序填写同类型商品在 keyword-search 结果中的完整 item_id，通常 1 个，需对比时最多 3 个。",
            ),
        ],
    ) -> ProductCard:
        """在相关正文之后，用一张卡片展示同类型的旅行商品候选（最多 3 个）。

        调用时机：已通过飞猪 keyword-search 查到符合日期、地点和出行条件的门票、车票、船票或套餐时。
        不同类型请分开调用；规划每日行程时，把门票展示在对应日期介绍旁。
        卡片会自动展示商品名称、封面、参考价和预订入口，正文只需补充适用日期、场次、乘车点或预约要求。
        """
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的商品。")

        rows = await self._flyai_items(ctx, "other", item_ids)
        try:
            card = recommendation_card(ProductCard, {"category": category}, rows)
        except ValidationError as exc:
            raise ModelRetry("请只展示有完整名称的商品候选。") from exc
        await self.store.recommendations.save(
            ctx.deps.travel_id, cast(str, ctx.tool_call_id), "product", card
        )
        return card

    @DBOS.step(name="display_hotels")
    async def display_hotels(
        self,
        ctx: RunContext[TravelRun],
        destination: Annotated[
            str, Field(min_length=1, description="本段住宿查询使用的停留地名称。")
        ],
        check_in: Annotated[date, Field(description="入住日期（YYYY-MM-DD）。")],
        check_out: Annotated[
            date, Field(description="退房日期（YYYY-MM-DD），须晚于入住日期。")
        ],
        hotels: Annotated[
            list[HotelRecommendation],
            Field(min_length=1, description="本段筛选出的住宿候选列表。"),
        ],
    ) -> HotelCard:
        """在当前正文位置集中展示同一停留地、同一入住与退房时段的住宿候选。

        调用时机：用户已选定目的地和交通，且已通过飞猪 search-hotel 按实际入住和退房日期查到候选后。
        不同停留地或不同日期段须分别查询并单独展示；同一轮中每段住宿只展示一次。
        卡片会自动展示名称、封面、评分、参考价和预订入口，正文和理由无需重复价格与评分。
        """
        if check_out <= check_in:
            raise ModelRetry("退房日期须晚于入住日期。")

        item_ids = [hotel.item_id for hotel in hotels]
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的住宿方案。")
        rows = await self._flyai_items(ctx, "hotel", item_ids)
        card = recommendation_card(
            HotelCard,
            {
                "destination": destination,
                "check_in": check_in,
                "check_out": check_out,
            },
            rows,
            [hotel.reason for hotel in hotels],
        )
        await self.store.recommendations.save(
            ctx.deps.travel_id, cast(str, ctx.tool_call_id), "hotel", card
        )
        return card

    @DBOS.step(name="display_trains")
    async def display_trains(
        self,
        ctx: RunContext[TravelRun],
        departure_city: Annotated[
            TransportPlace, Field(description="本段出发城市或站点名称。")
        ],
        arrival_city: Annotated[
            TransportPlace, Field(description="本段到达城市或站点名称。")
        ],
        departure_date: Annotated[
            date, Field(description="本段出发日期（YYYY-MM-DD）。")
        ],
        options: Annotated[
            list[TransportRecommendation],
            Field(
                min_length=1,
                max_length=3,
                description="筛选出的最多 3 个火车方案，使用 search-train 返回的完整 item_id。",
            ),
        ],
    ) -> TrainCard:
        """在当前正文位置展示本段筛选后的火车候选方案（最多 3 个）。

        调用时机：已通过飞猪 search-train 核实本段班次并筛选出符合偏好和预算的方案后，每段每轮只展示一次。
        每条候选自动呈现整条方案的车次、乘降站、换乘段、时刻、耗时、票价和预订入口，正文无需另列清单或表格。
        """
        item_ids = [option.item_id for option in options]
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的火车方案。")
        rows = await self._flyai_items(ctx, "train", item_ids)
        card = recommendation_card(
            TrainCard,
            {
                "departure_city": departure_city,
                "arrival_city": arrival_city,
                "departure_date": departure_date,
            },
            rows,
        )
        await self.store.recommendations.save(
            ctx.deps.travel_id, cast(str, ctx.tool_call_id), "train", card
        )
        return card

    @DBOS.step(name="display_flights")
    async def display_flights(
        self,
        ctx: RunContext[TravelRun],
        departure_city: Annotated[
            TransportPlace, Field(description="本段出发城市名称。")
        ],
        arrival_city: Annotated[
            TransportPlace, Field(description="本段到达城市名称。")
        ],
        departure_date: Annotated[
            date, Field(description="本段出发日期（YYYY-MM-DD）。")
        ],
        options: Annotated[
            list[TransportRecommendation],
            Field(
                min_length=1,
                max_length=3,
                description="筛选出的最多 3 个航班方案，使用 search-flight 返回的完整 item_id。",
            ),
        ],
    ) -> FlightCard:
        """在当前正文位置展示本段筛选后的航班候选方案（最多 3 个）。

        调用时机：已通过飞猪 search-flight 核实本段航班并筛选出符合偏好和预算的方案后，每段每轮只展示一次。
        每条候选自动呈现整条方案的航班号、机场、航站楼、中转段、时刻、票价和预订入口，正文无需另列清单或表格。
        """
        item_ids = [option.item_id for option in options]
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的航班方案。")
        rows = await self._flyai_items(ctx, "flight", item_ids)
        card = recommendation_card(
            FlightCard,
            {
                "departure_city": departure_city,
                "arrival_city": arrival_city,
                "departure_date": departure_date,
            },
            rows,
        )
        await self.store.recommendations.save(
            ctx.deps.travel_id, cast(str, ctx.tool_call_id), "flight", card
        )
        return card

    async def display_packing_list(
        self, items: Annotated[list[Text], Field(min_length=1)]
    ) -> list[str]:
        """在完整行程末尾展示一张行李清单卡片。根据整趟旅行挑选物品，每项只填名称。"""
        return list(dict.fromkeys(items))

    @DBOS.step(name="display_itinerary")
    async def display_itinerary(
        self, ctx: RunContext[TravelRun], itinerary: DayItinerary
    ) -> dict[str, str]:
        """保存并展示一天的完整行程卡片。

        调用时机：用户已确认基础交通和住宿方案后，按实际日期逐天提交；修改某天时重新提交该天完整内容，会覆盖当天并保留其他日期。
        提交前先委托 map 核实当天明确会到访的关键地点（景点、酒店、车站），将返回的高德 POI ID 填入对应活动的 amap_place_id；没有具体地点或地点待核实时留空。
        卡片展示完整时间线，正文无需逐项复述时间表。
        """
        place_ids = itinerary.amap_place_ids
        places = await self.store.amap_pois.map_stops(ctx.deps.travel_id, place_ids)
        if unresolved := place_ids - places.keys():
            raise ModelRetry(
                f"以下高德 POI ID 在本次旅行中没有可用的地点详情：{', '.join(sorted(unresolved))}。"
                "请委托地图助手核实后重试；仍无法核实的活动可留空 amap_place_id。"
            )
        call_id = cast(str, ctx.tool_call_id)
        saved = await self.store.itineraries.save(
            ctx.deps.travel_id, itinerary, call_id
        )
        return {"id": saved.id}

    # 先在工作流事件循环中登记步骤，再把阻塞的 CLI 交给线程执行。
    # 保留已有工作流的持久步骤名。
    @DBOS.step(name="create_agent.<locals>.call_flyai")
    async def call_flyai(
        self,
        ctx: RunContext[TravelRun],
        args: Annotated[
            list[str],
            Field(
                description='飞猪查询子命令及参数列表，不含 flyai 可执行文件名，例如 ["search-train", "--origin", "上海", "--destination", "杭州", "--dep-date", "2026-12-01"]。'
            ),
        ],
    ) -> dict:
        """执行飞猪旅行查询命令，返回结构化查询结果（含可供展示工具使用的 item_id）。

        调用前提：先加载 flyai Skill 并阅读 references/ 下对应子命令的参数文档，切勿猜测参数名。
        查询成功后，筛选符合用户条件的候选用对应的 display_* 工具展示；失败时根据 error 和 message 如实说明。
        """
        if not args or (args[0] not in FLYAI_RESULT_TYPES and args[0] != "ai-search"):
            raise ModelRetry(
                "不支持的飞猪子命令。请先查阅 flyai Skill 的 references/ 文档，"
                "传入不含 flyai 前缀的查询子命令（如 search-train、search-flight、"
                "search-hotel、search-poi、keyword-search、ai-search）及对应参数。"
            )
        kind = FLYAI_RESULT_TYPES.get(args[0])
        # PydanticAI 执行工具时会将 ToolCallPart 的 ID 放入 RunContext。
        call_id = cast(str, ctx.tool_call_id)
        if kind:
            saved = await self.store.flyai.get_batch(ctx.deps.travel_id, call_id, kind)
            if saved:
                return {"status": 0, "data": {"itemList": saved}}
        env = os.environ.copy()
        if key := self.settings.flyai_api_key.get_secret_value():
            env["FLYAI_API_KEY"] = key
        try:
            result = await asyncio.to_thread(
                subprocess.run,
                ["flyai", *args],
                check=False,
                capture_output=True,
                text=True,
                timeout=60,
                env=env,
                cwd=Path(__file__).with_name("skills"),
            )
        except subprocess.TimeoutExpired:
            return {
                "error": "timeout",
                "message": "飞猪查询超过 60 秒，尚未取得结果。",
            }
        except FileNotFoundError:
            return {
                "error": "cli_not_found",
                "message": "未找到 flyai CLI，请先安装 @fly-ai/flyai-cli。",
            }
        except OSError:
            return {"error": "cli_unavailable", "message": "暂时无法运行 flyai CLI。"}

        if result.returncode:
            message = result.stderr.strip() or "飞猪查询失败。"
            if key := env.get("FLYAI_API_KEY"):
                message = message.replace(key, "[REDACTED]")
            return {
                "error": "command_failed",
                "message": message,
                "returncode": result.returncode,
            }

        try:
            response = json.loads(result.stdout)
        except json.JSONDecodeError:
            response = None
        if not isinstance(response, dict):
            return {
                "error": "invalid_response",
                "message": "飞猪未返回有效的 JSON 对象。",
            }
        if isinstance(status := response.get("status"), int) and status != 0:
            return {
                "error": "query_failed",
                "message": "飞猪服务未能完成查询。",
                "status": status,
            }
        if kind:
            data = response.get("data")
            if not isinstance(data, dict) or not isinstance(
                items := data.get("itemList"), list
            ):
                return {
                    "error": "invalid_response",
                    "message": "飞猪未返回可用的候选列表。",
                }
            data["itemList"] = await self.store.flyai.save(
                ctx.deps.travel_id, call_id, kind, items
            )
        return response

    @DBOS.step(name="get_weather_forecast")
    async def get_weather_forecast(
        self,
        ctx: RunContext[TravelRun],
        location: Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1)
        ],
        adm: str | None = None,
        days: Annotated[int, Field(ge=1, le=10)] = 10,
    ) -> dict:
        """查询国内城市或区县从今天起最多 10 天的逐日天气预报。

        用于核实近期出行天气或安排室内外活动；超出 10 天窗口的日期如实说明暂无法预报。
        回复中注明实际匹配的地区和预报覆盖日期。

        Args:
            location: 城市或区县名称，例如「杭州」「朝阳区」。
            adm: 已知的上级行政区，例如「浙江」「北京市」，用于同名地名消歧；未知时省略。
            days: 从今天起查询的预报天数（含今天），范围 1–10，默认 10。
        """
        params = {"location": location, "range": "cn", "lang": "zh"}
        if adm and adm.strip():
            params["adm"] = adm.strip()

        settings = self.settings
        try:
            async with AsyncClient(
                base_url=f"https://{settings.qweather_api_host}",
                headers={"X-QW-Api-Key": settings.qweather_api_key.get_secret_value()},
                timeout=10,
            ) as client:
                geo = await client.get("/geo/v2/city/lookup", params=params)
                lookup = (
                    {"code": "404"}
                    if geo.status_code == 404
                    else geo.raise_for_status().json()
                )
                if lookup["code"] == "404" or (
                    lookup["code"] == "200" and not lookup["location"]
                ):
                    return {"message": "和风天气未查到该地区，请核对地名和上级行政区。"}
                if lookup["code"] != "200":
                    raise ValueError("和风天气地区查询失败")

                place = lookup["location"][0]
                latitude, longitude = float(place["lat"]), float(place["lon"])
                response = await client.get(
                    f"/weather/v1/daily/{latitude:.2f}/{longitude:.2f}",
                    params={"days": days, "localTime": "true", "lang": "zh"},
                )

            return {
                "location": " ".join(
                    dict.fromkeys(
                        filter(None, (place["adm1"], place["adm2"], place["name"]))
                    )
                ),
                "forecast": response.raise_for_status().json(),
            }
        except HTTPError, InvalidURL, KeyError, TypeError, ValueError:
            return {"message": "暂时无法取得和风天气预报，请稍后再查。"}

    async def update_travel_preferences(
        self,
        ctx: RunContext[TravelRun],
        edits: Annotated[list[PreferenceEdit], Field(min_length=1)],
    ) -> str:
        """保存用户在本轮明确表示的长期旅行偏好，或按用户要求修改、忘记其中一项。

        从当前偏好原文逐字引用要改的内容，一次提交本轮的全部修改。新增一项时可直接写一句。
        只改用户明确提及的偏好，例如「以后优先坐高铁」；「这次坐高铁」属于本次行程。
        保存后简短告诉用户更新结果。遇到并发修改时，告诉用户本轮未保存。
        """
        snapshot = ctx.deps.preferences
        content = snapshot.content
        for edit in edits:
            if edit.before is None:
                if edit.after:
                    content = "\n".join(filter(None, (content, edit.after)))
            elif not edit.before or content.count(edit.before) != 1:
                raise ModelRetry("请逐字引用当前偏好中唯一匹配的原文。")
            else:
                content = content.replace(edit.before, edit.after, 1)
        if len(content.strip()) > CONTENT_LIMIT:
            return (
                "未保存：旅行偏好已达长度上限，用户可先在旅行偏好设置中整理现有内容。"
            )

        conversation = await self.store.conversations.get(ctx.deps.travel_id)
        try:
            await self.store.preferences.save(
                conversation.user_id,
                EditPreferences(content=content, updated_at=snapshot.updated_at),
            )
        except PreferencesChanged:
            return (
                "未保存：旅行偏好已在其他地方更新，请以旅行偏好设置中显示的内容为准。"
            )
        return "旅行偏好已保存。"

    async def get_trip_selections(
        self, ctx: RunContext[TravelRun]
    ) -> list[dict[str, str]]:
        """查看用户当前在推荐卡片上标记为「已加入行程」的所有交通与住宿。

        调用时机：在汇总或确认基础方案、规划每日行程前，或需要核对用户目前选定了哪些交通与住宿时。
        """
        return await self.store.recommendations.selections(ctx.deps.travel_id)

    def register_tools(
        self,
        agent: Agent[TravelRun, str | Questions],
    ) -> None:
        """将业务工具注册到旅行 Agent。"""
        agent.tool_plain(sequential=True)(self.display_packing_list)
        agent.tool(sequential=True)(self.display_itinerary)
        agent.tool(sequential=True)(self.display_poi)
        agent.tool(sequential=True)(self.display_products)
        agent.tool(sequential=True)(self.display_hotels)
        agent.tool(sequential=True)(self.display_trains)
        agent.tool(sequential=True)(self.display_flights)
        agent.tool(self.get_trip_selections)
        agent.tool(self.call_flyai)
        agent.tool(self.get_weather_forecast)
        agent.tool(sequential=True)(self.update_travel_preferences)
