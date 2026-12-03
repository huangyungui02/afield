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

from app.db.flyai import FlyaiType, display_price
from app.db.tables import FlyaiResult
from app.db.travel import TravelRun, TravelStore
from app.models.hotels import HotelCard, HotelRecommendation
from app.models.itineraries import DayItinerary, DayItineraryCard
from app.models.pois import PoiCard, PoiRecommendation, Text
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
        """在对应的正文介绍之后展示一张景点卡片。

        先用飞猪 search-poi 查到与推荐地点匹配的记录，再传入完整 item_id 和本次推荐理由。
        卡片会自动展示景点名称、可用封面和详情入口。没有匹配记录时，用正文介绍该景点。
        """
        (record,) = await self._flyai_items(ctx, "poi", [poi.item_id])
        return PoiCard.model_validate(
            {**record.raw_data, "item_id": record.id, "reason": poi.reason}
        )

    @DBOS.step(name="display_products")
    async def display_products(
        self,
        ctx: RunContext[TravelRun],
        category: Text,
        item_ids: Annotated[list[Text], Field(min_length=1, max_length=3)],
    ) -> ProductCard:
        """在相关正文之后，用一张卡片展示最多三个同类型的商品候选。

        先用飞猪 keyword-search 查找符合日期、地点和出行条件的商品。
        category 填写这组候选共同的简短类型，如「门票」「景区直通车」或「旅行套餐」。
        item_ids 按推荐顺序填写同类型商品在查询结果中的完整 item_id。遇到其他类型时另开一张卡片。
        各商品的名称、可用封面、参考价和预订入口来自查询结果。
        """
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的商品。")

        rows = await self._flyai_items(ctx, "other", item_ids)
        recommendations = []
        for row in rows:
            product = row.raw_data.get("info", row.raw_data)
            recommendations.append(
                {
                    "item_id": row.id,
                    "title": product.get("title") or product.get("name"),
                    "price": display_price(row),
                    "image_url": product.get("picUrl") or product.get("mainPic"),
                    "purchase_url": row.purchase_url,
                }
            )
        try:
            return ProductCard.model_validate(
                {"category": category, "recommendations": recommendations}
            )
        except ValidationError as exc:
            raise ModelRetry("请只展示有完整名称的商品候选。") from exc

    @DBOS.step(name="display_hotels")
    async def display_hotels(
        self,
        ctx: RunContext[TravelRun],
        destination: Annotated[str, Field(min_length=1)],
        check_in: date,
        check_out: date,
        hotels: Annotated[list[HotelRecommendation], Field(min_length=1)],
    ) -> HotelCard:
        """在当前正文位置展示同一停留地、同一入住与退房时段的住宿候选。

        先在飞猪按目的地和日期查询住宿。传入对应的目的地、入住和退房日期。
        各候选填写该次查询返回的 item_id 和一句推荐理由，评分和价格由查询结果提供。
        换停留地或日期时重新查询并单独展示。
        """
        if check_out <= check_in:
            raise ModelRetry("退房日期须晚于入住日期。")

        rows = await self._flyai_items(
            ctx, "hotel", [hotel.item_id for hotel in hotels]
        )
        cards = [
            {
                **row.raw_data,
                "item_id": row.id,
                "reason": hotel.reason,
                "price": display_price(row),
                "purchase_url": row.purchase_url,
            }
            for row, hotel in zip(rows, hotels, strict=True)
        ]
        return HotelCard.model_validate(
            {
                "destination": destination,
                "check_in": check_in,
                "check_out": check_out,
                "recommendations": cards,
            }
        )

    @DBOS.step(name="display_trains")
    async def display_trains(
        self,
        ctx: RunContext[TravelRun],
        departure_city: TransportPlace,
        arrival_city: TransportPlace,
        departure_date: date,
        options: Annotated[
            list[TransportRecommendation], Field(min_length=1, max_length=3)
        ],
    ) -> TrainCard:
        """在正文当前位置展示火车候选方案。

        填写本段出发地、目的地和出发日期作为卡片标题。候选使用 search-train 返回的完整
        item_id。每条候选展示整条方案，含所有乘降站、换乘段和该方案的报价。
        """
        item_ids = [option.item_id for option in options]
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的火车方案。")
        rows = await self._flyai_items(ctx, "train", item_ids)
        return TrainCard.model_validate(
            {
                "departure_city": departure_city,
                "arrival_city": arrival_city,
                "departure_date": departure_date,
                "recommendations": [
                    {
                        **row.raw_data,
                        "item_id": row.id,
                        "price": display_price(row),
                        "purchase_url": row.purchase_url,
                    }
                    for row in rows
                ],
            }
        )

    @DBOS.step(name="display_flights")
    async def display_flights(
        self,
        ctx: RunContext[TravelRun],
        departure_city: TransportPlace,
        arrival_city: TransportPlace,
        departure_date: date,
        options: Annotated[
            list[TransportRecommendation], Field(min_length=1, max_length=3)
        ],
    ) -> FlightCard:
        """在正文当前位置展示航班候选方案。

        填写本段出发地、目的地和出发日期作为卡片标题。候选使用 search-flight 返回的完整
        item_id。每条候选展示整条方案，含所有机场、中转段和该方案的报价。
        """
        item_ids = [option.item_id for option in options]
        if len(set(item_ids)) != len(item_ids):
            raise ModelRetry("请在同一张卡片中只展示一次相同的航班方案。")
        rows = await self._flyai_items(ctx, "flight", item_ids)
        return FlightCard.model_validate(
            {
                "departure_city": departure_city,
                "arrival_city": arrival_city,
                "departure_date": departure_date,
                "recommendations": [
                    {
                        **row.raw_data,
                        "item_id": row.id,
                        "price": display_price(row),
                        "purchase_url": row.purchase_url,
                    }
                    for row in rows
                ],
            }
        )

    @DBOS.step(name="save_day_itinerary")
    async def save_day_itinerary(
        self, ctx: RunContext[TravelRun], itinerary: DayItinerary
    ) -> DayItineraryCard:
        """交通住宿已确认后，保存并展示一天的完整行程，然后可继续规划下一天。

        按实际日期逐天提交，包含游览、用餐、休息、市内移动及必要缓冲。
        给确实会到访的景点、住宿、车站等关键地点附上地图助手核实的 POI ID、名称和经纬度。
        计划到访但位置还待核实时保留该活动，map_stop 留空。时间缓冲等没有具体地点的安排也留空。
        填写建议开始时间，结束时间不确定时留空；描述可附已核实的信息来源和日期，无法核实的内容明确说明。
        修改某天时重新提交该天完整内容，覆盖当天而保留其他日期；卡片展示后正文不重复时间线。
        """
        call_id = cast(str, ctx.tool_call_id)
        saved = await self.store.itineraries.save(
            ctx.deps.travel_id, itinerary, call_id
        )
        return saved.card()

    # 先在工作流事件循环中登记步骤，再把阻塞的 CLI 交给线程执行。
    # 保留已有工作流的持久步骤名。
    @DBOS.step(name="create_agent.<locals>.call_flyai")
    async def call_flyai(self, ctx: RunContext[TravelRun], args: list[str]) -> dict:
        """根据飞猪 Skill 执行旅行查询，成功时返回查询结果。

        先加载 flyai Skill 并阅读对应命令参考。args 填写子命令及各个参数，
        不包含 flyai 可执行文件名，例如 ["search-train", "--origin", "上海",
        "--destination", "杭州", "--dep-date", "2026-12-01"]。
        search-train 和 search-flight 返回带 item_id 的完整方案。比较全部分段后，
        将完整 item_id 交给对应的 display_trains 或 display_flights 展示。
        景点查询的候选使用 item_id 调用 display_poi。关键词查询可核实班次、票价和预订渠道，
        查到匹配的门票、车票或旅行套餐时，可按类型选出商品，用 item_ids 调用 display_products。
        用户选定停留地后，按入住、退房日期查询住宿，将候选的
        item_id 和查询使用的目的地及日期交给 display_hotels。
        失败时根据返回的 error 和 message 说明查询情况。
        """
        if not args or (args[0] not in FLYAI_RESULT_TYPES and args[0] != "ai-search"):
            raise ModelRetry("请阅读飞猪 Skill 的对应命令参考，传入查询子命令及参数。")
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
        """查询国内城市或区县的逐日天气预报，最多 10 天。

        用于查询目的地天气或安排室内外活动。回复中说明实际匹配的地区和预报日期。

        Args:
            location: 城市或区县名称，例如杭州、朝阳区。
            adm: 已知的上级行政区，例如浙江或北京市。未知时省略。
            days: 从今天起查询的预报天数，含今天，范围 1–10 天，默认 10 天。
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

    def register_tools(
        self,
        agent: Agent[TravelRun, str | Questions],
    ) -> None:
        """将业务工具注册到旅行 Agent。"""
        agent.tool(sequential=True)(self.save_day_itinerary)
        agent.tool(sequential=True)(self.display_poi)
        agent.tool(sequential=True)(self.display_products)
        agent.tool(sequential=True)(self.display_hotels)
        agent.tool(sequential=True)(self.display_trains)
        agent.tool(sequential=True)(self.display_flights)
        agent.tool(self.call_flyai)
        agent.tool(self.get_weather_forecast)
